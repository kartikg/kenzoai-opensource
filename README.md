# 🧠 KenzoAI  
Your personal AI server that runs locally on your Mac.  

KenzoAI combines multiple smart agents — **Investment**, **Travel**, **Docs (RAG)**, **LinkedIn**, and **Cars** — into a unified Streamlit interface with local privacy and control.

---

## 🚀 Features
- 💼 **Investment Agent** — Analyze Fidelity/Schwab exports and give portfolio insights  
- ✈️ **Travel Agent** — Suggest routes, hotels, and itineraries  
- 🧾 **Docs RAG Agent** — Upload and query PDFs with local embeddings  
- 🧠 **LinkedIn Agent** — Auto-generate polished LinkedIn posts  
- 🚗 **Cars Agent** — Fetch and summarize latest automotive news  
- 🖥️ **Apple-style Streamlit UI** — Light/dark themes and all agents in one place  

---

## 🧩 Tech Stack
- **Python 3.11**
- **FastAPI** for API endpoints  
- **Streamlit** for the UI  
- **Ollama + LLaMA 3.1 (8B)** for LLM responses  
- **ChromaDB** for embeddings and RAG  

---

## ⚙️ Setup
```bash
cd ~/Documents/KenzoAI
chmod +x run_kenzo.command stop_kenzo.command
./run_kenzo.command
open http://localhost:8501
