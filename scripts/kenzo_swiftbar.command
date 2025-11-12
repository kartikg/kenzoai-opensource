#!/usr/bin/env bash
# SwiftBar plugin for KenzoAI
# <bitbar.title>KenzoAI</bitbar.title>
# <bitbar.version>v1.0</bitbar.version>
# <bitbar.author>Your Name</bitbar.author>
# <bitbar.desc>Control KenzoAI services from the macOS menu bar.</bitbar.desc>

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT="${KENZO_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/.env"
  set +a
fi
BASE_DIR="${KENZO_BASE_DIR:-$ROOT}"
LOGDIR="$BASE_DIR/logs"
PIDDIR="$BASE_DIR/pids"

health_icon="🔴"
if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1 && curl -fsS http://127.0.0.1:8010/rag/health >/dev/null 2>&1; then
  health_icon="🟢"
fi

echo "$health_icon KenzoAI"
echo "---"
echo "Start | bash='$ROOT/scripts/start_kenzo.command' terminal=false"
echo "Stop | bash='$ROOT/scripts/stop_kenzo.command' terminal=false"
echo "Restart | bash='$ROOT/scripts/restart_kenzo.command' terminal=false"
echo "Status | bash='$ROOT/scripts/status_kenzo.command' terminal=true"
echo "---"
echo "Logs"
for f in core rag ui; do
  file="$LOGDIR/$f.log"
  if [ -f "$file" ]; then
    echo "$f log | bash='/usr/bin/tail -n 50 $file' terminal=true"
  fi
done
