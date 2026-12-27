#!/usr/bin/env python3
"""Re-parse already-imported IDSP weeks from the local PDFs.

Why this exists: the first backfill pass (26 Dec 2026) ran with a
parser that could not read dates split across a line break
("10-09-\\n2026"), so 1,901 of 1,940 review rows failed on that one
cause. The parser fix (build/backend/idsp.py, split-date
normalisation) recovers them. This script re-parses each affected
week from its already-downloaded PDF in data/idsp_pdfs/ and replaces
that week's rows in the database — nothing is re-downloaded.

How it works, per week (safe to re-run):
  1. Parse the local PDF with the current parser.
  2. DELETE the week's rows from idsp_rows and its row in
     idsp_imports, matched by source_url (the real NCDC URL).
  3. Insert the fresh parse with scripts/fetch_idsp.py's
     process_report (same dedup, bad parses back to review).
If the PDF is not on disk, the week is skipped with a message.

Usage:
    python scripts/idsp_reimport.py --all-with-review   # every imported
        # week whose state file shows review > 0
    python scripts/idsp_reimport.py --week 2025-W38 --week 2026-W07
    python scripts/idsp_reimport.py --all-with-review --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build" / "backend"))
sys.path.insert(0, str(REPO / "scripts"))

import idsp as idsp_mod  # noqa: E402
import fetch_idsp  # noqa: E402


def _load_dotenv(path: Path) -> None:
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


def reimport_week(conn, state, key, dry_run=False, verbose=False) -> dict:
    """Delete + re-import one week. Returns counts."""
    entry = state["weeks"].get(key, {})
    url = entry.get("url")
    if not url:
        return {"week": key, "skipped": "no URL in state file"}
    # Year-prefixed filename (see pdf_filename in idsp_auto_fetch.py):
    # plain .../2022/week24.pdf and .../2023/week24.pdf share a
    # basename, so the bare name is ambiguous. Try the new name,
    # then the legacy bare name.
    year = int(key.split("-W")[0])
    pdf = REPO / "data" / "idsp_pdfs" / f"{year}_{Path(url).name}"
    if not pdf.exists():
        pdf = REPO / "data" / "idsp_pdfs" / Path(url).name
    if not pdf.exists() or pdf.stat().st_size < 10_000:
        return {"week": key, "skipped": f"PDF not on disk: {Path(url).name}"}
    parsed = idsp_mod.parse_pdf_bytes(pdf.read_bytes(), url)
    # Guard: never delete a week's rows for a PDF that parses as a
    # different week (wrong file). The row Unique IDs are authoritative.
    row_weeks = {(r.report_year, r.report_week) for r in parsed.rows}
    want = (year, int(key.split("-W")[1]))
    if row_weeks and row_weeks != {want}:
        return {"week": key,
                "skipped": f"PDF parses as {sorted(row_weeks)}, not {key}"}
    before = {"rows": entry.get("rows"), "review": entry.get("review")}
    if dry_run:
        return {"week": key, "dry_run": True,
                "parsed_rows": len(parsed.rows), "parsed_bad": len(parsed.bad),
                "before": before}
    with conn.cursor() as cur:
        cur.execute("DELETE FROM idsp_rows WHERE source_url = %s", (url,))
        deleted_rows = cur.rowcount
        cur.execute("DELETE FROM idsp_imports WHERE source_url = %s", (url,))
        deleted_imports = cur.rowcount
    conn.commit()
    res = fetch_idsp.process_report(conn, parsed, url, dry_run=False,
                                    verbose=verbose)
    state["weeks"][key] = {**entry, "rows": res["new"],
                           "review": res["review"],
                           "reimported_at": datetime.now(timezone.utc).isoformat()}
    return {"week": key, "deleted_rows": deleted_rows,
            "deleted_imports": deleted_imports,
            "new_rows": res["new"], "review": res["review"],
            "before": before}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=None)
    ap.add_argument("--week", action="append", default=[],
                    help="e.g. 2025-W38 (repeatable)")
    ap.add_argument("--all-with-review", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    _load_dotenv(REPO / ".env")
    state_file = REPO / "data" / "idsp_auto_fetch_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    weeks = state.get("weeks", {})

    keys: list[str] = []
    for w in args.week:
        if not re.fullmatch(r"\d{4}-W\d{1,2}", w):
            print(f"bad --week: {w} (want YYYY-WNN)")
            return 2
        keys.append(w)
    if args.all_with_review:
        keys += sorted(k for k, v in weeks.items()
                       if v.get("status") == "imported"
                       and (v.get("review") or 0) > 0)
    keys = sorted(set(keys))
    if not keys:
        print("nothing to reimport (give --week or --all-with-review)")
        return 2

    conn = None
    if not args.dry_run:
        db_url = args.db or os.environ.get("DATABASE_URL")
        if not db_url:
            print("No DATABASE_URL in .env and no --db given.")
            return 2
        conn = fetch_idsp.connect(db_url)

    total_new = total_rev = total_del = 0
    for key in keys:
        try:
            r = reimport_week(conn, state, key, dry_run=args.dry_run,
                              verbose=args.verbose)
        except Exception as e:  # noqa: BLE001 - report, keep going
            print(f"{key}: FAILED {e}")
            continue
        if "skipped" in r:
            print(f"{key}: skipped — {r['skipped']}")
            continue
        if args.dry_run:
            print(f"{key}: dry-run would parse "
                  f"{r['parsed_rows']} rows, {r['parsed_bad']} bad "
                  f"(was {r['before']['rows']} rows, "
                  f"{r['before']['review']} review)")
            continue
        print(f"{key}: deleted {r['deleted_rows']} rows, re-imported "
              f"{r['new_rows']} rows, {r['review']} to review "
              f"(was {r['before']['rows']} rows, "
              f"{r['before']['review']} review)")
        total_new += r["new_rows"]
        total_rev += r["review"]
        total_del += r["deleted_rows"]

    if not args.dry_run:
        state_file.write_text(json.dumps(state, indent=2, sort_keys=True),
                              encoding="utf-8")
        if conn is not None:
            conn.close()
    print(f"\nreimported {len(keys)} week(s): {total_new} ok rows, "
          f"{total_rev} to review ({total_del} old rows replaced)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
