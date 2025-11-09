#!/bin/zsh
set -euo pipefail

BASE="http://127.0.0.1:8000"
RAG="http://127.0.0.1:8010"

echo "▶ Health"
curl -fsS "$BASE/health" | grep -q '"status":"ok"' && echo "  ✓ core ok"
curl -fsS "$RAG/rag/health" | grep -q '"status":"ok"' && echo "  ✓ rag ok"

echo "▶ New conversation"
CID=$(curl -fsS -X POST "$BASE/history/conversations?agent=Home" | python -c "import sys, json; print(json.load(sys.stdin)['id'])")
echo "  cid=$CID"

echo "▶ Streaming"
curl -N -s -X POST "$BASE/chat_stream" -H "Content-Type: application/json" \
  -d "{\"prompt\":\"Say hi in one short sentence\",\"chat_id\":$CID,\"agent\":\"Home\"}" | head -c 80 >/dev/null && echo "  ✓ stream responded"

echo "▶ Suggestions"
curl -fsS "$BASE/suggest?agent=Home&chat_id=$CID&n=3" | grep -E '"suggest"|\"suggestions\"' >/dev/null && echo "  ✓ suggestions ok"

echo "▶ Portfolio"
curl -fsS "$BASE/portfolio/summary" | grep -E '"positions"|\"summary\"' >/dev/null && echo "  ✓ portfolio ok"

echo "▶ Cars digest"
curl -fsS -X POST "$BASE/cars/refresh" | grep -q '"ok": true' && echo "  ✓ cars refresh ok"
curl -fsS "$BASE/cars/digest" | grep -q '"overview"' && echo "  ✓ cars digest ok"

echo "▶ Travel"
curl -fsS "$BASE/travel/flights?origin=SFO&dest=JFK&depart=2025-12-01&pax=1" | grep -q '"flights"' && echo "  ✓ travel ok"

echo "▶ RAG upload + query"
TMP=$(mktemp).txt; echo "KenzoAI test doc about agents and embeddings." > "$TMP"
curl -fsS -F "file=@${TMP};type=text/plain" "$RAG/rag/upload" | grep -q '"ok": true' && echo "  ✓ rag upload ok"
curl -fsS "$RAG/rag/query?q=agents%20and%20embeddings&k=3" | grep -q '"matches"' && echo "  ✓ rag query ok"
rm "$TMP"

echo "ALL GREEN ✅"