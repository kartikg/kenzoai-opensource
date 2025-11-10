# KenzoAI Transformation Roadmap

> Objective: turn KenzoAI into a resilient multi-agent local AI server with grounded context, smart memory, reliable data pipelines, and solid operability.

## Phase 1 — Agent Router & Grounded Docs
1. Introduce a lightweight agent router inside `app.py`:
   - Define tool interfaces (doc search, investment snapshot, travel quotes, LinkedIn formatter, cars digest).
   - Route each chat request through a planner that decides which tools to call and blends tool outputs into the final prompt.
2. Wire the Docs agent to call a new `/rag/search` helper that injects retrieved chunks into the LLM prompt automatically.
3. Extend `streamlit_app.py` to surface tool traces (what was called, tokens, latency) so users see why an answer was produced.

## Phase 2 — Semantic Memory Lifecycle
1. Promote `memory_semantic.py` to the primary memory store:
   - After each conversation, summarize key facts + tasks and upsert with tags like `agent`, `topic`, `people`.
   - Before answering, recall the top-k memories scoped by agent to include in prompts.
2. Add pruning jobs (e.g., keep last N notes per tag and consolidate the rest into summaries).
3. Build a Streamlit Memory view to inspect, tag, and delete notes.

## Phase 3 — Unified RAG Pipeline
1. Consolidate `rag_server.py` and `rag_engine.py` into one service:
   - Stream uploads to disk, parse metadata (page numbers, filenames, MIME).
   - Deduplicate chunks by hash and keep an index of documents (list/query/delete).
2. Move embedding generation off the request thread by enqueuing tasks; respond immediately with job status.
3. Add retention policies: document list with sizes, delete API, and background sweeper for orphaned files.

## Phase 4 — Background Data Pipelines
1. Introduce a scheduler (APScheduler or simple asyncio tasks) that:
   - Refreshes yfinance quotes + portfolio summaries on intervals and caches them in SQLite/Redis.
   - Fetches travel/car digests from configured sources (or placeholder data) without blocking API requests.
2. Expose freshness timestamps + error states via `/health` and Streamlit Monitor tab.

## Phase 5 — Auth, Monitoring, and Tests
1. Add API auth tokens + CORS hardening; gate Streamlit API calls accordingly.
2. Instrument FastAPI and RAG services with structured logs + Prometheus metrics; surface them in SwiftBar/status scripts.
3. Expand automated tests:
   - Pytest suites for chat history, agent router logic, memory recall, CSV parsing, RAG ingestion, and API endpoints.
   - Keep existing shell smoke test as a top-level e2e check.

Each phase can be merged independently, but they build on one another. Phase 1 is the prerequisite for the rest, as it establishes a consistent agent-tool abstraction.
