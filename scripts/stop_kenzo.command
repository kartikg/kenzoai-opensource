#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT="${KENZO_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/.env"
  set +a
fi
BASE_DIR="${KENZO_BASE_DIR:-$ROOT}"
PIDDIR="$BASE_DIR/pids"

stop_pid() {
  local file="$1"
  if [ -f "$file" ]; then
    local pid
    pid=$(cat "$file" || true)
    if [ -n "${pid:-}" ] && ps -p "$pid" >/dev/null 2>&1; then
      kill "$pid" || true
      sleep 0.5
      if ps -p "$pid" >/dev/null 2>&1; then
        kill -9 "$pid" || true
      fi
    fi
    rm -f "$file"
  fi
}

stop_pid "$PIDDIR/ui.pid"
stop_pid "$PIDDIR/rag.pid"
stop_pid "$PIDDIR/core.pid"

pkill -f "uvicorn app:app" 2>/dev/null || true
pkill -f "uvicorn rag_server:app" 2>/dev/null || true
pkill -f "streamlit_app.py" 2>/dev/null || true
pkill -f "streamlit run streamlit_app.py" 2>/dev/null || true

osascript -e 'display notification "KenzoAI services stopped." with title "KenzoAI Stopped"'
echo "KenzoAI stopped."
