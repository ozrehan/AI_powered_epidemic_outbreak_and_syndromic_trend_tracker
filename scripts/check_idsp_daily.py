#!/usr/bin/env python3
"""Daily IDSP check — run once a day, no manual downloading.

Fetches any new NCDC weekly outbreak PDFs (via the Wayback snapshot
path in scripts/idsp_auto_fetch.py), parses them and imports the
outbreak-event rows into ``idsp_rows``. Safe to run daily: weeks already
in the database are skipped, and a run with nothing new exits 0.

Run it by hand:
    python scripts/check_idsp_daily.py

Schedule it (see docs/DEPLOYMENT.md, "Daily IDSP check"):
  Linux cron (daily 07:00):
    0 7 * * * cd /path/to/iomp-project && python scripts/check_idsp_daily.py >> logs/idsp_daily.log 2>&1
  Windows Task Scheduler (daily 07:00, native setup):
    Program: python
    Arguments: scripts\\check_idsp_daily.py
    Start in: C:\\path\\to\\iomp-project
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from idsp_auto_fetch import main as auto_fetch_main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(auto_fetch_main(["--daily"]))
