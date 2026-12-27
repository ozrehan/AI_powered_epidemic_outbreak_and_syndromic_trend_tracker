#!/usr/bin/env python3
"""Build the clean delivery zip (iomp-project-final-clean.zip).

Excludes everything that must never be shipped:
  .git, .venv, node_modules, dist, .env, data CSVs, users.json,
  logs, .native_pids, backups, downloaded IDSP PDFs, any *.zip
  (including the old build/database.zip pack), and the old
  screenshot history (only the latest map-fix shots 103-105 are
  kept; the full screenshot set is in the output PDF instead).
No .exe / .msi / .bat is ever included — the project has none.
Run from the repo root:  python3 scripts/build_clean_zip.py
"""
import hashlib
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "workspace" / "your_files" / "iomp-project-final-clean.zip"

EXCLUDE_DIRS = {".git", ".venv", "node_modules", "dist", "__pycache__",
                "logs", "backups", ".pytest_cache", "idsp_pdfs"}
EXCLUDE_FILES = {".env", "users.json", ".native_pids"}
EXCLUDE_SUFFIXES = {".zip", ".pyc", ".tsbuildinfo"}


def keep(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDE_DIRS for part in rel.parts):
        return False
    if path.name in EXCLUDE_FILES:
        return False
    if path.suffix.lower() in EXCLUDE_SUFFIXES:
        return False
    # Data files: the user copies epiclim_clean.csv in by hand
    # (see docs/MANUAL-RUN.md). Never ship the CSV or any secret.
    if rel.parts[0] == "data" and path.suffix.lower() == ".csv":
        return False
    # Old screenshot history: keep only the latest map-fix shots.
    if rel.parts[:2] == ("docs", "screenshots"):
        return path.name.startswith(("103-", "104-", "105-"))
    return True


def main() -> None:
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and keep(p))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, f"iomp-project/{p.relative_to(ROOT)}")
    data = OUT.read_bytes()
    print(f"zip: {OUT}")
    print(f"files: {len(files)}")
    print(f"size: {len(data)} bytes ({len(data) / 1_048_576:.1f} MB)")
    print(f"md5: {hashlib.md5(data).hexdigest()}")
    print(f"sha256: {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
