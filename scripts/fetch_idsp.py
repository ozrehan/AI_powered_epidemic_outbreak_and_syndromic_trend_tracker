#!/usr/bin/env python3
"""Stage 3 — Daily check for new NCDC/IDSP weekly outbreak reports.

What it does, every run
-----------------------
1. Fetch the NCDC listing page
   https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php
   and extract the PDF links
   (``uploads/weekly_outbreaks/<YEAR>/week<NN>_<digits>.pdf``).
   The numeric suffix is unpredictable, so the URL is ALWAYS read
   off the listing page — never constructed.
2. For each week NOT already in ``idsp_imports`` (by source_url):
   download the PDF, parse it with ``build/backend/idsp.py`` and
   insert the rows (bad parses -> review queue, never dropped).
3. Record the check in ``idsp_fetch_checks`` — including failed
   checks (e.g. NCDC answering 403) — so "last check" is always
   visible in the DB. Without a DB, the same record is written to
   ``--state-file`` (default ``data/idsp_fetch_state.json``).

Idempotent: re-running imports 0 new rows for weeks already in
``idsp_imports`` (unique ``source_url``) and 0 new rows for rows
already in ``idsp_rows`` (unique ``source_url, row_hash``).

Manual path (when the NCDC site blocks downloads — it answers 403
to curl/httpx from this sandbox, checked 25 Dec 2026):
    1. Open the listing page in a real browser, download the week's
       PDF (or save its text) into ``data/idsp_pdfs/``.
    2. Run:  python scripts/fetch_idsp.py --pdf-dir data/idsp_pdfs
   ``--text-dir`` accepts ``.txt`` files of PDF text extracted in
   the browser (same layout; the parser works on text too).

Scheduling (daily): on the server, add a cron entry, e.g.
    0 6 * * * cd /path/to/iomp-project && python scripts/fetch_idsp.py >> logs/idsp_fetch.log 2>&1
On Windows (the user's laptop): Task Scheduler, daily 06:00, same
command in the project folder. The script needs DATABASE_URL set
(or --db) to write to Postgres; without it, it only downloads and
parses, and prints what it WOULD import (``--dry-run``).

Exit codes: 0 = check completed (even if 0 new weeks);
            1 = usage error; 2 = listing page or a download failed
            (the failure is still recorded in idsp_fetch_checks
            when a DB is available).

Usage:
    python scripts/fetch_idsp.py [--db URL] [--pdf-dir DIR] [--text-dir DIR]
                                 [--state-file PATH] [--dry-run] [--verbose]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "build" / "backend"))

from idsp import (  # noqa: E402
    LISTING_URL, existing_hashes, find_pdf_links, import_parsed,
    insert_rows, parse_pdf_bytes, parse_pdf_file, parse_text,
)

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/126.0 Safari/537.36",
      "Accept": "text/html,application/pdf,*/*",
      "Accept-Language": "en-US,en;q=0.9",
      "Referer": "https://ncdc.mohfw.gov.in/"}


def record_check(conn, *, status: str, weeks_listed: int | None,
                 new_weeks: int, error: str | None, notes: str | None):
    if conn is None:
        return
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO idsp_fetch_checks
               (listing_url, weeks_listed, new_weeks, status, error, notes)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (LISTING_URL, weeks_listed, new_weeks, status, error, notes))
    conn.commit()


def load_state(state_file: Path) -> dict:
    if state_file.exists():
        try:
            return json.loads(state_file.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_state(state_file: Path, state: dict) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2, default=str))


def connect(db_url: str):
    import psycopg2
    return psycopg2.connect(db_url)


def already_imported_urls(conn) -> set[str]:
    if conn is None:
        return set()
    with conn.cursor() as cur:
        cur.execute("SELECT source_url FROM idsp_imports")
        return {r[0] for r in cur.fetchall()}


def process_report(conn, parsed, source_url: str, dry_run: bool,
                   publish=None, verbose: bool = False) -> dict:
    """Dedupe + insert one parsed report. Returns the counts."""
    existing = existing_hashes(conn) if conn is not None else set()
    split = import_parsed(parsed.rows, parsed.bad, existing)
    counts = {"new": len(split["new"]),
              "skipped": len(split["skipped_already_present"]),
              "review": len(split["review_queue"])}
    if verbose:
        print(f"  {source_url}: {counts['new']} new, "
              f"{counts['skipped']} already present, "
              f"{counts['review']} to review")
    if not dry_run and conn is not None:
        written = insert_rows(conn, split["new"], split["review_queue"],
                              source_url, parsed.week_start)
        counts.update(written)
        if publish is not None and split["new"]:
            publish("idsp.import", {
                "source_url": source_url,
                "week_start": str(parsed.week_start),
                "rows": len(split["new"]),
                "review": len(split["review_queue"])})
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=None,
                    help="Postgres URL (or set DATABASE_URL)")
    ap.add_argument("--pdf-dir", default=None,
                    help="manual path: import local PDFs from this folder")
    ap.add_argument("--text-dir", default=None,
                    help="manual path: import .txt files of PDF text")
    ap.add_argument("--state-file", default=None,
                    help="JSON state file (default data/idsp_fetch_state.json)")
    ap.add_argument("--dry-run", action="store_true",
                    help="download + parse only; write nothing to the DB")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    import os
    db_url = args.db or os.environ.get("DATABASE_URL", "")
    state_file = Path(args.state_file or
                      (PROJECT_ROOT / "data" / "idsp_fetch_state.json"))
    state = load_state(state_file)

    conn = None
    if db_url and not args.dry_run:
        try:
            conn = connect(db_url)
        except Exception as exc:  # noqa: BLE001 — report and continue without DB
            print(f"WARNING: could not connect to Postgres ({exc}); "
                  "continuing without DB writes.", file=sys.stderr)

    imported = already_imported_urls(conn)
    new_weeks = 0
    status, error, notes = "ok", None, None

    # --- Manual paths: local PDFs / text files -------------------
    for kind, folder in (("pdf", args.pdf_dir), ("text", args.text_dir)):
        if not folder:
            continue
        for path in sorted(Path(folder).glob("*.pdf" if kind == "pdf" else "*.txt")):
            source_url = f"manual:{kind}:{path.name}"
            if source_url in imported:
                if args.verbose:
                    print(f"  skip (already imported): {path.name}")
                continue
            try:
                if kind == "pdf":
                    parsed = parse_pdf_file(str(path), source_url)
                else:
                    parsed = parse_text(path.read_text(encoding="utf-8",
                                                       errors="replace"),
                                        source_url)
            except Exception as exc:  # noqa: BLE001
                print(f"  FAILED to parse {path.name}: {exc}", file=sys.stderr)
                status = "partial"
                error = (error or "") + f"{path.name}: {exc}; "
                continue
            process_report(conn, parsed, source_url, args.dry_run,
                           verbose=args.verbose)
            new_weeks += 1

    # --- Live path: listing page + downloads ---------------------
    # TLS: httpx verifies against the default bundle. In a sandboxed
    # or proxied environment whose egress proxy re-signs TLS with
    # its own CA, set IDSP_CA_BUNDLE to that CA bundle (e.g.
    # /etc/ssl/certs/ca-certificates.crt) — nothing else changes.
    verify: bool | str = os.environ.get("IDSP_CA_BUNDLE", True)
    if not args.pdf_dir and not args.text_dir:
        try:
            import httpx
            with httpx.Client(timeout=60, follow_redirects=True,
                              verify=verify) as client:
                resp = client.get(LISTING_URL, headers=UA)
                resp.raise_for_status()
                links = find_pdf_links(resp.text)
        except Exception as exc:  # noqa: BLE001 — the check itself failed
            status, error = "failed", f"listing page fetch failed: {exc}"
            print(f"ERROR: {error}", file=sys.stderr)
            print("NCDC answers 403 to programmatic downloads from this "
                  "sandbox (checked 25 Dec 2026). Use --pdf-dir with a "
                  "PDF downloaded in a real browser.", file=sys.stderr)
            record_check(conn, status=status, weeks_listed=None,
                         new_weeks=0, error=error, notes=None)
            state["last_check"] = datetime.now(timezone.utc).isoformat()
            state["last_status"] = status
            state["last_error"] = error
            save_state(state_file, state)
            return 2
        if args.verbose:
            print(f"Listing page: {len(links)} week PDFs found.")
        for (year, week), url in sorted(links.items()):
            if url in imported:
                continue
            try:
                import httpx
                with httpx.Client(timeout=120, follow_redirects=True,
                                  verify=verify) as client:
                    resp = client.get(url, headers=UA)
                    resp.raise_for_status()
                    if "pdf" not in resp.headers.get("content-type", "").lower():
                        raise ValueError(
                            f"unexpected content-type "
                            f"{resp.headers.get('content-type')!r} (HTTP {resp.status_code})")
                    parsed = parse_pdf_bytes(resp.content, url)
            except Exception as exc:  # noqa: BLE001
                print(f"  FAILED {year} week {week}: {exc}", file=sys.stderr)
                status = "partial"
                error = (error or "") + f"{year}w{week}: {exc}; "
                continue
            process_report(conn, parsed, url, args.dry_run, verbose=args.verbose)
            new_weeks += 1
        notes = (f"{len(links)} weeks listed; {new_weeks} new week(s) "
                 f"imported this run.")
        record_check(conn, status=status, weeks_listed=len(links),
                     new_weeks=new_weeks, error=error, notes=notes)
        state["last_check"] = datetime.now(timezone.utc).isoformat()
        state["last_status"] = status
        state["weeks_listed"] = len(links)
        state["new_weeks"] = new_weeks
        save_state(state_file, state)
    else:
        notes = f"manual import: {new_weeks} file(s) processed."
        record_check(conn, status=status, weeks_listed=None,
                     new_weeks=new_weeks, error=error, notes=notes)
        state["last_check"] = datetime.now(timezone.utc).isoformat()
        state["last_status"] = status
        state["new_weeks"] = new_weeks
        save_state(state_file, state)

    print(f"Done. status={status}, new weeks={new_weeks}"
          + (f", error={error}" if error else ""))
    if conn is not None:
        conn.close()
    return 0 if status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
