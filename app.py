import json, time, math, requests
from typing import Optional, Dict, Generator, List, Any
from fastapi import FastAPI, Query, Body, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from kenzo_config import get_default_model, get_ollama_url
from memory_store import (
    ensure_db, list_conversations, create_conversation, delete_conversation,
    get_messages, add_message, load_memory, upsert_memory_note
)
from investment_statements import (
    save_statement,
    list_statements as list_investment_statements,
    delete_statement as delete_investment_statement,
    update_statement_account,
    investment_context,
    portfolio_snapshot,
    list_account_types,
    account_value_totals,
)

# ---------- Boot ----------
ensure_db()
app = FastAPI(title="KenzoAI API", version="1.4")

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
        "Docs": "You are KenzoAI's Docs RAG Agent. Answer grounded by uploaded docs; ask clarifiers.",
        "LinkedIn": "You are a LinkedIn content coach for a TPM in AI. Practical and credible.",
        "Cars": "You are an automotive research analyst. Summarize news, specs, and buyer trade-offs.",
        "Home": "You are KenzoAI, a helpful multi-agent assistant. Keep answers crisp and actionable."
    }
    return table.get(agent, table["Home"])

def history_plain(chat_id: int) -> str:
    msgs = get_messages(chat_id, limit=20)
    return "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in msgs])

def global_memory() -> str:
    notes = load_memory(limit=10)
    if not notes: return ""
    last = [n["value"] for n in notes]
    return "Global memory notes:\n- " + "\n- ".join(last)


def statement_block(agent: str, user_prompt: str) -> str:
    if agent != "Investment":
        return ""
    ctx = investment_context(user_prompt, k=4)
    if not ctx:
        return ""
    return f"[STATEMENT CONTEXT]\n{ctx}\n"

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
    return {"status":"ok","model":DEFAULT_MODEL,"time":int(time.time())}

# ---------- History ----------
@app.get("/history/conversations")
def api_list_conversations(agent: str = Query(...)):
    return {"conversations": list_conversations(agent)}

@app.post("/history/conversations")
def api_create_conversation(agent: str = Query(...), title: Optional[str] = None):
    if agent not in AGENTS: agent = "Home"
    return {"id": create_conversation(agent, title)}

@app.delete("/history/conversations/{conv_id}")
def api_delete_conversation(conv_id: int):
    delete_conversation(conv_id)
    return {"ok": True}

@app.get("/history/messages")
def api_get_messages(chat_id: int):
    return get_messages(chat_id)

# ---------- Memory ----------
@app.get("/memory")
def api_memory():
    return {"memory": load_memory()}

@app.post("/memory/upsert")
def api_memory_upsert(text: str = Query(...)):
    return upsert_memory_note(text)

# ---------- Suggestions ----------
@app.get("/suggest")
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
@app.post("/chat")
def chat(in_: ChatIn):
    agent = in_.agent if in_.agent in AGENTS else "Home"
    chat_id = in_.chat_id or create_conversation(agent)
    add_message(chat_id, "user", in_.prompt)
    mem = global_memory()
    mem_block = f"{mem}\n" if mem else ""
    stmt_block = statement_block(agent, in_.prompt)
    prompt = (
        f"{sys_prompt(agent)}\n"
        f"{mem_block}"
        f"{stmt_block}"
        f"[CHAT HISTORY]\n{history_plain(chat_id)}\n"
        f"User: {in_.prompt}\nAssistant:"
    )
    chunks: List[str] = []
    for tok in call_llm_stream(prompt, model=in_.model):
        chunks.append(tok)
    answer = "".join(chunks).strip()
    add_message(chat_id, "assistant", answer)
    return {"answer": answer, "chat_id": chat_id}

@app.post("/chat_stream")
def chat_stream(in_: ChatIn):
    agent = in_.agent if in_.agent in AGENTS else "Home"
    chat_id = in_.chat_id or create_conversation(agent)
    add_message(chat_id, "user", in_.prompt)
    mem = global_memory()
    mem_block = f"{mem}\n" if mem else ""
    stmt_block = statement_block(agent, in_.prompt)
    prompt = (
        f"{sys_prompt(agent)}\n"
        f"{mem_block}"
        f"{stmt_block}"
        f"[CHAT HISTORY]\n{history_plain(chat_id)}\n"
        f"User: {in_.prompt}\nAssistant:"
    )

    def gen():
        acc = []
        for tok in call_llm_stream(prompt, model=in_.model):
            acc.append(tok)
            yield tok
        try:
            add_message(chat_id, "assistant", "".join(acc).strip())
        except:
            pass

    return StreamingResponse(gen(), media_type="text/plain")

# ---------- Investment portfolio ----------
@app.get("/portfolio/summary")
def portfolio_summary():
    accounts_payload: Dict[str, Dict[str, Any]] = {}
    for acct in list_account_types():
        snap = portfolio_snapshot(acct)
        if not snap:
            continue
        positions = [
            {
                "symbol": p["symbol"],
                "quantity": p.get("quantity"),
                "avg_cost": p.get("avg_cost"),
                "market_value": p.get("market_value"),
                "currency": p.get("currency", "USD"),
                "cost_basis": p.get("cost_basis"),
                "unrealized_gain": p.get("unrealized_gain"),
                "unrealized_gain_pct": p.get("unrealized_gain_pct"),
                "last_price": p.get("last_price"),
            }
            for p in snap["positions"]
        ]
        accounts_payload[acct] = {"summary": snap["summary"], "positions": positions}
    overall = _aggregate_overall(accounts_payload)
    if not accounts_payload:
        return {"overall": overall, "accounts": {}}
    return {"overall": overall, "accounts": accounts_payload}


def _aggregate_overall(accounts_payload: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    if not accounts_payload:
        return {"portfolio_value": 0, "cost_basis": 0, "unrealized_gain": 0, "unrealized_gain_pct": None, "holdings": 0}
    total_value = 0.0
    total_cost = 0.0
    holdings = 0
    for payload in accounts_payload.values():
        summary = payload.get("summary", {})
        total_value += summary.get("portfolio_value") or 0
        total_cost += summary.get("cost_basis") or 0
        holdings += summary.get("holdings") or 0
    gain = total_value - total_cost
    gain_pct = (gain / total_cost * 100) if total_cost else None
    return {
        "portfolio_value": round(total_value, 2),
        "cost_basis": round(total_cost, 2),
        "unrealized_gain": round(gain, 2),
        "unrealized_gain_pct": round(gain_pct, 2) if gain_pct is not None else None,
        "holdings": holdings,
    }

# ---------- Travel ----------
@app.get("/travel/flights")
def travel_flights(origin: str, dest: str, depart: str, return_date: Optional[str] = None, pax: int = 1):
    return {"flights":[
        {"carrier":"UA","fare":"$298","stops":0,"depart":f"{origin} {depart} 08:10","arrive":f"{dest} 16:35"},
        {"carrier":"AS","fare":"$312","stops":1,"depart":f"{origin} {depart} 09:25","arrive":f"{dest} 18:45"},
    ]}

# ---------- Investment Statements ----------
@app.post("/investment/statements/upload")
async def upload_statement(file: UploadFile = File(...), account_type: str = Query("Investment")):
    try:
        data = await file.read()
        record = save_statement(file.filename, data, account_type)
        return {"ok": True, "statement": record}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/investment/statements")
def get_statements():
    return {"statements": list_investment_statements()}


@app.get("/investment/accounts")
def get_investment_accounts():
    return {"accounts": list_account_types()}


@app.delete("/investment/statements/{statement_id}")
def delete_statement_api(statement_id: int):
    ok = delete_investment_statement(statement_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Statement not found")
    return {"ok": True}


@app.post("/investment/statements/{statement_id}/account")
def update_statement_account_api(statement_id: int, account_type: str = Query(...)):
    ok = update_statement_account(statement_id, account_type)
    if not ok:
        raise HTTPException(status_code=404, detail="Statement not found")
    return {"ok": True, "account_type": account_type}

# ---------- LinkedIn (robust; accepts mixed types) ----------
@app.post("/linkedin/generate")
def linkedin_generate(payload: Dict[str, Any] = Body(...)):
    topic    = (str(payload.get("topic") or "")).strip() or "AI for EPMs"
    audience = (str(payload.get("audience") or "")).strip() or "TPMs and Engineering leaders"
    tone     = (str(payload.get("tone") or "practical")).strip().lower()
    length   = (str(payload.get("length") or "Medium")).strip()

    raw_count = payload.get("count", 2)
    try:
        count = int(raw_count)
    except Exception:
        count = 2
    count = max(1, min(10, count))

    openings = {
        "practical": "Here’s a playbook I use in the real world:",
        "authoritative": "This is the approach that consistently works:",
        "thoughtful": "A perspective that has helped my teams:",
        "storytelling": "Quick story from last quarter:"
    }
    open_line = openings.get(tone, openings["practical"])

    posts = []
    for _ in range(count):
        posts.append(
f"""{topic} — for {audience}

{open_line}
• Problem → Context → Outcome
• 3 tactics that scale beyond a single team
• One metric to show impact
• A trap to avoid

CTA: What’s your experience?

#AI #TPM #ProgramManagement #KenzoAI"""
        )
    return {"ok": True, "posts": posts}

# ---------- Cars digest (simple cache) ----------
_CARS_DIGEST = {"overview":"", "items":[], "ts":0}

@app.get("/cars/digest")
def cars_digest():
    return _CARS_DIGEST

@app.post("/cars/refresh")
def cars_refresh():
    global _CARS_DIGEST
    _CARS_DIGEST = {
        "overview": "This week: Porsche 911 rumors, EU EV incentives, used supercar price trends.",
        "items": [
            {"title":"991.2 GTS buyers guide","bullets":"Pros, cons, pricing snapshot","link":"https://example.com/gts-guide"},
            {"title":"Huracán STO review","bullets":"Track focus vs street comfort","link":"https://example.com/sto"}
        ],
        "ts": int(time.time())
    }
    return {"ok": True}
