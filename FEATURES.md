# KenzoAI Feature Manifest (v0.3)
Backend:
- [x] /health
- [x] /history/* (create/list/delete, messages)
- [x] /chat, /chat_stream (unified) with memory+history
- [x] /suggest
- [x] /portfolio/summary
- [x] /travel/flights
- [x] /linkedin/generate
- [x] /cars/digest, /cars/refresh
- [x] /memory, /memory/upsert

RAG:
- [x] /rag/health
- [x] /rag/upload

UI:
- [x] Home chat (streaming)
- [x] Investment tab (dashboard + chat)
- [x] Travel tab (tools + chat)
- [x] Docs tab (upload + chat)
- [x] LinkedIn tab (generate + chat)
- [x] Cars tab (digest + chat)
- [x] Monitor (health, token counters, client logs)
- [x] Dark/Light toggle + logos
- [x] Suggestion buttons (queue→rerun→fire)