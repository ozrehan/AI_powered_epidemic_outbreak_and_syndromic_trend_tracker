#!/usr/bin/env bash
# Docker setup (Linux / macOS) — OPTIONAL now.
# The default setup for the laptop is the NATIVE one (no Docker):
#   ./setup_native.sh   then   ./start_native.sh
# Use this script only if you prefer Docker. It does the same thing
# (Postgres 16 + TimescaleDB in a container) instead of local Postgres.
# Usage: ./setup.sh
# Checks Docker, starts Postgres 16 + TimescaleDB, applies migrations,
# loads data/epiclim_clean.csv. Stops with a clear message if anything
# is missing. Safe to re-run: migrations and the load are idempotent.
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "ERROR: $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "Docker is not installed or not on PATH. Install Docker Desktop / Docker Engine first."
docker compose version >/dev/null 2>&1 || fail "docker compose is not available. Update Docker."
command -v python3 >/dev/null 2>&1 || fail "python3 is not installed."
python3 -c "import psycopg2" 2>/dev/null || fail "psycopg2 is not installed. Run: pip install psycopg2-binary"
[ -f data/epiclim_clean.csv ] || fail "data/epiclim_clean.csv is missing. Copy the file there first (see db/README.md)."

# SAFETY (27 Dec 2026): the old script silently used the password
# "changeme" when none was set. A known default password is a
# security hole, so it now stops instead. Set POSTGRES_PASSWORD in
# .env (setup_native generates a random one) and re-run.
[ -n "${POSTGRES_PASSWORD:-}" ] || [ -n "${DATABASE_URL:-}" ] || fail "POSTGRES_PASSWORD is not set. Run ./setup_native.sh first (it generates a random password), or set POSTGRES_PASSWORD in .env — do not use 'changeme'."
DB_URL="${DATABASE_URL:-postgresql://${POSTGRES_USER:-epidemic}:${POSTGRES_PASSWORD}@localhost:${POSTGRES_PORT:-5432}/${POSTGRES_DB:-epidemic_tracker}}"

echo "Starting Postgres 16 + TimescaleDB..."
docker compose up -d db
echo "Waiting for Postgres to answer..."
for _ in $(seq 1 30); do
  if docker compose exec -T db pg_isready -U "${POSTGRES_USER:-epidemic}" -d "${POSTGRES_DB:-epidemic_tracker}" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
docker compose exec -T db pg_isready -U "${POSTGRES_USER:-epidemic}" -d "${POSTGRES_DB:-epidemic_tracker}" \
  || fail "Postgres did not become ready. Run 'docker compose logs db' to see why."

echo "Applying migrations..."
python3 db/migrate.py --db "$DB_URL"
echo "Loading data/epiclim_clean.csv..."
python3 db/load.py --db "$DB_URL"
echo
echo "Setup done. Check the summary above: expect 8,984 rows loaded."
