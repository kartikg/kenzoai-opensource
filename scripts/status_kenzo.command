#!/usr/bin/env bash
set -euo pipefail

ROOT="$HOME/Documents/KenzoAI"
PIDDIR="$ROOT/pids"
LOGDIR="$ROOT/logs"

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

echo ""
echo "Logs tail:"
for f in core rag ui; do
  file="$LOGDIR/$f.log"
  if [ -f "$file" ]; then
    echo "---- $f.log ----"
    tail -n 15 "$file" || true
  fi
done