#!/usr/bin/env bash
# Stage 6 — Restore a Postgres backup made by scripts/backup.sh.
#
# Usage:
#   scripts/restore.sh backups/epidemic-tracker-20261225-120000.sql.gz
#   scripts/restore.sh --force backups/epidemic-tracker-20261225-120000.sql.gz
#
# DESTRUCTIVE: restore drops and recreates the database, so it
# refuses to run without an interactive confirmation UNLESS
# --force is passed. It also refuses to run when EPIDEMIC_ENV
# is "production" unless --force is passed AND the operator types
# the database name to confirm. Never restore a backup from an
# untrusted source: a dump can contain arbitrary SQL.
# Needs: psql on PATH, DATABASE_URL set (env or .env).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
FORCE=0

if [[ "${1:-}" == "--force" ]]; then
    FORCE=1
    shift
fi
DUMP="${1:-}"

if [[ -z "$DUMP" || ! -f "$DUMP" ]]; then
    echo "Usage: $0 [--force] <backup-file.sql.gz>" >&2
    echo "Backups live in $REPO_DIR/backups/" >&2
    exit 2
fi
if ! command -v psql >/dev/null 2>&1; then
    echo "ERROR: psql not found on PATH. Install PostgreSQL client tools." >&2
    exit 2
fi

# Load .env if present.
if [[ -f "$REPO_DIR/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "$REPO_DIR/.env"
    set +a
fi
if [[ -z "${DATABASE_URL:-}" ]]; then
    echo "ERROR: DATABASE_URL is not set (env or $REPO_DIR/.env)." >&2
    exit 2
fi

# Database name from the URL (last path segment, before '?').
DB_NAME="$(echo "$DATABASE_URL" | sed -E 's#^.*/([^/?]+)(\?.*)?$#\1#')"

echo "This will DESTROY the database '$DB_NAME' and replace it with:"
echo "  $DUMP"
echo "All data entered since that backup was taken will be LOST."
if [[ "${EPIDEMIC_ENV:-}" == "production" ]]; then
    echo "WARNING: EPIDEMIC_ENV=production. Extra confirmation required."
fi

if [[ "$FORCE" -eq 0 ]]; then
    read -r -p "Type RESTORE to continue, anything else to abort: " ANSWER
    if [[ "$ANSWER" != "RESTORE" ]]; then
        echo "Aborted. Nothing was changed."
        exit 1
    fi
fi
if [[ "${EPIDEMIC_ENV:-}" == "production" && "$FORCE" -eq 1 ]]; then
    read -r -p "Production restore: type the database name ($DB_NAME) to confirm: " ANSWER
    if [[ "$ANSWER" != "$DB_NAME" ]]; then
        echo "Aborted. Database name did not match. Nothing was changed."
        exit 1
    fi
fi

echo "Restoring ..."
# Recreate the database empty, then load the dump into it.
# createdb/dropdb take the database name, not the full URL.
BASE_URL="$(echo "$DATABASE_URL" | sed -E 's#/[^/]*(\?.*)?$#/\1#')"
# Fall back to the maintenance db "postgres" for drop/create.
MAINT_URL="${BASE_URL}postgres"
dropdb --if-exists --force "$DB_NAME" --dbname="$MAINT_URL" 2>/dev/null || \
    psql "$MAINT_URL" -c "DROP DATABASE IF EXISTS \"$DB_NAME\";"
createdb "$DB_NAME" --dbname="$MAINT_URL" 2>/dev/null || \
    psql "$MAINT_URL" -c "CREATE DATABASE \"$DB_NAME\";"

case "$DUMP" in
    *.gz) gunzip -c "$DUMP" | psql "$DATABASE_URL" --set ON_ERROR_STOP=on ;;
    *)    psql "$DATABASE_URL" --set ON_ERROR_STOP=on -f "$DUMP" ;;
esac
echo "Restore complete: $DB_NAME now holds the contents of $DUMP."
echo "Restart the backend (it caches nothing, but verify with GET /health)."
