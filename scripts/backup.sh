#!/usr/bin/env bash
# Stage 6 — Back up the Postgres database with pg_dump.
#
# Usage:
#   scripts/backup.sh                 # uses DATABASE_URL from env / .env
#   DATABASE_URL=postgresql://... scripts/backup.sh
#
# Writes a timestamped, gzip-compressed dump to backups/
# (default: <repo>/backups, override with BACKUP_DIR), keeps the
# last 7 days and deletes older dumps. Exit code is non-zero on
# any failure — run it from cron and check the exit code.
# Needs: pg_dump on PATH, DATABASE_URL set (no password on the
# command line; use ~/.pgpass or PGPASSWORD from the environment).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$REPO_DIR/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"

# Load .env if present (same file the backend reads).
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
if ! command -v pg_dump >/dev/null 2>&1; then
    echo "ERROR: pg_dump not found on PATH. Install PostgreSQL client tools." >&2
    exit 2
fi

mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/epidemic-tracker-$STAMP.sql.gz"

echo "Backing up to $OUT ..."
pg_dump --format=plain --no-owner --no-privileges "$DATABASE_URL" | gzip > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"
echo "Backup written: $OUT ($(du -h "$OUT" | cut -f1))"

# Retention: delete dumps older than RETENTION_DAYS.
DELETED="$(find "$BACKUP_DIR" -name 'epidemic-tracker-*.sql.gz' -type f -mtime +"$RETENTION_DAYS" -print -delete | wc -l)"
echo "Retention: kept last $RETENTION_DAYS days, deleted $DELETED old dump(s)."
