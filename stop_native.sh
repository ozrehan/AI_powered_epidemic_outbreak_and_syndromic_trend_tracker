#!/usr/bin/env bash
# Stop a native (no-Docker) run started by ./start_native.sh.
# Usage (repo root):  ./stop_native.sh
set -euo pipefail
cd "$(dirname "$0")"

stopped=0
if [ -f .native_pids ]; then
  while read -r pid; do
    if [ -n "$pid" ] && kill "$pid" 2>/dev/null; then
      echo "Stopped process $pid."
      stopped=1
    fi
  done < .native_pids
  rm -f .native_pids
fi
# Fallback: anything still listening with our command lines.
for pattern in "uvicorn main:app" "vite --host 127.0.0.1"; do
  pids=$(pgrep -f "$pattern" || true)
  for pid in $pids; do
    kill "$pid" 2>/dev/null && { echo "Stopped process $pid ($pattern)."; stopped=1; } || true
  done
done
[ "$stopped" -eq 1 ] || echo "Nothing to stop — no native backend/frontend processes found."
