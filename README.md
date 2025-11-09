
📘 KenzoAI — Personal AI System

KenzoAI is your always-on, private AI assistant that runs locally on your Mac.
It combines RAG (Retrieval Augmented Generation), local LLM inference (Ollama / Llama3), and custom agents to assist you across personal and professional tasks — from investments to travel planning, LinkedIn posts, and more.

⸻

⚙️ Core Features

Feature	Description
🧠 Personal AI Server	Runs locally using FastAPI, Streamlit, and Ollama for chat, RAG, and embeddings.
📈 Investment Agent	Reads your portfolio CSVs (Fidelity, Schwab, etc.), tracks performance, and suggests daily rebalances.
🌍 Travel Agent	Plans trips, suggests hotels and activities, and can integrate with live APIs later.
🚗 Cars Agent	Monitors car news, upcoming models, and personalized recommendations.
💼 LinkedIn Agent	Generates professional posts from a topic prompt and posting frequency.
💬 Home Chat Interface	ChatGPT-like Streamlit UI with persistent chat memory, multi-agent support, and streaming responses.
🧩 Embeddings (Planned)	Add vector-based memory and long-term recall for contextually smarter responses.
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
