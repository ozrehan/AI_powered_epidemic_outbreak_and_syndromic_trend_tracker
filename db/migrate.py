#!/usr/bin/env python3
"""Phase 1 — Apply numbered Postgres migrations, in order.

Usage:
    python db/migrate.py --db postgresql://user:pass@host:5432/db

Applies every *.sql file in db/migrations/ that is not already recorded
in schema_migrations, in filename order, each in its own transaction.
Exits non-zero and stops at the first failure, leaving earlier
migrations applied and the failed one unrecorded.
Only the Python standard library + psycopg2 are needed.
"""

import argparse
import os
import sys
from pathlib import Path

# Small .env loader (stdlib only — same approach as build/backend/auth.py).
# Lets `python db/migrate.py` pick up DATABASE_URL from the repo-root
# .env (or build/backend/.env) without exporting it by hand. Existing
# environment variables always win; nothing here prints a value.
_REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    for path in (_REPO_ROOT / ".env", _REPO_ROOT / "build" / "backend" / ".env"):
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    key, value = key.strip(), value.strip().strip("'\"")
                    # Expand ${OTHER_VAR} from values already in the
                    # environment (e.g. DATABASE_URL built from
                    # POSTGRES_PASSWORD, listed above it in .env).
                    while "${" in value:
                        start = value.find("${")
                        end = value.find("}", start)
                        if end == -1:
                            break
                        var = value[start + 2:end]
                        value = value[:start] + os.environ.get(var, "") + value[end + 1:]
                    if key and key not in os.environ:
                        os.environ[key] = value
        except FileNotFoundError:
            pass


_load_dotenv()

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def main():
    ap = argparse.ArgumentParser(description="Apply Phase 1 migrations")
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", ""),
                    help="Postgres URL (or set DATABASE_URL)")
    ap.add_argument("--migrations", default=str(MIGRATIONS_DIR))
    args = ap.parse_args()
    if not args.db:
        print("ERROR: no database URL. Pass --db or set DATABASE_URL.", file=sys.stderr)
        return 2
    import psycopg2

    files = sorted(Path(args.migrations).glob("*.sql"))
    if not files:
        print(f"ERROR: no migration files in {args.migrations}", file=sys.stderr)
        return 2
    conn = psycopg2.connect(args.db)
    try:
        # The migrations table itself is created by 001_init.sql, so
        # bootstrap it here if it does not exist yet.
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                        "(version TEXT PRIMARY KEY, "
                        "applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations")
            applied = {r[0] for r in cur.fetchall()}
        for path in files:
            version = path.stem  # e.g. '001_init'
            if version in applied:
                print(f"already applied: {version}")
                continue
            print(f"applying: {version} ({path.name}) ...", end=" ", flush=True)
            sql = path.read_text(encoding="utf-8")
            with conn.cursor() as cur:
                cur.execute(sql)
            conn.commit()
            print("ok")
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations ORDER BY version")
            print("applied versions:", [r[0] for r in cur.fetchall()])
        return 0
    except Exception as exc:  # noqa: BLE001 - report the failing migration
        conn.rollback()
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
