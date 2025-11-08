#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

for p in 8501 8010 8000; do
  lsof -ti :$p | xargs -I{} kill -9 {} 2>/dev/null || true
done

pkill -f "uvicorn.*rag_server" 2>/dev/null || true
pkill -f "uvicorn.*app:app"    2>/dev/null || true
pkill -f "streamlit run streamlit_app.py" 2>/dev/null || true

echo "KenzoAI stopped."