#!/usr/bin/env bash
# Native (no-Docker) setup for the epidemic tracker — Linux / macOS.
# Usage (repo root):  ./setup_native.sh
#
# This is the DEFAULT setup for the laptop. Docker is optional now —
# see docker-compose.yml if you prefer containers.
#
# What it does:
#   1. Checks Python 3.11+, Node 20+, and a local PostgreSQL 16
#      (installed with apt / the official installer, NOT Docker).
#      It NEVER installs PostgreSQL itself — if psql is missing it
#      stops and tells you how to install it (27 Dec 2026 safety
#      fix: the old version ran `sudo apt-get install postgresql`
#      on its own).
#   2. Creates .env from .env.example if missing, and fills in a
#      random POSTGRES_PASSWORD and JWT_SECRET if those lines are
#      blank (never printed).
#   3. Creates the Postgres role + database if missing, and starts
#      the local cluster if it is down (Debian: pg_ctlcluster).
#   4. Runs db/migrate.py, then db/load.py on data/epiclim_clean.csv
#      (expect 8,984 rows / 796,427 cases).
#   5. Creates .venv, installs the backend requirements, and runs
#      `npm install` for the frontend.
# Safe to re-run: migrations and the load are idempotent.
# Then start everything with:  ./start_native.sh
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "ERROR: $*" >&2; exit 1; }

# --- 0. .env ---------------------------------------------------------------
if [ ! -f .env ]; then
  [ -f .env.example ] || fail ".env.example is missing — are you in the repo root?"
  cp .env.example .env
  echo "Created .env from .env.example — fill in the SMS/email lines later (see docs/NEEDS_FROM_ME.md)."
fi
# Fill in a random database password + JWT secret if those lines are
# blank. Values are written to .env only, never printed.
python3 - <<'PYEOF'
import re, secrets
from pathlib import Path
p = Path(".env")
text = p.read_text(encoding="utf-8")
def fill(key, value):
    global text
    m = re.search(rf"(?m)^{key}=\s*$", text)
    if m:
        text = text[:m.start()] + f"{key}={value}" + text[m.end():]
        return True
    if not re.search(rf"(?m)^{key}=", text):
        text += f"\n{key}={value}\n"
        return True
    return False
changed = []
if fill("POSTGRES_PASSWORD", secrets.token_hex(16)):
    changed.append("POSTGRES_PASSWORD (generated)")
if fill("JWT_SECRET", secrets.token_hex(32)):
    changed.append("JWT_SECRET (generated)")
if changed:
    p.write_text(text, encoding="utf-8")
    print("Generated and saved to .env (not shown here): " + ", ".join(changed))
PYEOF

# Load .env into the environment (existing variables win).
set -a
# shellcheck disable=SC1091
. ./.env
set +a

PG_USER="${POSTGRES_USER:-epidemic}"
PG_DB="${POSTGRES_DB:-epidemic_tracker}"
PG_PORT="${POSTGRES_PORT:-5432}"
DB_URL="${DATABASE_URL:-postgresql://${PG_USER}:${POSTGRES_PASSWORD:-}@localhost:${PG_PORT}/${PG_DB}}"
[ -n "${POSTGRES_PASSWORD:-}" ] || fail "POSTGRES_PASSWORD is empty in .env and could not be generated. Set it by hand."
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

# --- 1. Tool checks ----------------------------------------------------------
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" \
  || fail "Python 3.11+ is required (found: $(python3 --version 2>&1)). Install it from https://www.python.org/downloads/"
command -v node >/dev/null 2>&1 || fail "Node.js 20+ is not installed. Install it from https://nodejs.org/ (LTS)."
node -e "process.exit(process.versions.node.split('.')[0] >= 20 ? 0 : 1)" \
  || fail "Node.js 20+ is required (found: $(node --version)). Update Node."
command -v npm >/dev/null 2>&1 || fail "npm is not installed (it comes with Node.js)."

if ! command -v psql >/dev/null 2>&1; then
  # SAFETY (27 Dec 2026): this script used to run
  # `sudo apt-get install postgresql` by itself when psql was
  # missing. That installs system software without the user
  # choosing to, and it is what a "my system changed" report
  # looks like. It now STOPS and tells you how to install
  # PostgreSQL yourself. Nothing is installed by this script.
  fail "PostgreSQL 16 is not installed (psql not on PATH). Install it first (see docs/DEPLOYMENT.md §2: apt on Linux, EDB installer on Windows), then re-run this script. This script never installs system software itself."
fi
command -v psql >/dev/null 2>&1 || fail "psql is still not on PATH after install. Add the PostgreSQL bin folder to PATH and re-run."
echo "PostgreSQL client: $(psql --version)"

# --- 2. Local Postgres running? ----------------------------------------------
if ! pg_isready -h localhost -p "$PG_PORT" >/dev/null 2>&1; then
  echo "Local Postgres is not answering on port $PG_PORT — trying to start it..."
  started=0
  if command -v pg_lsclusters >/dev/null 2>&1; then
    for cluster in $(pg_lsclusters --no-header 2>/dev/null | awk '{print $1" "$2}'); do
      ver="${cluster%% *}"; name="${cluster##* }"
      if sudo -n pg_ctlcluster "$ver" "$name" start 2>/dev/null; then started=1; break; fi
    done
  fi
  if [ "$started" -eq 0 ] && command -v pg_ctlcluster >/dev/null 2>&1; then
    sudo -n pg_ctlcluster 16 main start 2>/dev/null && started=1 || true
  fi
  pg_isready -h localhost -p "$PG_PORT" >/dev/null 2>&1 || fail \
    "Postgres is not running on localhost:$PG_PORT. Start it (Linux: sudo pg_ctlcluster 16 main start) and re-run."
fi
echo "Postgres is answering on localhost:$PG_PORT."

# --- 3. Role + database -------------------------------------------------------
# Superuser connection: Debian/Ubuntu uses the postgres OS user via sudo;
# otherwise fall back to psql as the current user (works when that user
# is a Postgres superuser, e.g. a Homebrew install on macOS).
if sudo -n -u postgres psql -tAc "SELECT 1" >/dev/null 2>&1; then
  SUPER_PSQL="sudo -n -u postgres psql"
elif psql -U postgres -h localhost -p "$PG_PORT" -tAc "SELECT 1" >/dev/null 2>&1; then
  SUPER_PSQL="psql -U postgres -h localhost -p $PG_PORT"
else
  fail "Cannot connect to Postgres as a superuser. On Debian/Ubuntu run this script with passwordless sudo, or create the role/database by hand (see docs/DEPLOYMENT.md §2) and re-run."
fi
# Escape single quotes for the SQL literal (password is never echoed).
ESC_PASS=$(printf '%s' "$POSTGRES_PASSWORD" | sed "s/'/''/g")
if ! $SUPER_PSQL -tAc "SELECT 1 FROM pg_roles WHERE rolname='$PG_USER'" | grep -q 1; then
  echo "Creating Postgres role '$PG_USER'..."
  $SUPER_PSQL -c "CREATE ROLE \"$PG_USER\" LOGIN PASSWORD '$ESC_PASS'" >/dev/null
else
  $SUPER_PSQL -c "ALTER ROLE \"$PG_USER\" WITH LOGIN PASSWORD '$ESC_PASS'" >/dev/null
fi
if ! $SUPER_PSQL -tAc "SELECT 1 FROM pg_database WHERE datname='$PG_DB'" | grep -q 1; then
  echo "Creating database '$PG_DB'..."
  $SUPER_PSQL -c "CREATE DATABASE \"$PG_DB\" OWNER \"$PG_USER\"" >/dev/null
fi
echo "Database '$PG_DB' ready (role '$PG_USER')."

# --- 4. Data file -------------------------------------------------------------
[ -f data/epiclim_clean.csv ] || fail "data/epiclim_clean.csv is missing. Copy the file there first (see db/README.md)."

# --- 5. Python venv + psycopg2 FIRST (migrate/load need it) ------------------
if [ ! -d .venv ]; then
  echo "Creating virtual environment (.venv)..."
  python3 -m venv .venv
fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q psycopg2-binary
.venv/bin/python -c "import psycopg2" \
  || fail "psycopg2 is not installed in .venv. Run: .venv/bin/pip install psycopg2-binary"

# --- 6. Migrations + load ------------------------------------------------------
echo "Applying migrations..."
.venv/bin/python db/migrate.py --db "$DB_URL"
echo "Loading data/epiclim_clean.csv..."
.venv/bin/python db/load.py --db "$DB_URL"

# --- 7. Backend requirements ----------------------------------------------------
echo "Installing backend requirements (this can take a few minutes the first time)..."
.venv/bin/pip install -q -r build/backend/requirements.txt pytest

# --- 8. Frontend dependencies ---------------------------------------------------
echo "Installing frontend dependencies..."
(cd build/frontend && npm install --no-audit --no-fund)

# --- Summary -------------------------------------------------------------------
echo
echo "================ NATIVE SETUP DONE (no Docker) ================"
echo "Database:  Postgres 16 on localhost:$PG_PORT, database '$PG_DB'"
echo "             (TimescaleDB is NOT required — plain Postgres works;"
echo "              the migration leaves disease_reports a plain table.)"
echo "Backend:   start with ./start_native.sh — http://127.0.0.1:$BACKEND_PORT"
echo "Dashboard: start with ./start_native.sh — http://127.0.0.1:$FRONTEND_PORT"
echo "Check the summary above: expect 8,984 rows loaded."
echo "Next:      ./start_native.sh"
echo "           python3 scripts/check_env.py   (see what .env still needs)"
echo "==============================================================="
