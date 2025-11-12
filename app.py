import json, time, math, requests, logging
from typing import Optional, Dict, Generator, List, Any
from fastapi import FastAPI, Query, Body, UploadFile, File, HTTPException, Depends, Header
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from kenzo_config import get_default_model, get_ollama_url, get_api_key, get_allowed_origins
from agent_router import gather_tool_traces, render_tool_block
from memory_store import (
    ensure_db, list_conversations, create_conversation, delete_conversation,
    get_messages, add_message, upsert_memory_note,
    add_memory_note, load_memory_by_agent, delete_memory_note as delete_memory_row
)
from memory_semantic import save_semantic_note, recall_semantic, delete_semantic_note
from data_refresh import (
    start_refreshers,
    get_portfolio_summary_cached,
    trigger_portfolio_refresh_now,
    get_car_digest,
    refresh_cars_now,
    get_cache_status,
)
from investment_statements import (
    save_statement,
    list_statements as list_investment_statements,
    delete_statement as delete_investment_statement,
    update_statement_account,
    list_account_types,
    account_value_totals,
)

# ---------- Boot ----------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

ensure_db()
start_refreshers()
app = FastAPI(title="KenzoAI API", version="1.5")

ALLOWED_ORIGINS = get_allowed_origins()
if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

API_KEY = get_api_key()

async def require_api_key(
    x_kenzo_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None)
):
    if not API_KEY:
        return
    token = x_kenzo_api_key
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    if token != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

@app.middleware("http")
async def log_requests(request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = (time.perf_counter() - start) * 1000
    logging.info("%s %s -> %s %.1fms", request.method, request.url.path, response.status_code, duration)
    return response

# ---------- LLM (Ollama local) ----------
OLLAMA_URL = f"{get_ollama_url().rstrip('/')}/api/generate"
DEFAULT_MODEL = get_default_model()
AGENTS = ["Home","Investment","Travel","Docs","LinkedIn","Cars"]

class ChatIn(BaseModel):
    prompt: str
    chat_id: Optional[int] = None
    agent: Optional[str] = "Home"
    model: Optional[str] = None

def approx_tokens(txt: str) -> int:
    return max(1, math.ceil(len(txt)/4)) if txt else 0

def sys_prompt(agent: str) -> str:
    table = {
        "Investment": "You are KenzoAI's Investment Agent. Be concise, risk-aware, and practical.",
        "Travel": "You are KenzoAI's Travel Agent. Plan routes, dates, hotels, and trade-offs.",
        "Docs": "You are KenzoAI's Docs RAG Agent. Treat each query independently, grounded only in the uploaded documents relevant to that question.",
        "LinkedIn": "You are a LinkedIn content coach for a TPM in AI. Practical and credible.",
        "Cars": "You are an automotive research analyst. Summarize news, specs, and buyer trade-offs.",
        "Home": "You are KenzoAI, a helpful multi-agent assistant. Keep answers crisp and actionable."
    }
    return table.get(agent, table["Home"])

def history_plain(chat_id: int) -> str:
    msgs = get_messages(chat_id, limit=20)
    return "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in msgs])

def agent_memory_block(agent: str, user_prompt: str) -> str:
    sections: List[str] = []
    agent_key = agent if agent in AGENTS else "Home"
    tag = agent_key.lower()
    semantic_hits = recall_semantic(user_prompt, k=3, tag=tag if tag != "home" else None)
    if semantic_hits:
        bullets = "\n- ".join([hit.strip()[:220] for hit in semantic_hits if hit.strip()])
        if bullets:
            sections.append(f"Semantic recalls:\n- {bullets}")
    personal_notes = load_memory_by_agent(agent_key, limit=3)
    if personal_notes:
        bullets = "\n- ".join([note["value"][:220] for note in personal_notes if note.get("value")])
        if bullets:
            sections.append(f"{agent_key} notes:\n- {bullets}")
    global_notes = load_memory_by_agent("general", limit=2)
    if global_notes:
        bullets = "\n- ".join([note["value"][:200] for note in global_notes if note.get("value")])
        if bullets:
            sections.append(f"Global notes:\n- {bullets}")
    if not sections:
        return ""
    return "[MEMORY]\n" + "\n\n".join(sections) + "\n"


def summarize_interaction(agent: str, prompt: str, answer: str) -> Optional[str]:
    prompt = (prompt or "").strip()
    answer = (answer or "").strip()
    if not prompt or not answer:
        return None
    def _trim(txt: str, limit: int) -> str:
        return txt if len(txt) <= limit else txt[:limit].rstrip() + "..."
    tasks = []
    for line in answer.splitlines():
        clean = line.strip().lstrip("-•* ").strip()
        if not clean:
            continue
        if line.strip().startswith(("-", "•", "*")):
            tasks.append(clean)
    task_text = f" | Tasks: {', '.join(tasks[:3])}" if tasks else ""
    return f"{agent} recap → User: {_trim(prompt, 160)} | Assistant: {_trim(answer, 220)}{task_text}"


def store_conversation_memory(agent: str, prompt: str, answer: str):
    summary = summarize_interaction(agent, prompt, answer)
    if not summary:
        return
    try:
        tags = [agent.lower(), "conversation"]
        semantic_id = save_semantic_note(summary, tags=tags)
        record = add_memory_note(agent, summary, semantic_id=semantic_id)
        for evicted in record.get("evicted", []):
            if evicted:
                delete_semantic_note(evicted)
    except Exception:
        pass


def call_llm_stream(prompt: str, model: Optional[str] = None) -> Generator[str, None, None]:
    """Stream tokens from Ollama with sane timeouts."""
    mdl = model or DEFAULT_MODEL
    try:
        with requests.post(
            OLLAMA_URL,
            json={"model": mdl, "prompt": prompt, "stream": True},
            stream=True,
            timeout=(10, 600)
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    chunk = obj.get("response", "")
                    if chunk:
                        yield chunk
                    if obj.get("done"):
                        break
                except:
                    pass
    except Exception as e:
        yield f"[LLM error: {e}]"

# ---------- Health ----------
@app.get("/health")
def health():
    return {"status":"ok","model":DEFAULT_MODEL,"time":int(time.time()), "caches": get_cache_status()}

# ---------- History ----------
@app.get("/history/conversations", dependencies=[Depends(require_api_key)])
def api_list_conversations(agent: str = Query(...)):
    return {"conversations": list_conversations(agent)}

@app.post("/history/conversations", dependencies=[Depends(require_api_key)])
def api_create_conversation(agent: str = Query(...), title: Optional[str] = None):
    if agent not in AGENTS: agent = "Home"
    return {"id": create_conversation(agent, title)}

@app.delete("/history/conversations/{conv_id}", dependencies=[Depends(require_api_key)])
def api_delete_conversation(conv_id: int):
    delete_conversation(conv_id)
    return {"ok": True}

@app.get("/history/messages", dependencies=[Depends(require_api_key)])
def api_get_messages(chat_id: int):
    return get_messages(chat_id)

# ---------- Memory ----------
@app.get("/memory", dependencies=[Depends(require_api_key)])
def api_memory(agent: Optional[str] = Query(default=None), limit: int = Query(default=20, ge=1, le=200)):
    return {"memory": load_memory_by_agent(agent, limit)}

@app.post("/memory/upsert", dependencies=[Depends(require_api_key)])
def api_memory_upsert(text: str = Query(...), agent: Optional[str] = Query(default=None)):
    return upsert_memory_note(text, agent)

@app.delete("/memory/{note_id}", dependencies=[Depends(require_api_key)])
def api_memory_delete(note_id: int):
    semantic_id = delete_memory_row(note_id)
    if semantic_id is None:
        raise HTTPException(status_code=404, detail="Note not found")
    if semantic_id:
        delete_semantic_note(semantic_id)
    return {"ok": True}

# ---------- Suggestions ----------
@app.get("/suggest", dependencies=[Depends(require_api_key)])
def suggest(agent: str, chat_id: int, n: int = 3):
    table = {
        "Home": ["What can you do for me?", "Summarize today’s priorities", "What should I set up next?"],
        "Investment": ["Top 3 risks today?", "How to rebalance now?", "Any earnings this week?"],
        "Travel": ["Best SFO→NYC under $300", "Wine weekend near SF", "Hotel with suite + lounge"],
        "Docs": ["Summarize the last PDF", "Key action items?", "List decisions & owners"],
        "LinkedIn": ["Draft AI-for-TPM post", "Turn this idea into a thread", "Give me 5 hooks"],
        "Cars": ["What’s new for 911?", "991.2 GTS vs Carrera S", "Best value supercars < $200k"],
    }
    return {"suggest": table.get(agent if agent in AGENTS else "Home", [])[:n]}

# ---------- Chat (non-stream + stream) ----------
@app.post("/chat", dependencies=[Depends(require_api_key)])
def chat(in_: ChatIn):
    agent = in_.agent if in_.agent in AGENTS else "Home"
    chat_id = in_.chat_id or create_conversation(agent)
    history_block = "" if agent == "Docs" else history_plain(chat_id)
    add_message(chat_id, "user", in_.prompt)
    mem_block = agent_memory_block(agent, in_.prompt)
    tool_traces = gather_tool_traces(agent, in_.prompt)
    tool_block = render_tool_block(tool_traces)
    prompt = (
        f"{sys_prompt(agent)}\n"
        f"{mem_block}"
        f"{tool_block}"
        f"[CHAT HISTORY]\n{history_block}\n"
        f"User: {in_.prompt}\nAssistant:"
    )
    chunks: List[str] = []
    for tok in call_llm_stream(prompt, model=in_.model):
        chunks.append(tok)
    answer = "".join(chunks).strip()
    tool_dicts = [t.as_dict() for t in tool_traces]
    add_message(chat_id, "assistant", answer, metadata={"tool_traces": tool_dicts, "agent": agent})
    store_conversation_memory(agent, in_.prompt, answer)
    return {"answer": answer, "chat_id": chat_id, "tool_traces": tool_dicts}

@app.post("/chat_stream", dependencies=[Depends(require_api_key)])
def chat_stream(in_: ChatIn):
    agent = in_.agent if in_.agent in AGENTS else "Home"
    chat_id = in_.chat_id or create_conversation(agent)
    history_block = "" if agent == "Docs" else history_plain(chat_id)
    add_message(chat_id, "user", in_.prompt)
    mem_block = agent_memory_block(agent, in_.prompt)
    tool_traces = gather_tool_traces(agent, in_.prompt)
    tool_block = render_tool_block(tool_traces)
    prompt = (
        f"{sys_prompt(agent)}\n"
        f"{mem_block}"
        f"{tool_block}"
        f"[CHAT HISTORY]\n{history_block}\n"
        f"User: {in_.prompt}\nAssistant:"
    )

    def gen():
        acc = []
        for tok in call_llm_stream(prompt, model=in_.model):
            acc.append(tok)
            yield tok
        try:
            answer = "".join(acc).strip()
            metadata = {"tool_traces": [t.as_dict() for t in tool_traces], "agent": agent}
            add_message(chat_id, "assistant", answer, metadata=metadata)
            store_conversation_memory(agent, in_.prompt, answer)
        except:
            pass

    return StreamingResponse(gen(), media_type="text/plain")

# ---------- Investment portfolio ----------
@app.get("/portfolio/summary", dependencies=[Depends(require_api_key)])
def portfolio_summary():
    return get_portfolio_summary_cached()

@app.get("/portfolio/alerts", dependencies=[Depends(require_api_key)])
def portfolio_alerts():
    data = get_portfolio_summary_cached()
    alerts = data.get("alerts") or {}
    return {"alerts": alerts}

@app.post("/portfolio/refresh", dependencies=[Depends(require_api_key)])
def portfolio_refresh():
    data = trigger_portfolio_refresh_now()
    return {"ok": True, "portfolio": data}
# ---------- Travel ----------
@app.get("/travel/flights", dependencies=[Depends(require_api_key)])
def travel_flights(origin: str, dest: str, depart: str, return_date: Optional[str] = None, pax: int = 1):
    return {"flights":[
        {"carrier":"UA","fare":"$298","stops":0,"depart":f"{origin} {depart} 08:10","arrive":f"{dest} 16:35"},
        {"carrier":"AS","fare":"$312","stops":1,"depart":f"{origin} {depart} 09:25","arrive":f"{dest} 18:45"},
    ]}

# ---------- Investment Statements ----------
@app.post("/investment/statements/upload", dependencies=[Depends(require_api_key)])
async def upload_statement(file: UploadFile = File(...), account_type: str = Query("Investment")):
    try:
        data = await file.read()
        record = save_statement(file.filename, data, account_type)
        trigger_portfolio_refresh_now()
        return {"ok": True, "statement": record}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/investment/statements", dependencies=[Depends(require_api_key)])
def get_statements():
    return {"statements": list_investment_statements()}


@app.get("/investment/accounts", dependencies=[Depends(require_api_key)])
def get_investment_accounts():
    return {"accounts": list_account_types()}


@app.delete("/investment/statements/{statement_id}", dependencies=[Depends(require_api_key)])
def delete_statement_api(statement_id: int):
    ok = delete_investment_statement(statement_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Statement not found")
    return {"ok": True}


@app.post("/investment/statements/{statement_id}/account", dependencies=[Depends(require_api_key)])
def update_statement_account_api(statement_id: int, account_type: str = Query(...)):
    ok = update_statement_account(statement_id, account_type)
    if not ok:
        raise HTTPException(status_code=404, detail="Statement not found")
    return {"ok": True, "account_type": account_type}

# ---------- LinkedIn (robust; accepts mixed types) ----------
@app.post("/content/generate", dependencies=[Depends(require_api_key)])
def content_generate(payload: Dict[str, Any] = Body(...)):
    template = (payload.get("template") or "LinkedIn Post").strip()
    topic    = (str(payload.get("topic") or payload.get("subject") or "")).strip() or "AI for EPMs"
    audience = (str(payload.get("audience") or "")).strip() or "TPMs and Engineering leaders"
    tone     = (str(payload.get("tone") or "practical")).strip().lower()
    length   = (str(payload.get("length") or "Medium")).strip()

    raw_count = payload.get("count", 1)
    try:
        count = int(raw_count)
    except Exception:
        count = 1
    count = max(1, min(10, count))

    templates = {
        "LinkedIn Post": [
            "Hook → insight",
            "3 bullets with learnings",
            "Metric or proof point",
            "CTA for community"
        ],
        "Weekly Recap Email": [
            "Highlights from the week",
            "Risks/blockers",
            "Next week focus",
            "Needs / asks"
        ],
        "Standup Update": [
            "Yesterday",
            "Today",
            "Risks / help needed"
        ]
    }
    structure = templates.get(template, templates["LinkedIn Post"])
    openings = {
        "practical": "Here’s what I built and learned:",
        "authoritative": "This is the approach I recommend:",
        "thoughtful": "A perspective that stood out:",
        "storytelling": "Quick story from this sprint:"
    }
    open_line = openings.get(tone, openings["practical"])

    drafts = []
    for _ in range(count):
        body = "\n".join([f"• {line}" for line in structure])
        drafts.append(
f"""{template}: {topic}

Audience: {audience}
Tone: {tone.title()} | Length: {length}

{open_line}
{body}

Close with: Next steps & invite feedback."""
        )
    return {"ok": True, "drafts": drafts}

@app.get("/cars/digest", dependencies=[Depends(require_api_key)])
def cars_digest():
    return get_car_digest()

@app.post("/cars/refresh", dependencies=[Depends(require_api_key)])
def cars_refresh():
    digest = refresh_cars_now()
    return {"ok": True, "digest": digest}

@app.get("/status/caches", dependencies=[Depends(require_api_key)])
def caches_status():
    return {"caches": get_cache_status()}
