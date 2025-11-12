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
LOGDIR="$BASE_DIR/logs"

echo "Processes:"
for svc in core rag ui; do
  file="$PIDDIR/$svc.pid"
  if [ -f "$file" ]; then
    pid=$(cat "$file" || true)
    if [ -n "${pid:-}" ] && ps -p "$pid" >/dev/null 2>&1; then
      echo "  $svc: RUNNING (pid $pid)"
    else
      echo "  $svc: NOT RUNNING"
    fi
  else
    echo "  $svc: NOT RUNNING"
  fi
done

echo ""
echo "Health:"
curl -fsS http://127.0.0.1:8000/health 2>/dev/null || echo "  core: DOWN"
curl -fsS http://127.0.0.1:8010/rag/health 2>/dev/null || echo "  rag: DOWN"
