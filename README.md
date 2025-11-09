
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

2️⃣ Folder Structure

~/Documents/KenzoAI/
├── app.py                     # Core FastAPI backend
├── rag_server.py              # RAG server
├── streamlit_app.py           # UI frontend
├── embeddings/                # (to be added later)
├── scripts/
│   ├── start_kenzo.command
│   ├── stop_kenzo.command
│   ├── restart_kenzo.command
│   └── status_kenzo.command
├── logo/
│   ├── darklogo.png
│   └── lightlogo.png
├── logs/
│   ├── core.log
│   ├── rag.log
│   └── ui.log
└── README.md


⸻

🚀 Starting and Stopping KenzoAI

✅ Start manually

~/Documents/KenzoAI/scripts/start_kenzo.command

🛑 Stop manually

~/Documents/KenzoAI/scripts/stop_kenzo.command

🔄 Restart or check status

~/Documents/KenzoAI/scripts/restart_kenzo.command
~/Documents/KenzoAI/scripts/status_kenzo.command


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

💾 Recommended .gitignore

venv/
__pycache__/
.DS_Store
logs/
pids/
.streamlit/
.env
*.local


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
- Uploaded files are stored under `~/Documents/KenzoAI/portfolio/statements/` and tracked in SQLite alongside parsed holdings. Delete a row from the UI to remove both the on-disk file and its embeddings.
- The Investment tab now uses `/portfolio/summary`, which pulls the latest parsed CSV holdings (with automatic re-parsing if needed) so the table and metrics always match your uploads.

🧪 Monitor Tab Smoke Tests

- The **Monitor** workspace now includes buttons to run the docs-upload smoke test (`tests/test_docs_upload.py`) and the end-to-end shell suite (`kenzo_e2e_test.sh`).
- Each run streams logs into the UI, timestamps the result, and lets you re-run after code changes without leaving Streamlit.

⚙️ Config Notes

- All paths (DB, chroma, statements, logos) can be overridden via `KENZO_BASE_DIR` or per-resource env vars (see `kenzo_config.py`).
- `KENZO_API_BASE_URL` / `KENZO_RAG_BASE_URL` allow pointing the UI at remote servers if you deploy the FastAPI or RAG services elsewhere.
- Chroma now uses local hash embeddings by default—no external downloads—so uploads stay fast and private.
