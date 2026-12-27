#!/usr/bin/env python3
"""Automatic IDSP weekly-outbreak PDF fetcher (no manual download).

What it does
------------
1. Enumerates NCDC/IDSP weekly outbreak PDFs, newest first, in this order:
   (a) Wayback Machine CDX index for
       ncdc.mohfw.gov.in/uploads/weekly_outbreaks/*  (bulk discovery);
   (b) the seed list ``data/idsp_known_urls.json`` — exact URLs returned
       verbatim by a search index or recorded in docs/IDSP-BACKFILL.md;
   (c) plain-pattern attempts ``week<NN>.pdf`` (no numeric suffix) for
       2022-2023 weeks with no seed URL — older PDFs use that pattern.
2. Downloads each PDF **from the Wayback Machine snapshot** of the NCDC
   URL (availability API -> exact snapshot URL -> download). The direct
   NCDC site returns HTTP 403 to automated requests (bot filter, verified
   2026-12-25 and 2026-12-26 with curl and httpx); the Wayback snapshot
   is a byte-identical copy of the same public PDF. The *original NCDC
   URL* is recorded as ``source_url`` in the database, never the
   Wayback URL, so provenance stays with NCDC.
3. Parses with ``build/backend/idsp.py`` and imports with
   ``scripts/fetch_idsp.py`` (same dedup: ``(source_url, row_hash)``,
   bad parses to the review queue, never imported twice). Weeks already
   in the database (by report year + week) are skipped, including
   2026 week 36, which was imported on 2026-12-26 under the
   ``manual:pdf:`` source label and must NOT be re-imported under the
   real URL (that would double-count its 44 rows).

Politeness / rate limits
------------------------
One file at a time, ``--delay`` seconds (default 8) between Wayback
requests, 3 retries with backoff on 000/429/503, and a hard
``--max-weeks`` cap per run. The Internet Archive is a shared public
resource: do not lower the delay below 5s and do not run two copies
at once.

What it does NOT do
-------------------
* It does not touch IHIP (login-only, no public API) and it does not
  feed IDSP event rows into the case-series forecast — IDSP rows are
  outbreak *events* in ``idsp_rows``, separate from ``disease_reports``.
* It cannot discover a week whose PDF URL is unknown and which the CDX
  index does not return: the numeric suffix is an upload-epoch
  timestamp and cannot be guessed. Such weeks are reported as
  ``unknown`` (listed but no URL found), never invented.

Usage
-----
    # Backfill everything known, newest first (resumable, safe to re-run):
    python scripts/idsp_auto_fetch.py --backfill
    # Daily check (new weeks only, small cap) — see scripts/check_idsp_daily.py:
    python scripts/idsp_auto_fetch.py --daily
    # Dry run: enumerate + download + parse, but write nothing to the DB:
    python scripts/idsp_auto_fetch.py --backfill --dry-run --max-weeks 3
    # One week only:
    python scripts/idsp_auto_fetch.py --only-week 2026-W37

Exit codes: 0 = run finished (even if 0 new weeks); 2 = partial/failed
(a backfill exits 2 while any week is still missing; a daily run
exits 2 only when a week fails for the first time, so weeks with no
Wayback snapshot do not fail the daily cron every day).

State: data/idsp_auto_fetch_state.json (per-week status + method log).
Downloaded PDFs: data/idsp_pdfs/ (git-ignored; never committed).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build" / "backend"))
sys.path.insert(0, str(REPO / "scripts"))

import idsp as idsp_mod  # noqa: E402
import fetch_idsp  # noqa: E402

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 "
      "EpiTracker-IDSP-fetcher/1.0 (academic project)")
WAYBACK_AVAIL = "https://archive.org/wayback/available?url={url}"
WAYBACK_CDX = ("https://web.archive.org/cdx/search/cdx"
               "?url=ncdc.mohfw.gov.in/uploads/weekly_outbreaks/*"
               "&output=json&fl=timestamp,original,statuscode"
               "&filter=statuscode:200&collapse=urlkey&from=2022&to=2027")
LISTING = "https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php"
# Backfill scope: EpiClim case series ends 2022-W24; IDSP events from there.
SCOPE_START = (2022, 24)
SCOPE_END = (2026, 52)
# Weeks the NCDC listing does NOT show (crawl 2026-12-12 + W38 intel):
NOT_LISTED = {(2023, 15), (2023, 51), (2023, 52)}
LATEST_LISTED = (2026, 38)  # listing reaches 2026 week 38 (14-20 Sep 2026)


def _load_dotenv(path: Path) -> None:
    """Load .env with ${VAR} expansion (same pattern as create_admin.py).
    Never prints a secret."""
    if not path.exists():
        return
    raw = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        raw[k.strip()] = v.strip().strip('"').strip("'")
    for _ in range(5):
        changed = False
        for k, v in list(raw.items()):
            nv = re.sub(r"\$\{([^}]+)\}",
                        lambda m: raw.get(m.group(1), os.environ.get(m.group(1), "")),
                        v)
            if nv != v:
                raw[k] = nv
                changed = True
        if not changed:
            break
    for k, v in raw.items():
        os.environ.setdefault(k, v)


def _http_get(url: str, timeout: int = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read() if hasattr(e, "read") else b""
    except Exception as e:  # network error, timeout, DNS
        raise ConnectionError(f"{type(e).__name__}: {e}") from e


def _get_with_retries(url: str, timeout: int = 60, attempts: int = 3,
                      verbose: bool = False) -> tuple[int, bytes]:
    last_err: Exception | None = None
    for i in range(attempts):
        try:
            status, body = _http_get(url, timeout=timeout)
            if status in (429, 503) and i < attempts - 1:
                wait = 20 * (i + 1)
                if verbose:
                    print(f"    HTTP {status}, retrying in {wait}s")
                time.sleep(wait)
                continue
            return status, body
        except ConnectionError as e:
            last_err = e
            if verbose:
                print(f"    attempt {i + 1} failed: {e}")
            if i < attempts - 1:
                time.sleep(10 * (i + 1))
    raise ConnectionError(f"all {attempts} attempts failed for {url}: {last_err}")


def wayback_snapshot(ncdc_url: str, verbose: bool = False):
    """Return (snapshot_timestamp, snapshot_url) or None if not archived."""
    q = WAYBACK_AVAIL.format(url=urllib.parse.quote(ncdc_url, safe=""))
    status, body = _get_with_retries(q, timeout=60, verbose=verbose)
    if status != 200:
        return None
    data = json.loads(body.decode("utf-8", "replace"))
    snap = (data.get("archived_snapshots") or {}).get("closest") or {}
    if snap.get("status") == "200" and snap.get("url"):
        ts = snap.get("timestamp", "")
        return ts, snap["url"]
    return None


def wayback_download(ncdc_url: str, dest: Path, verbose: bool = False) -> dict:
    """Download the Wayback snapshot of an NCDC PDF. Returns a result dict.

    Any network failure becomes a returned error dict, never an
    exception — one flaky week must not kill a whole backfill run.
    """
    try:
        snap = wayback_snapshot(ncdc_url, verbose=verbose)
    except ConnectionError as e:
        return {"ok": False,
                "error": f"Wayback availability API failed: {e}"}
    if not snap:
        return {"ok": False, "error": "no Wayback snapshot (availability API: none)"}
    ts, _snap_url = snap
    dl_url = f"http://web.archive.org/web/{ts}id_/{ncdc_url}"
    try:
        status, body = _get_with_retries(dl_url, timeout=180, verbose=verbose)
    except ConnectionError as e:
        return {"ok": False, "error": f"Wayback download failed: {e}",
                "snapshot": ts}
    if status != 200:
        return {"ok": False, "error": f"Wayback download HTTP {status}",
                "snapshot": ts}
    if len(body) < 10_000 or not body[:4] == b"%PDF":
        return {"ok": False, "error": f"downloaded file is not a PDF "
                f"({len(body)} bytes, head={body[:8]!r})", "snapshot": ts}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    return {"ok": True, "bytes": len(body), "snapshot": ts}


def cdx_enumerate(verbose: bool = False) -> dict:
    """Try the Wayback CDX index. Returns {ok, urls, error}."""
    try:
        status, body = _get_with_retries(WAYBACK_CDX, timeout=120, verbose=verbose)
    except ConnectionError as e:
        return {"ok": False, "error": f"CDX request failed: {e}"}
    if status != 200:
        return {"ok": False, "error": f"CDX HTTP {status}: "
                f"{body[:200].decode('utf-8', 'replace')!r}"}
    try:
        rows = json.loads(body.decode("utf-8", "replace"))
    except json.JSONDecodeError as e:
        return {"ok": False, "error": f"CDX returned non-JSON: {e}; "
                f"head={body[:200]!r}"}
    urls: dict[tuple[int, int], str] = {}
    for row in rows[1:]:  # first row is the header
        if len(row) < 2:
            continue
        _ts, original = row[0], row[1]
        m = re.search(r"/weekly_outbreaks/(\d{4})/week(\d+)", original)
        if m:
            urls[(int(m.group(1)), int(m.group(2)))] = original
    return {"ok": True, "urls": urls}


def weeks_in_scope() -> list[tuple[int, int]]:
    out = []
    y, w = SCOPE_START
    while (y, w) <= SCOPE_END:
        out.append((y, w))
        w += 1
        if w > 52:
            y, w = y + 1, 1
    return out


def week_key(y: int, w: int) -> str:
    return f"{y}-W{w:02d}"


def week_status(y: int, w: int, seed: dict, cdx: dict) -> str:
    """Classify a week: not-listed / not-yet-published / url-known / unknown."""
    if (y, w) in NOT_LISTED:
        return "not-listed"
    if (y, w) > LATEST_LISTED:
        return "not-yet-published"
    if (y, w) in seed or (y, w) in cdx:
        return "url-known"
    return "unknown"


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {"weeks": {}, "methods": {}, "runs": []}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True),
                    encoding="utf-8")


def imported_weeks(conn) -> set[tuple[int, int]]:
    if conn is None:
        return set()
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT report_year, report_week FROM idsp_rows "
                    "WHERE report_year IS NOT NULL AND report_week IS NOT NULL")
        return {(r[0], r[1]) for r in cur.fetchall()}


def pdf_filename(year: int, url: str) -> str:
    """Local filename for a downloaded PDF. The year is part of the
    name because plain-pattern URLs collide across years:
    ``.../2022/week24.pdf`` and ``.../2023/week24.pdf`` share the
    basename ``week24.pdf``. Before this fix, a 2022 attempt reused
    the 2023 file on disk and imported 2023's rows under a 2022
    source URL (1,175 duplicated rows, found 27 Dec 2026)."""
    return f"{year}_{Path(url).name}"


def _attempt_week(conn, args, state, pdf_dir, y, w, url, origin,
                  already, counts, delay) -> str:
    """Download + parse + import one week. Returns 'imported', 'failed'
    or 'skipped'. Updates ``state`` and ``counts``. Raises only on
    truly unexpected errors (the caller turns those into a failed
    week and continues)."""
    from datetime import datetime, timezone  # local to avoid a cycle
    key = week_key(y, w)
    prev = state["weeks"].get(key, {})
    dest = pdf_dir / pdf_filename(y, url)
    if dest.exists() and dest.stat().st_size > 10_000:
        print("  PDF already on disk, reusing it")
        dl = {"ok": True, "bytes": dest.stat().st_size,
              "snapshot": prev.get("snapshot")}
    else:
        dl = wayback_download(url, dest, verbose=args.verbose)
    if not dl["ok"]:
        counts["failed"] += 1
        state["weeks"][key] = {"status": "failed", "url": url,
                               "origin": origin,
                               "error": dl["error"],
                               "at": datetime.now(timezone.utc).isoformat()}
        print(f"  FAILED: {dl['error']}")
        return "failed"
    print(f"  downloaded {dl['bytes']} bytes "
          f"(Wayback snapshot {dl.get('snapshot')})")
    try:
        parsed = idsp_mod.parse_pdf_bytes(dest.read_bytes(), url)
    except Exception as e:  # noqa: BLE001 - report, don't crash the run
        counts["failed"] += 1
        state["weeks"][key] = {"status": "failed", "url": url,
                               "origin": origin,
                               "error": f"parse error: {e}",
                               "at": datetime.now(timezone.utc).isoformat()}
        print(f"  PARSE FAILED: {e}")
        return "failed"
    # Guard: the parsed rows must belong to the requested week. A
    # reused/wrong file (see pdf_filename) would otherwise import
    # another week's outbreaks under this week's source URL.
    row_weeks = {(r.report_year, r.report_week) for r in parsed.rows}
    header_week = ((parsed.report_year, parsed.report_week)
                   if parsed.report_year and parsed.report_week else None)
    if row_weeks and row_weeks != {(y, w)}:
        counts["failed"] += 1
        state["weeks"][key] = {"status": "failed", "url": url,
                               "origin": origin,
                               "error": f"parsed weeks {sorted(row_weeks)} "
                                        f"!= requested {key} — wrong PDF "
                                        f"file, not imported",
                               "at": datetime.now(timezone.utc).isoformat()}
        print(f"  FAILED: parsed weeks {sorted(row_weeks)} != {key}")
        return "failed"
    if header_week is not None and header_week != (y, w) and not row_weeks:
        counts["failed"] += 1
        state["weeks"][key] = {"status": "failed", "url": url,
                               "origin": origin,
                               "error": f"header week {header_week} != "
                                        f"requested {key} — wrong PDF file, "
                                        f"not imported",
                               "at": datetime.now(timezone.utc).isoformat()}
        print(f"  FAILED: header week {header_week} != {key}")
        return "failed"
    print(f"  parsed: week_start={parsed.week_start}, "
          f"{len(parsed.rows)} rows, {len(parsed.bad)} bad")
    if args.dry_run or conn is None:
        counts["imported"] += 1
        counts["rows"] += len(parsed.rows)
        counts["review"] += len(parsed.bad)
        state["weeks"][key] = {"status": "dry-run-parsed", "url": url,
                               "origin": origin, "rows": len(parsed.rows),
                               "review": len(parsed.bad),
                               "snapshot": dl.get("snapshot"),
                               "at": datetime.now(timezone.utc).isoformat()}
    else:
        res = fetch_idsp.process_report(conn, parsed, url, dry_run=False,
                                        verbose=args.verbose)
        counts["imported"] += 1
        counts["rows"] += res["new"]
        counts["review"] += res["review"]
        state["weeks"][key] = {"status": "imported", "url": url,
                               "origin": origin, "rows": res["new"],
                               "review": res["review"],
                               "snapshot": dl.get("snapshot"),
                               "at": datetime.now(timezone.utc).isoformat()}
        print(f"  imported {res['new']} new rows, "
              f"{res['skipped']} already present, "
              f"{res['review']} to review")
    return "imported"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=None,
                    help="PostgreSQL URL (default: DATABASE_URL from .env)")
    ap.add_argument("--seed-file", default=str(REPO / "data" / "idsp_known_urls.json"))
    ap.add_argument("--state-file", default=str(REPO / "data" / "idsp_auto_fetch_state.json"))
    ap.add_argument("--pdf-dir", default=str(REPO / "data" / "idsp_pdfs"))
    ap.add_argument("--backfill", action="store_true",
                    help="import all known weeks in scope, newest first")
    ap.add_argument("--daily", action="store_true",
                    help="only weeks not yet imported (new weeks), small cap")
    ap.add_argument("--only-week", default=None, help="e.g. 2026-W37")
    ap.add_argument("--max-weeks", type=int, default=0,
                    help="cap on weeks attempted this run (0 = no cap; "
                    "daily default 10)")
    ap.add_argument("--delay", type=float, default=8.0,
                    help="seconds between Wayback requests (min 5)")
    ap.add_argument("--skip-cdx", action="store_true",
                    help="skip the CDX enumeration attempt")
    ap.add_argument("--dry-run", action="store_true",
                    help="download + parse, but write nothing to the DB")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    _load_dotenv(REPO / ".env")
    delay = max(5.0, args.delay)
    state_file = Path(args.state_file)
    pdf_dir = Path(args.pdf_dir)
    state = load_state(state_file)
    state.setdefault("weeks", {})
    state.setdefault("methods", {})
    state.setdefault("runs", [])

    seed_data = json.loads(Path(args.seed_file).read_text(encoding="utf-8"))
    seed: dict[tuple[int, int], str] = {}
    for e in seed_data.get("urls", []):
        seed[(e["year"], e["week"])] = e["url"]

    # --- enumeration step 1: CDX (bulk discovery) ---
    cdx: dict[tuple[int, int], str] = {}
    if not args.skip_cdx:
        print("CDX enumeration (Wayback index of NCDC weekly_outbreaks) ...")
        res = cdx_enumerate(verbose=args.verbose)
        state["methods"]["cdx"] = {
            "at": datetime.now(timezone.utc).isoformat(),
            "ok": res["ok"],
            "found": len(res.get("urls", {})),
            "error": res.get("error"),
        }
        if res["ok"]:
            cdx = res["urls"]
            print(f"  CDX: {len(cdx)} PDF URLs found")
            # Save the full harvest as a cache (git-ignored; regenerable).
            # NOTE: CDX from/to filters by *capture* date, not report year,
            # so this includes pre-2022 report weeks — those are out of
            # scope and are NOT imported (see candidate filter below).
            cdx_cache = REPO / "data" / "idsp_cdx_urls.json"
            cdx_cache.write_text(json.dumps(
                {f"{y}-W{w:02d}": u for (y, w), u in sorted(cdx.items())},
                indent=1), encoding="utf-8")
            in_scope = 0
            for (y, w), u in sorted(cdx.items()):
                if (y, w) < SCOPE_START or (y, w) > SCOPE_END:
                    continue
                in_scope += 1
                if (y, w) not in seed:
                    print(f"    new from CDX: {week_key(y, w)} {u}")
            print(f"  CDX in scope ({week_key(*SCOPE_START)}.."
                  f"{week_key(*SCOPE_END)}): {in_scope} weeks; "
                  f"{len(cdx) - in_scope} older weeks out of scope")
        else:
            print(f"  CDX FAILED: {res['error']}  (falling back to seed list)")
    else:
        state["methods"]["cdx"] = {"ok": None, "note": "skipped this run"}

    # --- direct NCDC is known-blocked; record it, do not re-probe ---
    state["methods"]["direct_ncdc"] = {
        "ok": False,
        "error": "HTTP 403 (bot filter) — verified 2026-12-25 and 2026-12-26 "
                 "with curl and httpx, browser User-Agent + Referer; "
                 "no login wall, no public API. Not re-probed every run.",
        "listing": LISTING,
    }

    # --- build the candidate list, newest first ---
    candidates: list[tuple[int, int, str, str]] = []  # (y, w, url, origin)
    seen: set[tuple[int, int]] = set()
    for (y, w), u in sorted({**seed, **cdx}.items(), reverse=True):
        # Scope guard: CDX returns pre-2022 report weeks too (its from/to
        # filters capture dates, not report years). Only 2022-W24..2026-W52.
        if (y, w) < SCOPE_START or (y, w) > SCOPE_END:
            continue
        candidates.append((y, w, u, "cdx" if (y, w) in cdx and (y, w) not in seed
                           else "seed"))
        seen.add((y, w))
    if args.backfill:
        # Plain-pattern attempts for 2022-2023 weeks with no known URL.
        for (y, w) in weeks_in_scope():
            if y in (2022, 2023) and (y, w) not in seen:
                candidates.append((y, w,
                                   f"https://ncdc.mohfw.gov.in/uploads/"
                                   f"weekly_outbreaks/{y}/week{w}.pdf",
                                   "plain-pattern"))
                seen.add((y, w))
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)

    if args.only_week:
        m = re.fullmatch(r"(\d{4})-W(\d{1,2})", args.only_week)
        if not m:
            print(f"bad --only-week: {args.only_week} (want YYYY-WNN)")
            return 2
        want = (int(m.group(1)), int(m.group(2)))
        candidates = [c for c in candidates if (c[0], c[1]) == want]
        if not candidates:
            print(f"{args.only_week}: no known URL and no plain pattern — "
                  "week is unknown; harvest the URL first (see docs)")
            return 2
    if args.daily:
        max_weeks = args.max_weeks or 10
    else:
        max_weeks = args.max_weeks or 0

    # --- DB connection (skip in dry-run unless a DB URL is given) ---
    conn = None
    already: set[tuple[int, int]] = set()
    db_url = args.db or os.environ.get("DATABASE_URL")
    if not args.dry_run:
        if not db_url:
            print("No DATABASE_URL in .env and no --db given. "
                  "Run --dry-run, or set DATABASE_URL in .env first.")
            return 2
        conn = fetch_idsp.connect(db_url)
        already = imported_weeks(conn)
        print(f"DB: {len(already)} IDSP weeks already imported")

    counts = {"attempted": 0, "imported": 0, "rows": 0, "review": 0,
              "skipped_already": 0, "failed": 0, "failed_new": 0,
              "not_found": 0}
    attempted = 0
    for (y, w, url, origin) in candidates:
        if max_weeks and attempted >= max_weeks:
            break
        key = week_key(y, w)
        prev = state["weeks"].get(key, {})
        if (y, w) in already or prev.get("status") == "imported":
            counts["skipped_already"] += 1
            continue
        was_failed = prev.get("status") == "failed"
        attempted += 1
        counts["attempted"] += 1
        print(f"[{attempted}] {key} ({origin}) {url}")
        try:
            result = _attempt_week(conn, args, state, pdf_dir, y, w, url,
                                   origin, already, counts, delay)
        except Exception as e:  # noqa: BLE001 - one bad week never kills the run
            counts["failed"] += 1
            if not was_failed:
                counts["failed_new"] += 1
            state["weeks"][key] = {"status": "failed", "url": url,
                                   "origin": origin,
                                   "error": f"unexpected error: {e}",
                                   "at": datetime.now(timezone.utc).isoformat()}
            print(f"  FAILED (unexpected): {e}")
            save_state(state_file, state)
            time.sleep(delay)
            continue
        if result == "failed" and not was_failed:
            counts["failed_new"] += 1
        if result == "imported":
            already.add((y, w))
        save_state(state_file, state)
        time.sleep(delay)

    # --- coverage report: every week in scope, classified ---
    coverage = {"imported": 0, "url_known_not_attempted": 0, "unknown": 0,
                "not_listed": 0, "not_yet_published": 0, "failed": 0}
    unknown_weeks: list[str] = []
    for (y, w) in weeks_in_scope():
        st = state["weeks"].get(week_key(y, w), {}).get("status")
        if st == "imported" or (y, w) in already:
            coverage["imported"] += 1
        elif week_status(y, w, seed, cdx) == "not-listed":
            coverage["not_listed"] += 1
        elif week_status(y, w, seed, cdx) == "not-yet-published":
            coverage["not_yet_published"] += 1
        elif st == "failed":
            coverage["failed"] += 1
        elif week_status(y, w, seed, cdx) == "url-known":
            coverage["url_known_not_attempted"] += 1
        else:
            coverage["unknown"] += 1
            unknown_weeks.append(week_key(y, w))
    state["coverage"] = coverage
    state["unknown_weeks"] = unknown_weeks
    state["runs"].append({
        "at": datetime.now(timezone.utc).isoformat(),
        "mode": "daily" if args.daily else ("backfill" if args.backfill else "manual"),
        "dry_run": args.dry_run, "counts": counts, "coverage": coverage,
    })
    save_state(state_file, state)

    if conn is not None:
        try:
            fetch_idsp.record_check(
                conn,
                status="ok" if counts["failed"] == 0 else "partial",
                weeks_listed=None,
                new_weeks=counts["imported"] if not args.dry_run else 0,
                error=None if counts["failed"] == 0 else
                f"{counts['failed']} week(s) failed; see state file",
                notes="auto fetch via Wayback snapshots "
                      f"(mode={'daily' if args.daily else 'backfill'})")
        except Exception as e:  # noqa: BLE001 - check log is best-effort
            print(f"  (record_check failed: {e})")
        conn.close()

    print("\n=== IDSP auto-fetch run summary ===")
    print(f"attempted={counts['attempted']} imported={counts['imported']} "
          f"rows={counts['rows']} review={counts['review']} "
          f"skipped_already={counts['skipped_already']} "
          f"failed={counts['failed']} "
          f"(new failures: {counts['failed_new']})")
    print(f"coverage of 237 weeks in scope (2022-W24..2026-W52): {coverage}")
    if unknown_weeks:
        print(f"unknown weeks (listed, no URL found yet): "
              f"{len(unknown_weeks)} — first 10: {unknown_weeks[:10]}")
    print(f"state: {state_file}")
    # Exit code: a daily run exits 0 when nothing *new* failed — weeks
    # that already failed (e.g. no Wayback snapshot) fail every day
    # until a snapshot appears, and must not look like a fresh error.
    # A backfill run exits 2 while any week is still missing.
    if args.daily:
        return 0 if counts["failed_new"] == 0 else 2
    return 0 if counts["failed"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
