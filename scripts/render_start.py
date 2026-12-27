#!/usr/bin/env python3
"""Render start command: seed-if-empty, then serve.

Why this exists: the data CSV is not in Git, and a fresh Render
Postgres is empty, so a plain `uvicorn main:app` deploy serves a
backend with no data (and the old guide needed a manual Shell
session to load it). This script makes the deploy self-seeding:

1. Connect to DATABASE_URL. If that database does not exist yet
   (e.g. a second database inside an existing Render Postgres
   instance), create it via the instance's `postgres` database.
2. Run db/migrate.py (idempotent).
3. If disease_reports is empty, download the public Zenodo
   original, rebuild data/epiclim_clean.csv with
   scripts/clean_epiclim.py, and load it with db/load.py.
   If rows already exist, skip — never reload over real data.
4. Load hospital infrastructure (idempotent upsert).
5. Exec uvicorn on $PORT.

Every step prints what it did. If seeding fails, the script exits
non-zero instead of serving an empty backend that looks healthy.
Local dev is unchanged: this is only the Render Docker CMD.
"""

import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse, urlunparse

ROOT = Path(__file__).resolve().parent.parent
ZENODO_URL = ("https://zenodo.org/records/14580510/files/"
              "Final_data.csv?download=1")


def log(msg):
    print(f"[render_start] {msg}", flush=True)


def run(cmd, **kw):
    # Never log the DATABASE_URL (it carries the password).
    safe = ["<DATABASE_URL>" if str(c).startswith(("postgres://", "postgresql://"))
            else str(c) for c in cmd]
    log(" ".join(safe))
    subprocess.run(cmd, check=True, cwd=str(ROOT), **kw)


def ensure_database(url):
    """Create the target database if it does not exist yet."""
    import psycopg2

    try:
        conn = psycopg2.connect(url, connect_timeout=15)
        conn.close()
        return
    except psycopg2.OperationalError as exc:
        if "does not exist" not in str(exc):
            raise
    dbname = urlparse(url).path.lstrip("/")
    admin_url = urlunparse(urlparse(url)._replace(path="/postgres"))
    log(f"database {dbname!r} does not exist — creating it")
    conn = psycopg2.connect(admin_url, connect_timeout=15)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s",
                    (dbname,))
        if not cur.fetchone():
            # dbname comes from our own DATABASE_URL, quoted as an
            # identifier by psycopg2's sql module would be nicer;
            # it is validated to a plain name here instead.
            if not dbname.replace("_", "").isalnum():
                raise RuntimeError(f"unsafe database name {dbname!r}")
            cur.execute(f'CREATE DATABASE "{dbname}"')
    conn.close()


def row_count(url):
    import psycopg2

    conn = psycopg2.connect(url, connect_timeout=15)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM disease_reports")
            return cur.fetchone()[0]
    finally:
        conn.close()


def main():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        log("DATABASE_URL is not set — refusing to start")
        return 1
    ensure_database(url)
    run([sys.executable, "db/migrate.py", "--db", url])
    count = row_count(url)
    if count == 0:
        log("disease_reports is empty — seeding from Zenodo original")
        raw = ROOT / "data" / "epiclim_final_data.csv"
        clean = ROOT / "data" / "epiclim_clean.csv"
        raw.parent.mkdir(parents=True, exist_ok=True)
        if not raw.exists():
            log(f"downloading {ZENODO_URL}")
            req = urllib.request.Request(
                ZENODO_URL,
                headers={"User-Agent": "epidemic-tracker-render-start/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, \
                    open(raw, "wb") as fh:
                fh.write(resp.read())
        run([sys.executable, "scripts/clean_epiclim.py",
             str(raw), str(clean)])
        run([sys.executable, "db/load.py", "--db", url,
             "--file", str(clean)])
    else:
        log(f"disease_reports already has {count} rows — not reloading")
    run([sys.executable, "db/load_infrastructure.py", "--db", url])
    port = os.environ.get("PORT", "8000")
    log(f"starting uvicorn on port {port}")
    os.chdir(ROOT / "build" / "backend")
    os.execvp(sys.executable,
              [sys.executable, "-m", "uvicorn", "main:app",
               "--host", "0.0.0.0", "--port", port])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
