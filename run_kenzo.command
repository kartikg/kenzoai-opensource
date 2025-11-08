#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
mkdir -p logs data/chroma_db

# Ensure venv
if [ ! -d "venv" ]; then
  PYBIN="$(command -v python3.11 || command -v python3)"
  "$PYBIN" -m venv venv
fi

source venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -q fastapi "uvicorn[standard]" streamlit requests pandas chromadb pypdf ollama >/dev/null

# Start Ollama if needed
OLLAMA_BIN="$(command -v ollama || echo /opt/homebrew/opt/ollama/bin/ollama)"
if ! pgrep -f "ollama serve" >/dev/null 2>&1; then
  ("$OLLAMA_BIN" serve >/dev/null 2>&1 &)
  sleep 2
fi
"$OLLAMA_BIN" pull nomic-embed-text >/dev/null 2>&1 || true

# Kill ports
for p in 8010 8000 8501; do
  lsof -ti :$p | xargs -I{} kill -9 {} 2>/dev/null || true
done

# Start services
nohup python -m uvicorn rag_server:app --host 127.0.0.1 --port 8010 > logs/rag_embed.log 2>&1 &
nohup python -m uvicorn app:app --host 127.0.0.1 --port 8000 > logs/api.log 2>&1 &
nohup streamlit run streamlit_app.py --server.address=127.0.0.1 --server.port=8501 > logs/ui.log 2>&1 &

echo "KenzoAI started ✅"
echo "  API       → http://127.0.0.1:8000/health"
echo "  RAG       → http://127.0.0.1:8010/rag/health"
echo "  Streamlit → http://127.0.0.1:8501"