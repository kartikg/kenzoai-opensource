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
export KENZO_BASE_DIR="$BASE_DIR"
VENV="${KENZO_VENV_DIR:-$ROOT/venv}"
if [ ! -d "$VENV" ] && [ -d "$ROOT/.venv" ]; then
  VENV="$ROOT/.venv"
fi
LOGDIR="$BASE_DIR/logs"
PIDDIR="$BASE_DIR/pids"

mkdir -p "$LOGDIR" "$PIDDIR"
cd "$ROOT"

if [ ! -d "$VENV" ]; then
  osascript -e 'display notification "Missing venv. Activate your KenzoAI venv first." with title "KenzoAI Start Failed"'
  echo "Missing Python venv at $VENV"
  exit 1
fi

source "$VENV/bin/activate"

bash "$ROOT/scripts/stop_kenzo.command" >/dev/null 2>&1 || true

nohup python -m uvicorn app:app --host 127.0.0.1 --port 8000 >"$LOGDIR/core.log" 2>&1 & echo $! > "$PIDDIR/core.pid"
nohup python -m uvicorn rag_server:app --host 127.0.0.1 --port 8010 >"$LOGDIR/rag.log" 2>&1 & echo $! > "$PIDDIR/rag.pid"
nohup python -m streamlit run streamlit_app.py --server.port 8501 >"$LOGDIR/ui.log" 2>&1 & echo $! > "$PIDDIR/ui.pid"

tries=40
until curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; do
  sleep 0.25
  tries=$((tries-1))
  if [ $tries -le 0 ]; then
    osascript -e 'display notification "Core API failed to start. See logs." with title "KenzoAI"'
    echo "Core API failed to start. Check $LOGDIR/core.log"
    exit 1
  fi
done

osascript -e 'display notification "KenzoAI is running on http://localhost:8501" with title "KenzoAI Started"'
echo "KenzoAI started."
