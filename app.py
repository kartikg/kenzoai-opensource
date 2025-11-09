import os, time, json, logging
from typing import Optional, List, Dict, Any

import pandas as pd
import requests
from fastapi import FastAPI, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uvicorn

from memory_store import (
    ensure_db, list_conversations, create_conversation, delete_conversation,
    get_messages, add_message, load_memory, upsert_memory_note
)
from memory_semantic import save_semantic_note, recall_semantic

# Optional cars agent
try:
    from research.cars_agent import refresh_digest as cars_refresh, latest_digest as cars_latest
except Exception:
    cars_refresh = None
    cars_latest = None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("kenzoai")

APP_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(APP_DIR, "data")
UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
LOG_DIR = os.path.join(APP_DIR, "logs")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

PORTFOLIO_CACHE = os.path.join(DATA_DIR, "portfolio_summary.json")

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
DEFAULT_MODEL = "llama3.1:8b"

ensure_db()

app = FastAPI(title="KenzoAI API", version="1.3 (stream+suggest fix)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatIn(BaseModel):
    prompt: str
    model: Optional[str] = DEFAULT_MODEL
    chat_id: Optional[int] = None

class ChatStreamIn(BaseModel):
    prompt: str
    agent: str = "Home"         # Home, Investment, Travel, Docs, LinkedIn, Cars
    model: Optional[str] = DEFAULT_MODEL
    chat_id: Optional[int] = None

class LinkedinIn(BaseModel):
    topic: str
    audience: str
    tone: str
    length: str
    count: int = 2
    model: Optional[str] = DEFAULT_MODEL

def call_llm(prompt: str, model: Optional[str] = None, temperature: float = 0.3) -> str:
    m = model or DEFAULT_MODEL
    try:
        r = requests.post(
            OLLAMA_URL,
            json={"model": m, "prompt": prompt, "options": {"temperature": temperature}, "stream": False},
            timeout=180
        )
        if r.ok:
            return r.json().get("response", "").strip()
        logger.error("LLM error: %s", r.text)
        return f"LLM error: {r.text}"
    except Exception as e:
        logger.exception("LLM connection error")
        return f"LLM connection error: {e}"

def call_llm_stream(prompt: str, model: Optional[str] = None, temperature: float = 0.3):
    m = model or DEFAULT_MODEL
    try:
        r = requests.post(
            OLLAMA_URL,
            json={"model": m, "prompt": prompt, "options": {"temperature": temperature}, "stream": True},
            timeout=None,
            stream=True
        )
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if not line:
                continue
            try:
                j = json.loads(line)
            except Exception:
                continue
            if "response" in j and j["response"]:
                yield j["response"]
            if j.get("done"):
                break
        yield ""  # sentinel
    except Exception as e:
        yield f"[stream error: {e}]"
        yield ""

def _history_to_plaintext(messages: List[Dict[str, Any]]) -> str:
    lines = []
    for m in messages[-12:]:
        role = m["role"].capitalize()
        lines.append(f"{role}: {m['content']}")
    return "\n".join(lines)

def _global_memory_block() -> str:
    m = load_memory()
    profile = m.get("profile", {})
    notes = m.get("notes", [])
    lines = ["[GLOBAL MEMORY]"]
    if profile:
        lines.append(f"Profile: {json.dumps(profile)}")
    if notes:
        latest = [n["text"] for n in notes[-5:]]
        lines.append("Recent notes: " + " | ".join(latest))
    return "\n".join(lines)

def _semantic_memory_block(user_prompt: str, agent_tag: str | None = None) -> str:
    try:
        facts = recall_semantic(user_prompt, k=5, tag=agent_tag)
    except Exception:
        facts = []
    if not facts:
        return ""
    bul = "\n".join([f"- {f}" for f in facts[:5]])
    return f"[SEMANTIC MEMORY]\n{bul}\n"

def _next_questions(agent_name: str, user_prompt: str, answer: str) -> list[str]:
    prompt = (
        f"You are KenzoAI {agent_name} Assistant. Suggest 3 short next questions the user could ask next, "
        f"based on their last prompt and your answer. Keep each under 12 words.\n\n"
        f"User prompt: {user_prompt}\n"
        f"Your answer: {answer}\n\n"
        "Next questions as a list:\n- "
    )
    s = call_llm(prompt, temperature=0.5)
    items = [ln.strip("-• ").strip() for ln in s.splitlines() if ln.strip()]
    return items[:3]

@app.get("/health")
def health():
    return {"status": "ok", "ts": time.time()}

# ---------- History & Memory ----------
@app.get("/history/conversations")
def api_list_conversations(agent: str = Query(..., description="Home, Investment, Travel, Docs, LinkedIn, Cars")):
    return list_conversations(agent)

@app.post("/history/conversations")
def api_create_conversation(agent: str = Query(...), title: Optional[str] = None):
    conv_id = create_conversation(agent, title)
    return {"id": conv_id}

@app.delete("/history/conversations/{conv_id}")
def api_delete_conversation(conv_id: int):
    delete_conversation(conv_id)
    return {"ok": True}

@app.get("/history/messages")
def api_get_messages(chat_id: int):
    return get_messages(chat_id)

@app.post("/memory/upsert")
def api_memory_upsert(text: str):
    save_semantic_note(text, tags=["Profile"])
    return upsert_memory_note(text)

@app.get("/memory")
def api_memory():
    return load_memory()

# ---------- Agent context ----------
def _agent_context(agent: str, user_prompt: str) -> Dict[str, str]:
    agent = agent.strip()
    if agent == "Investment":
        data = {"positions": [], "summary": {"portfolio_value":0,"allocations_pct":{},"signals":[]}}
        if os.path.exists(PORTFOLIO_CACHE):
            with open(PORTFOLIO_CACHE,"r") as f:
                data = json.load(f)
        return {
            "sys": "You are KenzoAI's Investment Agent. Educational, not financial advice.",
            "tag": "Investment",
            "extra": "Current portfolio summary (JSON):\n" + json.dumps(data["summary"], indent=2)
        }
    if agent == "Travel":
        return {
            "sys": "You are KenzoAI's Travel Agent. Crisp, actionable, and budget-aware.",
            "tag": "Travel",
            "extra": ""
        }
    if agent == "Docs":
        ctx = rag_search(user_prompt, k=5)
        return {
            "sys": "You are KenzoAI Docs Agent. Answer using the provided CONTEXT. If insufficient, ask for the document or section.",
            "tag": "Docs",
            "extra": f"CONTEXT:\n{ctx}\n"
        }
    if agent == "LinkedIn":
        return {
            "sys": "You are KenzoAI's LinkedIn Coach. Write concise, high-signal content.",
            "tag": "LinkedIn",
            "extra": ""
        }
    if agent == "Cars":
        try:
            d = cars_latest() if cars_latest else {"overview":"","items":[]}
            overview = d.get("overview","")
        except Exception:
            overview = ""
        return {
            "sys": "You are KenzoAI's Automotive Analyst. Use digest context if helpful, be specific.",
            "tag": "Cars",
            "extra": "Digest overview:\n" + overview
        }
    return {
        "sys": "You are KenzoAI, a crisp, helpful personal AI. Keep answers concise and practical.",
        "tag": "Home",
        "extra": ""
    }

# ---------- Unified streaming chat ----------
@app.post("/chat_stream")
def chat_stream(in_: ChatStreamIn):
    agent = in_.agent if in_.agent in ["Home","Investment","Travel","Docs","LinkedIn","Cars"] else "Home"
    cfg = _agent_context(agent, in_.prompt)

    chat_id = in_.chat_id or create_conversation(agent)
    history = get_messages(chat_id)
    add_message(chat_id, "user", in_.prompt)

    mem_block = _semantic_memory_block(in_.prompt, agent_tag=cfg["tag"])
    prompt = f"""{cfg['sys']}
{_global_memory_block()}
{mem_block}
[CHAT HISTORY]
{_history_to_plaintext(history)}
{cfg['extra']}

User: {in_.prompt}
Assistant:"""

    def token_gen():
        collected = []
        for tok in call_llm_stream(prompt, model=in_.model):
            if tok != "":
                collected.append(tok)
            yield tok
        full = "".join(collected).strip()
        try:
            add_message(chat_id, "assistant", full)
            hist2 = get_messages(chat_id)
            if len(hist2) % 8 == 0:
                convo_text = "\n".join([f"{m['role']}: {m['content']}" for m in hist2[-16:]])
                recap_prompt = (
                    "Summarize the key stable facts, decisions, preferences and unresolved todos found in this dialogue. "
                    "Write 4-6 bullet points. Keep each bullet <160 chars.\n\n"
                    f"{convo_text}\n\nBullets:"
                )
                recap = call_llm(recap_prompt)
                for line in [l.strip("-• ").strip() for l in recap.splitlines() if l.strip()]:
                    save_semantic_note(line, tags=[agent])
        except Exception:
            pass

    return StreamingResponse(token_gen(), media_type="text/plain")

# ---------- Non-stream per-agent chat (kept for fallback/UI) ----------
def _chat(agent: str, in_: ChatIn, sys: str, agent_tag: str, extra_ctx: str = ""):
    chat_id = in_.chat_id or create_conversation(agent)
    history = get_messages(chat_id)
    add_message(chat_id, "user", in_.prompt)
    mem_block = _semantic_memory_block(in_.prompt, agent_tag=agent_tag)
    prompt = f"""{sys}
{_global_memory_block()}
{mem_block}
[CHAT HISTORY]
{_history_to_plaintext(history)}
{extra_ctx}

User: {in_.prompt}
Assistant:"""
    ans = call_llm(prompt, model=in_.model)
    add_message(chat_id, "assistant", ans)
    if len(history) % 8 == 0:
        convo_text = "\n".join([f"{m['role']}: {m['content']}" for m in history[-16:]])
        recap_prompt = (
            "Summarize the key stable facts, decisions, preferences and unresolved todos found in this dialogue. "
            "Write 4-6 bullet points. Keep each bullet <160 chars.\n\n"
            f"{convo_text}\n\nBullets:"
        )
        recap = call_llm(recap_prompt)
        for line in [l.strip("-• ").strip() for l in recap.splitlines() if l.strip()]:
            save_semantic_note(line, tags=[agent])
    suggest = _next_questions(agent, in_.prompt, ans)
    return {"answer": ans, "chat_id": chat_id, "suggest": suggest}

@app.post("/chat")
def chat(in_: ChatIn):
    sys = "You are KenzoAI, a crisp, helpful personal AI. Keep answers concise and practical."
    return _chat("Home", in_, sys, "Home")

# ---------- Portfolio upload & summary ----------
def _normalize_positions(df: pd.DataFrame) -> pd.DataFrame:
    cols = {c.lower().strip(): c for c in df.columns}
    symbol = next((cols[k] for k in ["symbol","ticker","security","security symbol","product"] if k in cols), None)
    qty    = next((cols[k] for k in ["quantity","shares","qty","position quantity","position"] if k in cols), None)
    price  = next((cols[k] for k in ["price","last price","close price","market price","price per share"] if k in cols), None)
    value  = next((cols[k] for k in ["market value","value","current value","total value"] if k in cols), None)
    out = pd.DataFrame()
    if symbol: out["symbol"] = df[symbol].astype(str).str.upper()
    if qty:    out["quantity"] = pd.to_numeric(df[qty], errors="coerce").fillna(0.0)
    if price:  out["price"] = pd.to_numeric(df[price], errors="coerce").fillna(0.0)
    if value:  out["value"] = pd.to_numeric(df[value], errors="coerce").fillna(0.0)
    else:
        out["value"] = (out.get("quantity", 0) * out.get("price", 0)).fillna(0.0)
    out = out.groupby("symbol", as_index=False).agg({"quantity":"sum","value":"sum"})
    return out

def _compute_summary(positions: pd.DataFrame) -> Dict[str, Any]:
    if positions.empty:
        return {"portfolio_value": 0, "allocations_pct": {}, "signals": []}
    total = float(positions["value"].sum())
    alloc = (positions.set_index("symbol")["value"] / total * 100.0).sort_values(ascending=False)
    signals: List[str] = []
    if total > 0:
        sym, pct = alloc.index[0], alloc.iloc[0]
        if pct > 20:
            signals.append(f"Concentration alert: {sym} is {pct:.1f}% of portfolio.")
    return {"portfolio_value": round(total, 2),
            "allocations_pct": {k: round(v, 2) for k, v in alloc.to_dict().items()},
            "signals": signals}

@app.post("/upload/auto")
async def upload_auto(files: List[UploadFile] = File(...)):
    saved = []
    frames = []
    target_dir = os.path.join(UPLOAD_DIR, "positions")
    os.makedirs(target_dir, exist_ok=True)
    for f in files:
        raw = await f.read()
        path = os.path.join(target_dir, f.filename)
        with open(path, "wb") as w:
            w.write(raw)
        saved.append(path)
        try:
            df = pd.read_csv(path)
        except Exception:
            try:
                df = pd.read_excel(path)
            except Exception:
                df = pd.DataFrame()
        if not df.empty:
            norm = _normalize_positions(df)
            if not norm.empty:
                frames.append(norm)
    positions = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["symbol","quantity","value"])
    if not positions.empty:
        positions = positions.groupby("symbol", as_index=False).agg({"quantity":"sum","value":"sum"})
    summary = _compute_summary(positions)
    result = {"positions": positions.to_dict(orient="records"), "summary": summary}
    with open(PORTFOLIO_CACHE, "w") as f:
        json.dump(result, f)
    return {"ok": True, "files": saved, "positions": len(result["positions"])}

@app.get("/portfolio/summary")
def portfolio_summary():
    if not os.path.exists(PORTFOLIO_CACHE):
        return {"positions": [], "summary": _compute_summary(pd.DataFrame(columns=["symbol","quantity","value"]))}
    with open(PORTFOLIO_CACHE, "r") as f:
        return json.load(f)

# ---------- Per-agent non-stream fallbacks ----------
@app.post("/chat_invest")
def chat_invest(in_: ChatIn):
    data = {"positions": [], "summary": {"portfolio_value":0,"allocations_pct":{},"signals":[]}}
    if os.path.exists(PORTFOLIO_CACHE):
        with open(PORTFOLIO_CACHE,"r") as f:
            data = json.load(f)
    extra = "Current portfolio summary (JSON):\n" + json.dumps(data["summary"], indent=2)
    sys = "You are KenzoAI's Investment Agent. Educational, not financial advice."
    return _chat("Investment", in_, sys, "Investment", extra_ctx=extra)

@app.get("/travel/flights")
def travel_flights(origin: str, dest: str, depart: str, return_date: Optional[str] = None, pax: int = 1):
    sample = [{"origin": origin.upper(), "dest": dest.upper(), "depart": depart, "return": return_date, "pax": pax, "option": "Sample Direct", "price_estimate": 499}]
    return {"results": sample, "note": "Sample data. Hook real API when ready."}

@app.post("/chat_travel")
def chat_travel(in_: ChatIn):
    sys = "You are KenzoAI's Travel Agent. Crisp, actionable, and budget-aware."
    return _chat("Travel", in_, sys, "Travel")

@app.post("/linkedin/generate")
def linkedin_generate(body: LinkedinIn):
    base = f"Create a LinkedIn post for topic '{body.topic}' for audience '{body.audience}', tone '{body.tone}', length '{body.length}'. Avoid hashtag spam; end with one thoughtful question."
    posts = []
    for _ in range(max(1, int(body.count))):
        p = call_llm(base, model=body.model)
        posts.append(p)
    return {"posts": posts}

@app.post("/chat_linkedin")
def chat_linkedin(in_: ChatIn):
    sys = "You are KenzoAI's LinkedIn Coach. Write concise, high-signal content."
    return _chat("LinkedIn", in_, sys, "LinkedIn")

@app.post("/cars/refresh")
def cars_refresh_endpoint():
    if cars_refresh is None:
        return {"ok": False, "msg": "Cars agent not installed."}
    d = cars_refresh()
    return {"ok": True, "digest": d}

@app.get("/cars/digest")
def cars_digest_endpoint():
    if cars_latest is None:
        return {"overview":"Cars agent not installed.","items":[],"ts":0}
    return cars_latest()

@app.post("/chat_cars")
def chat_cars(in_: ChatIn):
    try:
        d = cars_latest() if cars_latest else {"overview":"","items":[]}
        overview = d.get("overview","")
    except Exception:
        overview = ""
    extra = "Digest overview:\n" + overview
    sys = "You are KenzoAI's Automotive Analyst. Use digest context if helpful, be specific."
    return _chat("Cars", in_, sys, "Cars", extra_ctx=extra)

# ---------- RAG ----------
def rag_search(question: str, k: int = 5) -> str:
    try:
        r = requests.post("http://127.0.0.1:8010/rag/query", json={"question": question, "k": k}, timeout=30)
        if r.ok:
            return r.json().get("context", "")
    except Exception as e:
        logger.warning("RAG error: %s", e)
    return ""

@app.post("/chat_docs")
def chat_docs(in_: ChatIn):
    q = in_.prompt
    context = rag_search(q, k=5)
    extra = f"CONTEXT:\n{context}\n"
    sys = "You are KenzoAI Docs Agent. Answer using the provided CONTEXT. If the context is insufficient, ask for the document or section."
    return _chat("Docs", in_, sys, "Docs", extra_ctx=extra)

# ---------- NEW: Suggestions endpoint (works with streaming) ----------
@app.get("/suggest")
def suggest(agent: str, chat_id: int, n: int = 3):
    msgs = get_messages(chat_id)
    if len(msgs) < 2:
        return {"suggest": []}
    # last two turns: assume last is assistant, previous is user
    last_assistant = next((m for m in reversed(msgs) if m["role"] == "assistant"), None)
    last_user = next((m for m in reversed(msgs) if m["role"] == "user"), None)
    if not last_assistant or not last_user:
        return {"suggest": []}
    sugs = _next_questions(agent, last_user["content"], last_assistant["content"])
    return {"suggest": sugs[:max(1, min(int(n), 5))]}

if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)