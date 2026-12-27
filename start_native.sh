#!/usr/bin/env bash
# Start the epidemic tracker WITHOUT Docker (Linux / macOS).
# Usage (repo root):
#   ./start_native.sh          start backend + frontend, stop with Ctrl+C
#   ./start_native.sh stop     stop a detached run (see stop_native.sh)
# Requires ./setup_native.sh to have been run once.
# Backend: uvicorn on http://127.0.0.1:8000 — Frontend: Vite dev on :5173.
# Logs: logs/backend-native.log, logs/frontend-native.log
# PIDs: .native_pids
set -euo pipefail
cd "$(dirname "$0")"

if [ "${1:-}" = "stop" ]; then
  exec ./stop_native.sh
fi

fail() { echo "ERROR: $*" >&2; exit 1; }

[ -f .env ] || fail "No .env file. Run ./setup_native.sh first."
set -a
# shellcheck disable=SC1091
. ./.env
set +a
[ -n "${JWT_SECRET:-}" ] || fail "JWT_SECRET is empty in .env. Run ./setup_native.sh (it generates one) or set it by hand."
[ -d .venv ] || fail "No .venv — run ./setup_native.sh first."
command -v npm >/dev/null 2>&1 || fail "npm is not on PATH."

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
DB_URL="${DATABASE_URL:-postgresql://${POSTGRES_USER:-epidemic}:${POSTGRES_PASSWORD:-}@localhost:${POSTGRES_PORT:-5432}/${POSTGRES_DB:-epidemic_tracker}}"
export DATABASE_URL="$DB_URL"
export JWT_SECRET
export SMS_PROVIDER="${SMS_PROVIDER:-msg91}"
export SMS_TEST_MODE="${SMS_TEST_MODE:-true}"
export EMAIL_TEST_MODE="${EMAIL_TEST_MODE:-true}"
mkdir -p logs

pg_isready -h localhost -p "${POSTGRES_PORT:-5432}" >/dev/null 2>&1 \
  || fail "Postgres is not running on localhost:${POSTGRES_PORT:-5432}. Start it (Linux: sudo pg_ctlcluster 16 main start) and try again."

cleanup() {
  echo
  echo "Stopping backend + frontend..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  rm -f .native_pids
  exit 0
}
trap cleanup INT TERM

echo "Starting backend (uvicorn) on http://127.0.0.1:$BACKEND_PORT ..."
# The whole ( cd … && exec … ) runs in the background; exec replaces
# the subshell with uvicorn, so $! IS the uvicorn pid.
(cd build/backend && exec ../../.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port "$BACKEND_PORT" > ../../logs/backend-native.log 2>&1) &
BACKEND_PID=$!

echo "Starting frontend (Vite dev) on http://127.0.0.1:$FRONTEND_PORT ..."
(cd build/frontend && exec npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" > ../../logs/frontend-native.log 2>&1) &
FRONTEND_PID=$!
printf '%s\n%s\n' "$BACKEND_PID" "$FRONTEND_PID" > .native_pids

echo "Waiting for the backend to answer..."
ok=0
for _ in $(seq 1 60); do
  if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$BACKEND_PORT/', timeout=2)" 2>/dev/null; then ok=1; break; fi
  sleep 2
done
[ "$ok" -eq 1 ] || { echo "Backend did not answer. Last log lines:"; tail -20 logs/backend-native.log; fail "see logs/backend-native.log"; }

echo "Waiting for the frontend to answer..."
ok=0
for _ in $(seq 1 30); do
  if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$FRONTEND_PORT/', timeout=2)" 2>/dev/null; then ok=1; break; fi
  sleep 2
done
[ "$ok" -eq 1 ] || { echo "Frontend did not answer. Last log lines:"; tail -20 logs/frontend-native.log; fail "see logs/frontend-native.log"; }

echo
echo "================ TRACKER IS RUNNING (native, no Docker) ================"
echo "Dashboard: http://127.0.0.1:$FRONTEND_PORT"
echo "Backend:   http://127.0.0.1:$BACKEND_PORT  (docs: /docs)"
echo "Logs:      logs/backend-native.log  logs/frontend-native.log"
echo "Stop:      press Ctrl+C, or run ./stop_native.sh from another terminal"
echo "======================================================================"
wait "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
cleanup
