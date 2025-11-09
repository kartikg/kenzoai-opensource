#!/usr/bin/env bash
set -euo pipefail

ROOT="$HOME/Documents/KenzoAI"
PIDDIR="$ROOT/pids"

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