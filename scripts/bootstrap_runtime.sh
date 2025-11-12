#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT="${KENZO_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
python_bin="${PYTHON:-python3}"

if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/.env"
  set +a
fi

BASE_DIR="${KENZO_BASE_DIR:-$ROOT/runtime}"
mkdir -p "$BASE_DIR"/logs "$BASE_DIR"/pids "$BASE_DIR"/uploads "$BASE_DIR"/portfolio/statements "$BASE_DIR"/rag_data "$BASE_DIR"/chroma

if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "Created .env from template. Update secrets before starting services."
fi

if [ ! -d "$ROOT/.venv" ]; then
  "$python_bin" -m venv "$ROOT/.venv"
  echo "Created virtual environment at $ROOT/.venv"
fi

# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
python -m pip install --upgrade pip
pip install -r "$ROOT/requirements.txt"

echo "Bootstrap complete. Set KENZO_BASE_DIR=$BASE_DIR in .env if you want to keep using this runtime directory."
