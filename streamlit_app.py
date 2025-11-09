import os, time, math, requests, pandas as pd, streamlit as st

st.set_page_config(page_title="Kenzo AI", page_icon="🤖", layout="wide")

API_BASE = "http://127.0.0.1:8000"
RAG_BASE = "http://127.0.0.1:8010"

# -------------------- Session bootstrap --------------------
if "theme" not in st.session_state:
    st.session_state["theme"] = "dark"
if "chat_ids" not in st.session_state:
    st.session_state["chat_ids"] = {}  # agent -> chat_id
if "stream_mode_global" not in st.session_state:
    st.session_state["stream_mode_global"] = True
if "metrics" not in st.session_state:
    # per agent counters we maintain client-side (approx tokens = chars/4)
    st.session_state["metrics"] = {
        a: {"sent_tokens": 0, "recv_tokens": 0, "messages": 0}
        for a in ["Home", "Investment", "Travel", "Docs", "LinkedIn", "Cars"]
    }
if "client_logs" not in st.session_state:
    st.session_state["client_logs"] = []  # list of (ts, level, message)


def log_event(level: str, msg: str):
    st.session_state["client_logs"].append(
        (time.strftime("%H:%M:%S"), level.upper(), msg)
    )
    # keep last 200 lines
    if len(st.session_state["client_logs"]) > 200:
        st.session_state["client_logs"] = st.session_state["client_logs"][-200:]


def approx_tokens_from_text(txt: str) -> int:
    if not txt:
        return 0
    # very rough heuristic; good enough for eyeballing
    return max(1, math.ceil(len(txt) / 4))


# -------------------- Theming --------------------
def apply_theme_css(theme: str):
    if theme == "light":
        bg, text = "#FFFFFF", "#101114"
        card, card2 = "#F7F8FA", "#ECEFF4"
        divider = "rgba(0,0,0,0.08)"
        accent = "#0A84FF"
        bubble_me, bubble_ai = "#E9F2FF", "#F2F3F5"
        shadow = "0 8px 28px rgba(0,0,0,0.06)"
    else:
        bg, text = "#0D1117", "#F5F7FA"
        card, card2 = "#111827", "#1B2332"
        divider = "rgba(255,255,255,0.08)"
        accent = "#0A84FF"
        bubble_me, bubble_ai = "#0C2C4C", "#121826"
        shadow = "0 12px 36px rgba(0,0,0,0.35)"
    st.markdown(f"""
    <style>
    html, body, .stApp {{ background:{bg}; color:{text}; }}
    .kenzo-shell {{ max-width:1100px; margin:0 auto; padding: 8px 8px 28px; }}
    .kenzo-card {{ background:{card}; border:1px solid {divider}; border-radius:18px; padding:16px 18px; margin:10px 0 18px; box-shadow:{shadow}; }}
    .kenzo-subcard {{ background:{card2}; border:1px solid {divider}; border-radius:14px; padding:12px 14px; }}
    .kenzo-title {{ font-weight:700; font-size:1.15rem; margin-bottom:6px; }}
    .chat-bubble {{ border-radius:16px; padding:10px 12px; margin:8px 0; line-height:1.45; }}
    .chat-user {{ background:{bubble_me}; }}
    .chat-ai {{ background:{bubble_ai}; }}
    .kenzo-pill {{ background:{card2}; border:1px solid {divider}; padding:6px 10px; border-radius:999px; display:inline-block; margin-right:6px; font-size:0.9rem; }}
    .divider {{ height:1px; background:{divider}; margin: 8px 0 2px; }}
    .metric-card {{ background:{card2}; border:1px solid {divider}; border-radius:14px; padding:12px; }}
    .tiny {{ opacity:0.7; font-size:0.85rem; }}
    </style>
    """, unsafe_allow_html=True)

apply_theme_css(st.session_state["theme"])

# -------------------- Branding --------------------
LOGO_DIR = os.path.join(os.path.expanduser("~"), "Documents", "KenzoAI", "logo")
LIGHT_LOGO = os.path.join(LOGO_DIR, "lightlogo.png")
DARK_LOGO  = os.path.join(LOGO_DIR, "darklogo.png")

def show_logo(width_px=120):
    logo = DARK_LOGO if st.session_state["theme"] == "dark" else LIGHT_LOGO
    if os.path.exists(logo):
        st.image(logo, width=width_px)

# -------------------- Sidebar --------------------
with st.sidebar:
    show_logo(120)
    st.markdown("### KenzoAI")
    st.caption("Your personal multi-agent copilot")

    theme_sel = st.radio("Appearance", ["Dark","Light"],
                         index=(0 if st.session_state["theme"]=="dark" else 1),
                         horizontal=True)
    if theme_sel.lower() != st.session_state["theme"]:
        st.session_state["theme"] = theme_sel.lower()
        st.rerun()

    stream_mode = st.toggle("Stream responses", value=st.session_state["stream_mode_global"],
                            help="Show live typing like ChatGPT")
    st.session_state["stream_mode_global"] = stream_mode

    st.markdown("---")
    menu = st.radio("Workspace",
                    ["Home", "Investment", "Travel", "Docs", "LinkedIn", "Cars", "Monitor"],
                    index=0)

    if st.button("➕ New chat"):
        try:
            r = requests.post(f"{API_BASE}/history/conversations", params={"agent": menu}, timeout=10)
            if r.ok:
                st.session_state["chat_ids"][menu] = r.json().get("id")
                st.success("New chat started.")
                log_event("info", f"New chat created for {menu}")
            else:
                st.error(r.text)
                log_event("error", f"Create chat failed: {r.text}")
        except Exception as e:
            st.error(e)
            log_event("error", f"Create chat exception: {e}")
        st.rerun()

# -------------------- API helpers --------------------
def ensure_chat_id(agent: str) -> int | None:
    cid = st.session_state["chat_ids"].get(agent)
    if cid is not None:
        return cid
    try:
        r = requests.post(f"{API_BASE}/history/conversations", params={"agent": agent}, timeout=10)
        if r.ok:
            cid = r.json().get("id")
            st.session_state["chat_ids"][agent] = cid
            log_event("info", f"ensure_chat_id created {agent} -> {cid}")
            return cid
        log_event("error", f"ensure_chat_id failed: {r.text}")
    except Exception as e:
        log_event("error", f"ensure_chat_id exception: {e}")
    return None

def load_messages(chat_id: int):
    try:
        r = requests.get(f"{API_BASE}/history/messages", params={"chat_id": chat_id}, timeout=10)
        return r.json() if r.ok else []
    except Exception as e:
        log_event("error", f"load_messages: {e}")
        return []

def fetch_suggest(agent: str, chat_id: int):
    try:
        r = requests.get(f"{API_BASE}/suggest", params={"agent": agent, "chat_id": chat_id, "n": 3}, timeout=20)
        return r.json().get("suggest", []) if r.ok else []
    except Exception as e:
        log_event("error", f"suggest: {e}")
        return []

# -------------------- Streaming sender (for typed + suggestions) --------------------
def send_prompt_stream(agent: str, chat_id: int, prompt: str):
    """Stream a response immediately (used by suggestion buttons and manual input)."""
    # Update metrics: sent
    sent = approx_tokens_from_text(prompt)
    st.session_state["metrics"][agent]["sent_tokens"] += sent
    st.session_state["metrics"][agent]["messages"] += 1
    log_event("info", f"send_prompt_stream [{agent}] chat_id={chat_id} sent≈{sent}t")

    with st.chat_message("assistant", avatar="🤖"):
        ph = st.empty()
        acc_text = []
        recv_chars = 0
        try:
            r = requests.post(
                f"{API_BASE}/chat_stream",
                json={"prompt": prompt, "chat_id": chat_id, "agent": agent},
                stream=True,
                timeout=None
            )
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if line is None:
                    continue
                acc_text.append(line)
                recv_chars += len(line)
                ph.markdown(f"<div class='chat-bubble chat-ai'>{''.join(acc_text)}</div>",
                            unsafe_allow_html=True)
        except Exception as e:
            st.error(str(e))
            log_event("error", f"stream error: {e}")

    # Update metrics: received
    recv_tokens = approx_tokens_from_text("".join(acc_text))
    st.session_state["metrics"][agent]["recv_tokens"] += recv_tokens
    log_event("info", f"recv finished [{agent}] recv≈{recv_tokens}t")

    # refresh so persisted answer appears above in history
    st.rerun()

# -------------------- Main chat section --------------------
def chat_section(agent: str, header: str, placeholder: str):
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown(f"<div class='kenzo-title'>{header}</div>", unsafe_allow_html=True)

    chat_id = ensure_chat_id(agent)
    if chat_id is None:
        st.error("Could not start chat. Check API /health.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    msgs = load_messages(chat_id)
    for m in msgs:
        role = m["role"]
        css = "chat-ai" if role == "assistant" else "chat-user"
        with st.chat_message(role, avatar=("🤖" if role=="assistant" else "🧑")):
            st.markdown(f"<div class='chat-bubble {css}'>{m['content']}</div>", unsafe_allow_html=True)

    # Suggestions → send immediately (no queue)
    suggests = fetch_suggest(agent, chat_id)
    if suggests:
        st.markdown("<div class='divider'></div>", unsafe_allow_html=True)
        cols = st.columns(len(suggests))
        for i, q in enumerate(suggests):
            key = f"sug_{agent}_{chat_id}_{i}_{abs(hash(q))%100000}"
            if cols[i].button(f"➡️ {q}", key=key):
                send_prompt_stream(agent, chat_id, q)

    # Chat input
    prompt = st.chat_input(placeholder)
    if prompt:
        if st.session_state.get("stream_mode_global", True):
            send_prompt_stream(agent, chat_id, prompt)
        else:
            # Non-stream fallback to classic routes
            try:
                endpoint = {
                    "Home": "chat", "Investment": "chat_invest", "Travel": "chat_travel",
                    "Docs": "chat_docs", "LinkedIn": "chat_linkedin", "Cars": "chat_cars",
                }.get(agent, "chat")
                r = requests.post(f"{API_BASE}/{endpoint}",
                                  json={"prompt": prompt, "chat_id": chat_id},
                                  timeout=240)
                data = r.json() if r.ok else {"answer": f"Error: {r.text}"}
                ans = data.get("answer","")
                if ans:
                    with st.chat_message("assistant", avatar="🤖"):
                        st.markdown(f"<div class='chat-bubble chat-ai'>{ans}</div>",
                                    unsafe_allow_html=True)
                # metrics
                st.session_state["metrics"][agent]["sent_tokens"] += approx_tokens_from_text(prompt)
                st.session_state["metrics"][agent]["recv_tokens"] += approx_tokens_from_text(ans)
                st.session_state["metrics"][agent]["messages"] += 1
            except Exception as e:
                st.error(e)
                log_event("error", f"non-stream error: {e}")

    st.markdown('</div>', unsafe_allow_html=True)

# -------------------- Shell --------------------
st.markdown('<div class="kenzo-shell">', unsafe_allow_html=True)

# Home
if menu == "Home":
    chat_section("Home", "KenzoAI – Unified Chat", "Ask anything…")

# Investment dashboard + chat
elif menu == "Investment":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Portfolio Dashboard</div>", unsafe_allow_html=True)
    try:
        resp = requests.get(f"{API_BASE}/portfolio/summary", timeout=10)
        data = resp.json() if resp.ok else {"positions": [], "summary": {"portfolio_value":0, "allocations_pct":{}, "signals":[]}}
        summary = data.get("summary", {})
        cols = st.columns(3)
        cols[0].metric("Portfolio Value", f"${summary.get('portfolio_value',0):,}")
        cols[1].metric("Assets", f"{len(summary.get('allocations_pct',{}))}")
        cols[2].metric("Signals", f"{len(summary.get('signals',[]))}")
        if data.get("positions"):
            df = pd.DataFrame(data["positions"])
            st.dataframe(df, use_container_width=True)
        else:
            st.info("Upload positions in Settings → then refresh.")
    except Exception as e:
        st.info("Upload positions in Settings → then refresh.")
        log_event("warn", f"portfolio summary: {e}")
    st.markdown('</div>', unsafe_allow_html=True)

    chat_section("Investment", "Investment Agent", "Ask about allocations, risks, or rebalancing…")

# Travel tools + chat
elif menu == "Travel":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Travel Tools</div>", unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    origin = c1.text_input("Origin","SFO")
    dest   = c2.text_input("Destination","JFK")
    depart = c3.text_input("Depart YYYY-MM-DD","")
    ret    = c4.text_input("Return YYYY-MM-DD (optional)","")
    pax    = st.number_input("Passengers",1,10,1,1)
    if st.button("Search Flights"):
        r = requests.get(f"{API_BASE}/travel/flights",
                         params={"origin":origin,"dest":dest,"depart":depart,"return_date":ret or None,"pax":pax})
        st.json(r.json() if r.ok else {"error": r.text})
    st.markdown('</div>', unsafe_allow_html=True)

    chat_section("Travel", "Travel Agent", "Routes, dates, hotels, itineraries…")

# Docs RAG + chat
elif menu == "Docs":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Your Documents</div>", unsafe_allow_html=True)
    left, right = st.columns([1,1])
    with left:
        pdfs = st.file_uploader("Upload PDFs", type=["pdf"], accept_multiple_files=True)
        if st.button("Upload to RAG", disabled=not pdfs):
            for f in pdfs:
                try:
                    r = requests.post(f"{RAG_BASE}/rag/upload",
                                      files={"file": (f.name, f.getvalue(), "application/pdf")},
                                      timeout=120)
                    if r.ok: st.success(f"Uploaded: {f.name}")
                    else:    st.error(f"Failed {f.name}: {r.text}")
                except Exception as e:
                    st.error(f"{f.name} → {e}")
                    log_event("error", f"RAG upload: {e}")
    with right:
        st.markdown("<div class='kenzo-subcard'>Once uploaded, chat below — answers are grounded by your embeddings.</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    chat_section("Docs", "Docs RAG Agent", "Ask about your uploaded PDFs…")

# LinkedIn generator + chat
elif menu == "LinkedIn":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>LinkedIn Drafts</div>", unsafe_allow_html=True)
    topic    = st.text_input("Topic","AI for EPMs")
    audience = st.text_input("Audience","TPMs in AI orgs")
    tone     = st.selectbox("Tone",["authoritative","practical","thoughtful","storytelling"],0)
    length   = st.selectbox("Length",["Short","Medium","Long"],1)
    count    = st.number_input("Posts to generate this cycle",1,10,2,1)
    if st.button("Generate Posts"):
        try:
            r = requests.post(f"{API_BASE}/linkedin/generate",
                              json={"topic":topic,"audience":audience,"tone":tone,"length":length,"count":int(count)},
                              timeout=240)
            st.session_state["li_posts"] = r.json().get("posts",[]) if r.ok else []
        except Exception as e:
            st.error(e)
            log_event("error", f"LinkedIn generate: {e}")
    for i, p in enumerate(st.session_state.get("li_posts",[]), 1):
        st.subheader(f"Draft {i}")
        st.text_area(f"Post {i}", value=p, height=220, key=f"li_post_{i}")
    st.markdown('</div>', unsafe_allow_html=True)

    chat_section("LinkedIn", "LinkedIn Coach", "Hooks, outlines, edits…")

# Cars digest + chat
elif menu == "Cars":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Car Research Digest</div>", unsafe_allow_html=True)
    def _latest():
        try:
            r = requests.get(f"{API_BASE}/cars/digest", timeout=10)
            return r.json() if r.ok else {"overview":"", "items":[], "ts":0}
        except Exception as e:
            log_event("error", f"cars digest: {e}")
            return {"overview":"", "items":[], "ts":0}
    digest = _latest()
    ts = int(digest.get("ts") or 0)
    if ts:
        st.caption(f"Last updated: {time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}")
    c1,c2 = st.columns(2)
    with c1:
        if st.button("Refresh Digest Now"):
            r = requests.post(f"{API_BASE}/cars/refresh", timeout=180)
            if r.ok:
                st.success("Digest refreshed.")
                digest = _latest()
            else:
                st.error(r.text)
                log_event("error", f"cars refresh: {r.text}")
    with c2:
        if st.button("Load Latest Digest"):
            digest = _latest()
    st.subheader("Overview"); st.write(digest.get("overview","No overview."))
    st.subheader("Articles")
    for it in digest.get("items", []):
        st.markdown(f"**{it.get('title','')}**")
        st.write((it.get("bullets","") or "")[:700])
        if it.get("link"): st.write(it["link"])
        st.markdown("---")
    st.markdown('</div>', unsafe_allow_html=True)

    chat_section("Cars", "Cars Agent", "New models, reviews, specs…")

# Monitor page (health, token counters, logs)
elif menu == "Monitor":
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Health & Status</div>", unsafe_allow_html=True)
    c1,c2,c3 = st.columns(3)
    with c1:
        try:
            r = requests.get(f"{API_BASE}/health", timeout=5)
            st.metric("Core API (/health)", "OK" if r.ok else "DOWN")
        except Exception:
            st.metric("Core API (/health)", "DOWN")
    with c2:
        try:
            r = requests.get(f"{RAG_BASE}/rag/health", timeout=5)
            st.metric("RAG (/rag/health)", "OK" if r.ok else "DOWN")
        except Exception:
            st.metric("RAG (/rag/health)", "DOWN")
    with c3:
        try:
            tags = requests.get("http://127.0.0.1:11434/api/tags", timeout=5)
            ok = tags.ok and bool(tags.json().get("models", []))
            st.metric("Ollama models", "OK" if ok else "None")
        except Exception:
            st.metric("Ollama models", "Unknown")

    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Token & Message Counters (approx)</div>", unsafe_allow_html=True)
    m = st.session_state["metrics"]
    cols = st.columns(3)
    with cols[0]:
        st.subheader("Sent tokens")
        for a in m:
            st.write(f"**{a}**: {m[a]['sent_tokens']:,}")
    with cols[1]:
        st.subheader("Recv tokens")
        for a in m:
            st.write(f"**{a}**: {m[a]['recv_tokens']:,}")
    with cols[2]:
        st.subheader("Messages")
        for a in m:
            st.write(f"**{a}**: {m[a]['messages']:,}")
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Client Logs</div>", unsafe_allow_html=True)
    if st.button("Clear Logs"):
        st.session_state["client_logs"] = []
    logs = st.session_state["client_logs"][-120:]
    for ts, level, msg in logs:
        st.markdown(f"<span class='tiny'>[{ts}]</span> **{level}** — {msg}", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)