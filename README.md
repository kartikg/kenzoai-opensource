
📘 KenzoAI — Personal AI System

KenzoAI is your always-on, private AI assistant that runs locally on your Mac.
It combines RAG (Retrieval Augmented Generation), local LLM inference (Ollama / Llama3), and custom agents to assist you across personal and professional tasks — from investments to travel planning, LinkedIn posts, and more.

⸻

⚙️ Core Features

Feature	Description
🧠 Personal AI Server	Runs locally using FastAPI, Streamlit, and Ollama for chat, RAG, and embeddings.
📈 Investment Agent	Reads your portfolio CSVs/PDFs, tracks performance, and suggests daily rebalances inside the Investment tab.
📄 Statement Upload Workspace	Upload Fidelity/Schwab/etc. statements (CSV + PDF) and manage/delete them directly from the UI.
🌍 Travel Agent	Plans trips, suggests hotels and activities, and can integrate with live APIs later.
🚗 Cars Agent	Monitors car news, upcoming models, and personalized recommendations.
💼 LinkedIn Agent	Generates professional posts from a topic prompt and posting frequency.
💬 Home Chat Interface	ChatGPT-like Streamlit UI with persistent chat memory, multi-agent support, and streaming responses.
🧩 Local Embeddings	All uploads are embedded on-device (no downloads) so multi-agent chats can reference docs + statements privately.
☕️ SwiftBar Integration	Menu bar controller for start/stop/restart/status of the entire KenzoAI stack.
🪄 macOS Native Integration	Notifications for start/stop, automatic health checks, and live log view.


⸻

🧭 Local Setup

1️⃣ Prerequisites
	•	macOS with Apple Silicon (M1/M2/M3)
	•	Python 3.11+
	•	Ollama￼ installed and running
	•	Homebrew￼ (for SwiftBar & dependencies)

⸻

2️⃣ Quick Start
	1.	git clone https://github.com/you/KenzoAI-opensource.git && cd KenzoAI-opensource
	2.	./scripts/bootstrap_runtime.sh (creates `.venv`, installs deps, copies `.env`, and prepares `runtime/`)
	3.	Update `.env` with your API key + Ollama settings (template values are placeholders only)
	4.	./scripts/start_kenzo.command to launch API, RAG server, and Streamlit
	5.	Navigate to http://localhost:8501 to use the UI; credentials are whatever you set in `.env`

Manual setup (if you prefer to do it yourself):
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
echo "KENZO_BASE_DIR=$(pwd)/runtime" >> .env
mkdir -p runtime
```
Then follow the same start/stop commands below.

⸻

📁 Runtime Layout

Repository root
├── app.py / rag_server.py / streamlit_app.py
├── scripts/*.command         # macOS helpers & SwiftBar integration
├── scripts/bootstrap_runtime.sh # optional one-shot bootstrapper
├── samples/                  # Safe demo CSVs for testing
├── tests/                    # Pytest suites + e2e shell test
└── .env                      # Not committed; copied from .env.example

$KENZO_BASE_DIR (defaults to repo root unless overridden)
├── logs/                     # core.log, rag.log, ui.log
├── pids/                     # service PID files
├── chroma/                   # embedding store (auto-created)
├── rag_data/                 # document chunks
├── uploads/                  # user-provided docs
└── portfolio/statements/     # user CSV/PDF statements (local only)


⸻

🚀 Starting and Stopping KenzoAI

✅ Start manually

./scripts/start_kenzo.command
	• Loads `.env`, sets `KENZO_BASE_DIR`, activates `.venv`, and runs all services.

🛑 Stop manually

./scripts/stop_kenzo.command

🔄 Restart or check status

./scripts/restart_kenzo.command
./scripts/status_kenzo.command

Prefer manual processes? In separate terminals, run:
```
source .venv/bin/activate
uvicorn app:app --host 127.0.0.1 --port 8000
uvicorn rag_server:app --host 127.0.0.1 --port 8010
streamlit run streamlit_app.py --server.port 8501
```


⸻

🗂️ Sample Data & Privacy

- `samples/portfolio/*.csv` are fully synthetic Fidelity/Schwab statements that exercise the ingestion flow without exposing real holdings.
- Upload directories (`uploads/`, `rag_data/`, `portfolio/statements/`) are gitignored and created at runtime so no personal data is ever tracked.
- If you need demo docs for RAG, drop any public PDFs into `${KENZO_BASE_DIR}/uploads/`; they remain local to your machine.
- Before publishing changes, run `git status`—only source files, scripts, docs, and synthetic samples should ever appear in commits.

⸻

🖥️ SwiftBar Menu Bar Helper
	1.	Install SwiftBar:

brew install --cask swiftbar


	2.	Plugin location:

~/Library/Application Support/SwiftBar/plugins/KenzoAI.10s.sh


	3.	You’ll see KenzoAI ● in the top macOS menu bar:
	•	🟢 Green = all services running
	•	🔴 Red = stopped or unhealthy
	•	Includes live logs, Start/Stop/Restart buttons
	4.	To auto-launch on startup:
	•	System Settings → General → Login Items → add SwiftBar.app

⸻

🧩 Next Roadmap

Feature	Status
🧠 Vector Embedding + Memory Store	🚧 In Progress
🪶 Chat history persistence	✅ Implemented (base version)
🔗 Live API integrations (Yahoo Finance, Travel, etc.)	🚧 Planned
🪄 SwiftBar logo icon (KenzoAI branding)	⏸ To revisit
🤖 Agent Auto-suggestions fix	🚧 In progress
🧭 iOS App access (remote)	💡 Future milestone


⸻

💡 Future Vision

KenzoAI will evolve into a fully agentic, context-aware personal assistant that:
	•	Monitors your portfolio and sends actionable insights
	•	Manages your travel, bookings, and personal notes
	•	Generates and posts LinkedIn updates automatically
	•	Syncs securely across iPhone, iPad, and Mac
	•	Runs privately with on-device LLMs (no data leaks)

⸻

👨‍💻 Created & Maintained by

Kartik Gupta
AI | Program Management | Research | Innovation

⸻

📄 Statement Upload & Portfolio Sync

- Open the **Statement Upload** workspace in Streamlit to ingest brokerage statements and manage them in one place.
- Supported file types: **CSV** (preferred) and **PDF**. The CSV parser understands Fidelity/Schwab headers such as `"Qty (Quantity)"`, `"Mkt Val (Market Value)"`, etc. PDFs are chunked for RAG context but do not currently populate the dashboard.
- Uploaded files are stored under `${KENZO_BASE_DIR}/portfolio/statements/` (defaults to `<repo>/portfolio/statements`). Delete a row from the UI to remove both the on-disk file and its embeddings.
- Want sample data? Drop the sanitized CSVs from `samples/portfolio/` into the uploader—they match the supported Fidelity/Schwab schemas.
- The Investment tab now uses `/portfolio/summary`, which pulls the latest parsed CSV holdings (with automatic re-parsing if needed) so the table and metrics always match your uploads.

🧪 Monitor Tab Smoke Tests

- The **Monitor** workspace now includes buttons to run the docs-upload smoke test (`tests/test_docs_upload.py`) and the end-to-end shell suite (`kenzo_e2e_test.sh`).
- Each run streams logs into the UI, timestamps the result, and lets you re-run after code changes without leaving Streamlit.

⚙️ Config Notes

- Copy `.env.example` to `.env` to keep secrets and machine-specific overrides. All helper scripts auto-source this file.
- All paths (DB, chroma, statements, logos) can be overridden via `KENZO_BASE_DIR` or per-resource env vars (see `kenzo_config.py`).
- `KENZO_API_BASE_URL` / `KENZO_RAG_BASE_URL` allow pointing the UI at remote servers if you deploy the FastAPI or RAG services elsewhere.
- Chroma now uses local hash embeddings by default—no external downloads—so uploads stay fast and private.
- Set `KENZO_API_KEY` to require authenticated access to every FastAPI endpoint. The Streamlit app and scripts read the same variable so no manual tokens are needed locally.
- Lock down browser origins by setting `KENZO_ALLOWED_ORIGINS` (comma-separated) if you proxy the API/UI elsewhere.
- Background refreshers for portfolio data and the car digest run automatically; view their freshness in the Monitor tab or via `/status/caches`.

🔐 API Key & Auth

1. Export `KENZO_API_KEY="your-secret"` before starting the servers (add it to your shell profile or a `.env` file sourced by the `start_kenzo` scripts).
2. Optional: export `KENZO_ALLOWED_ORIGINS="http://localhost:8501,http://127.0.0.1:8501"` to restrict browsers that can call the API.
3. Any external client must send either `X-KENZO-API-KEY: your-secret` or `Authorization: Bearer your-secret` on every request.

🧠 Memory & Docs

- Conversational summaries and semantic memories are stored automatically per-agent. Inspect, tag, and delete notes from the new **Memory Console** tab.
- The Docs workspace now keeps a full catalog of ingested files (status, chunk counts, errors). You can delete old documents directly from the UI; uploads are deduplicated via content hashes so re-ingesting the same file is instantaneous.

📊 Background Data Pipelines

- Portfolio metrics are refreshed by a scheduler (default every 5 minutes) so `/portfolio/summary` returns instantly.
- The Cars digest pulls a local placeholder feed hourly (customize this worker later for real APIs). Manual refresh buttons call the same background service.
- Monitor → “Data Refreshers” shows last update timestamps and any errors surfaced by the workers.

🧪 Testing

- `tests/test_api_auth.py` verifies API-key enforcement.
- `tests/test_docs_upload.py` now waits for the asynchronous RAG ingestion job before querying; run it while `rag_server.py` is up.
- `kenzo_e2e_test.sh` remains the end-to-end shell suite (health checks, streaming, portfolio, cars, travel, RAG).
