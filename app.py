import os
import time
import json
from typing import Optional, List, Dict, Any

import pandas as pd
import requests
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

# Optional imports (Cars agent)
try:
    from research.cars_agent import refresh_digest as cars_refresh, latest_digest as cars_latest
except Exception:
    cars_refresh = None
    cars_latest = None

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

app = FastAPI(title="KenzoAI API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatIn(BaseModel):
    prompt: str
    model: Optional[str] = DEFAULT_MODEL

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
            json={
                "model": m,
                "prompt": prompt,
                "options": {"temperature": temperature},
                "stream": False
            },
            timeout=180
        )
        if r.ok:
            data = r.json()
            return data.get("response", "").strip()
        return f"LLM error: {r.text}"
    except Exception as e:
        return f"LLM connection error: {e}"

def read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default

def write_json(path: str, obj: Any) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)

@app.get("/health")
def health():
    return {"status": "ok", "ts": time.time()}

# ---------- General chat (Home) ----------
@app.post("/chat")
def chat(in_: ChatIn):
    sys = "You are KenzoAI, a crisp, helpful personal AI."
    prompt = f"{sys}\n\nUser: {in_.prompt}\nAssistant:"
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

# ---------- Investment: upload + summary ----------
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
    return {
        "portfolio_value": round(total, 2),
        "allocations_pct": {k: round(v, 2) for k, v in alloc.to_dict().items()},
        "signals": signals
    }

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
    write_json(PORTFOLIO_CACHE, result)
    return {"ok": True, "files": saved, "positions": len(result["positions"])}

@app.get("/portfolio/summary")
def portfolio_summary():
    cached = read_json(PORTFOLIO_CACHE, None)
    if cached is None:
        return {"positions": [], "summary": _compute_summary(pd.DataFrame(columns=["symbol","quantity","value"]))}
    return cached

@app.post("/chat_invest")
def chat_invest(in_: ChatIn):
    data = read_json(PORTFOLIO_CACHE, {"positions": [], "summary": {"portfolio_value":0,"allocations_pct":{},"signals":[]}})
    context = json.dumps(data["summary"], indent=2)
    prompt = f"""You are KenzoAI's Investment Agent. Be practical, concise, and cautious (educational, not advice).
Current portfolio summary (JSON):
{context}

User question:
{in_.prompt}

Answer:"""
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

# ---------- Travel ----------
@app.get("/travel/flights")
def travel_flights(origin: str, dest: str, depart: str, return_date: Optional[str] = None, pax: int = 1):
    sample = [{
        "origin": origin.upper(),
        "dest": dest.upper(),
        "depart": depart,
        "return": return_date,
        "pax": pax,
        "option": "Sample Direct",
        "price_estimate": 499
    }]
    return {"results": sample, "note": "Sample data. Hook real API when ready."}

@app.post("/chat_travel")
def chat_travel(in_: ChatIn):
    sys = "You are KenzoAI's Travel Agent. Give crisp, actionable suggestions (routes, dates, hotels, light itinerary)."
    prompt = f"{sys}\n\nUser: {in_.prompt}\nAssistant:"
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

# ---------- LinkedIn ----------
@app.post("/linkedin/generate")
def linkedin_generate(body: LinkedinIn):
    base = f"Create a LinkedIn post for topic '{body.topic}' for audience '{body.audience}', tone '{body.tone}', length '{body.length}'."
    posts = []
    for _ in range(max(1, int(body.count))):
        p = call_llm(base + "\nWrite the post. Avoid hashtag spam; end with 1 thoughtful question.", model=body.model)
        posts.append(p)
    return {"posts": posts}

@app.post("/chat_linkedin")
def chat_linkedin(in_: ChatIn):
    sys = "You are KenzoAI's LinkedIn Coach. Write thoughtful, concise, high-signal content."
    prompt = f"{sys}\n\nUser: {in_.prompt}\nAssistant:"
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

# ---------- Cars (digest + chat) ----------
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
    sys = "You are KenzoAI's Automotive Analyst. Use today's digest context if available. Be specific."
    try:
        d = cars_latest() if cars_latest else {"overview":"","items":[]}
        overview = d.get("overview","")
    except Exception:
        overview = ""
    prompt = f"{sys}\n\nDigest overview:\n{overview}\n\nUser: {in_.prompt}\nAssistant:"
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

# ---------- Docs (RAG with embeddings) ----------
def rag_search(question: str, k: int = 5) -> str:
    try:
        r = requests.post("http://127.0.0.1:8010/rag/query", json={"question": question, "k": k}, timeout=30)
        if r.ok:
            return r.json().get("context", "")
    except Exception as e:
        print("RAG error:", e)
    return ""

@app.post("/chat_docs")
def chat_docs(in_: ChatIn):
    q = in_.prompt
    context = rag_search(q, k=5)
    prompt = (
        "You are KenzoAI Docs Agent. Answer using the provided CONTEXT. "
        "If the context is insufficient, ask for the right document or section.\n\n"
        f"CONTEXT:\n{context}\n\nQUESTION: {q}\nANSWER:"
    )
    ans = call_llm(prompt, model=in_.model)
    return {"answer": ans}

if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)