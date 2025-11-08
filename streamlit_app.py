import os, time, requests, pandas as pd
import streamlit as st

# ----------------------------------------------------
# App config
# ----------------------------------------------------
st.set_page_config(page_title="Kenzo AI", page_icon="🤖", layout="wide")
API_BASE = "http://127.0.0.1:8000"
RAG_BASE = "http://127.0.0.1:8010"

# Session state
if "theme" not in st.session_state:
    st.session_state["theme"] = "dark"

# ----------------------------------------------------
# Theme + CSS (Apple-like)
# ----------------------------------------------------
def apply_theme_css(theme: str):
    if theme == "light":
        bg, text = "#FFFFFF", "#101114"
        card, card2 = "#F7F8FA", "#ECEFF4"
        divider = "rgba(0,0,0,0.08)"
        accent = "#0A84FF"
        bubble_me, bubble_ai = "#E9F2FF", "#F2F3F5"
        shadow = "0 10px 30px rgba(0,0,0,0.08)"
    else:
        bg, text = "#0D1117", "#F5F7FA"
        card, card2 = "#111827", "#1B2332"
        divider = "rgba(255,255,255,0.08)"
        accent = "#0A84FF"
        bubble_me, bubble_ai = "#0C2C4C", "#121826"
        shadow = "0 10px 30px rgba(0,0,0,0.35)"

    st.markdown(
        f"""
        <style>
        html, body, .stApp {{
          background: {bg} !important;
          color: {text} !important;
          font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", Inter, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
        }}
        .kenzo-shell {{ max-width: 1180px; margin: 0 auto; padding: 8px 8px 24px 8px; }}
        .kenzo-card {{
          background: {card};
          border: 1px solid {divider};
          border-radius: 18px;
          padding: 16px 18px; margin: 10px 0 18px 0; box-shadow: {shadow};
        }}
        .kenzo-subcard {{
          background: {card2}; border: 1px solid {divider};
          border-radius: 14px; padding: 12px 14px;
        }}
        .kenzo-title {{ font-weight: 700; font-size: 1.4rem; letter-spacing: -0.01em; margin: 0 0 8px 0; }}
        .kenzo-caption {{ opacity: 0.78; font-size: 0.95rem; }}
        .kenzo-divider {{ height:1px; background:{divider}; margin: 10px 0; }}
        .kenzo-logo-wrap {{ display:flex; align-items:center; justify-content:center; padding: 4px 0 14px 0; }}

        .stButton>button {{
          background: {card2}; color: {text};
          border: 1px solid {divider}; border-radius: 12px; padding: 8px 14px;
        }}
        .stTextInput>div>div>input, .stTextArea textarea, .stSelectbox>div>div>div {{
          background: {card2} !important; color: {text} !important;
          border-radius: 12px !important; border: 1px solid {divider} !important;
        }}
        .stFileUploader>div {{ background: transparent !important; }}

        .chat-bubble {{ border-radius: 16px; padding: 10px 12px; margin: 8px 0; line-height: 1.45; }}
        .chat-user {{ background: {bubble_me}; }}
        .chat-ai   {{ background: {bubble_ai}; }}

        a, a:visited {{ color: {accent}; text-decoration: none; }}

        /* sidebar tidy */
        section[data-testid="stSidebar"] > div:first-child {{ padding-top: 10px; }}
        .side-card {{
          background: {card}; border: 1px solid {divider};
          border-radius: 16px; padding: 12px; box-shadow: {shadow};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

apply_theme_css(st.session_state["theme"])

# ----------------------------------------------------
# Logo handling
# ----------------------------------------------------
LOGO_DIR = os.path.join(os.path.expanduser("~"), "Documents", "KenzoAI", "logo")
LIGHT_LOGO = os.path.join(LOGO_DIR, "lightlogo.png")
DARK_LOGO  = os.path.join(LOGO_DIR, "darklogo.png")

def show_logo(center=True, width_px=140):
    logo = DARK_LOGO if st.session_state["theme"] == "dark" else LIGHT_LOGO
    if os.path.exists(logo):
        align = "center" if center else "left"
        st.markdown(f'<div class="kenzo-logo-wrap" style="text-align:{align}">', unsafe_allow_html=True)
        st.image(logo, width=width_px)
        st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------------------------------
# Sidebar (appearance + nav)
# ----------------------------------------------------
with st.sidebar:
    show_logo(center=True, width_px=120)
    theme_choice = st.radio("Appearance", ["Dark", "Light"], index=(0 if st.session_state["theme"]=="dark" else 1), horizontal=True)
    new_theme = "dark" if theme_choice == "Dark" else "light"
    if new_theme != st.session_state["theme"]:
        st.session_state["theme"] = new_theme
        st.rerun()

    st.markdown('<div class="kenzo-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="side-card">', unsafe_allow_html=True)
    menu = st.radio("Navigation", ["Home", "Investment", "Travel", "Docs", "LinkedIn", "Cars", "Settings"], index=0)
    st.markdown('</div>', unsafe_allow_html=True)

# ----------------------------------------------------
# Reusable chat
# ----------------------------------------------------
def chat_ui(state_key: str, endpoint: str, header: str = None, preface: str = None, placeholder: str = "Ask Kenzo AI…"):
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    if header:
        st.markdown(f"<div class='kenzo-title'>{header}</div>", unsafe_allow_html=True)
    if preface:
        st.markdown(f"<div class='kenzo-caption'>{preface}</div>", unsafe_allow_html=True)

    if state_key not in st.session_state:
        st.session_state[state_key] = []

    for m in st.session_state[state_key]:
        role = m["role"]
        css_class = "chat-ai" if role == "assistant" else "chat-user"
        with st.chat_message(role, avatar=("🤖" if role=="assistant" else "🧑")):
            st.markdown(f"<div class='chat-bubble {css_class}'>{m['content']}</div>", unsafe_allow_html=True)

    prompt = st.chat_input(placeholder)
    if prompt:
        st.session_state[state_key].append({"role":"user","content":prompt})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(f"<div class='chat-bubble chat-user'>{prompt}</div>", unsafe_allow_html=True)
        try:
            r = requests.post(f"{API_BASE}/{endpoint}", json={"prompt": prompt}, timeout=180)
            ans = r.json().get("answer","") if r.ok else f"Error: {r.text}"
        except Exception as e:
            ans = f"Error: {e}"
        st.session_state[state_key].append({"role":"assistant","content":ans})
        with st.chat_message("assistant", avatar="🤖"):
            st.markdown(f"<div class='chat-bubble chat-ai'>{ans}</div>", unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)

# ----------------------------------------------------
# Pages
# ----------------------------------------------------
st.markdown('<div class="kenzo-shell">', unsafe_allow_html=True)

# HOME
if menu == "Home":
    show_logo(center=True, width_px=170)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Kenzo AI</div>", unsafe_allow_html=True)
    st.markdown("<div class='kenzo-caption'>Unified chat across investments, travel, docs, LinkedIn, and cars. Ask anything.</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)
    # If your API has /chat general endpoint; else route to docs for now:
    try:
        r = requests.get(f"{API_BASE}/health", timeout=3)
        has_chat = True
    except Exception:
        has_chat = False
    chat_ui("home_chat", "chat" if has_chat else "chat_docs", header="Chat")

# INVESTMENT
elif menu == "Investment":
    show_logo(center=True, width_px=150)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Portfolio Dashboard</div>", unsafe_allow_html=True)

    # Dashboard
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
            st.info("Upload positions to see dashboard.")
    except Exception:
        st.info("Upload positions to see dashboard.")

    # Upload CSVs/XLSX from any broker
    st.markdown('<div class="kenzo-subcard">Upload CSV/XLSX from any account; backend auto-detects columns.</div>', unsafe_allow_html=True)
    files = st.file_uploader("Upload positions", type=["csv","xlsx"], accept_multiple_files=True, key="inv_upl")
    if st.button("Upload & Refresh", disabled=not files):
        for f in files:
            try:
                r = requests.post(f"{API_BASE}/upload/auto", files={"files": (f.name, f.getvalue(), "application/octet-stream")})
                st.write(r.json() if r.ok else r.text)
            except Exception as e:
                st.error(e)
        st.experimental_rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    chat_ui("invest_chat","chat_invest", header="Ask Investment Agent", placeholder="Ask about allocations, concentration, rebalancing…")

# TRAVEL
elif menu == "Travel":
    show_logo(center=True, width_px=150)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Travel Tools</div>", unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    origin = c1.text_input("Origin","SFO")
    dest   = c2.text_input("Destination","JFK")
    depart = c3.text_input("Depart YYYY-MM-DD","")
    ret    = c4.text_input("Return YYYY-MM-DD (optional)","")
    pax    = st.number_input("Passengers",1,10,1,1)
    if st.button("Search Flights"):
        r = requests.get(f"{API_BASE}/travel/flights", params={"origin":origin,"dest":dest,"depart":depart,"return_date":ret or None,"pax":pax})
        st.json(r.json() if r.ok else {"error": r.text})
    st.markdown('</div>', unsafe_allow_html=True)
    chat_ui("travel_chat","chat_travel", header="Ask Travel Agent", placeholder="Routes, dates, hotels, itineraries…")

# DOCS (RAG)
elif menu == "Docs":
    show_logo(center=True, width_px=150)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Your Documents</div>", unsafe_allow_html=True)
    left, right = st.columns([1,1])
    with left:
        pdfs = st.file_uploader("Upload PDFs", type=["pdf"], accept_multiple_files=True)
        if st.button("Upload to RAG", disabled=not pdfs):
            for f in pdfs:
                try:
                    r = requests.post(f"{RAG_BASE}/rag/upload", files={"file": (f.name, f.getvalue(), "application/pdf")}, timeout=120)
                    if r.ok: st.success(f"Uploaded: {f.name}")
                    else:    st.error(f"Failed {f.name}: {r.text}")
                except Exception as e:
                    st.error(f"{f.name} → {e}")
    with right:
        st.markdown("<div class='kenzo-subcard'>Once uploaded, ask questions in the chat below. Answers are grounded by embeddings via Chroma.</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)
    chat_ui("docs_chat","chat_docs", header="Ask about your PDFs", placeholder="Ask a question about the uploaded docs…")

# LINKEDIN
elif menu == "LinkedIn":
    show_logo(center=True, width_px=150)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>LinkedIn Drafts</div>", unsafe_allow_html=True)
    topic    = st.text_input("Topic","AI for EPMs")
    audience = st.text_input("Audience","TPMs in AI orgs")
    tone     = st.selectbox("Tone",["authoritative","practical","thoughtful","storytelling"],0)
    length   = st.selectbox("Length",["Short","Medium","Long"],1)
    count    = st.number_input("Posts to generate this cycle",1,10,2,1)
    if st.button("Generate Posts"):
        try:
            r = requests.post(f"{API_BASE}/linkedin/generate", json={"topic":topic,"audience":audience,"tone":tone,"length":length,"count":int(count)}, timeout=240)
            st.session_state["li_posts"] = r.json().get("posts",[]) if r.ok else []
        except Exception as e:
            st.error(e)
    for i, p in enumerate(st.session_state.get("li_posts",[]), 1):
        st.subheader(f"Draft {i}")
        st.text_area(f"Post {i}", value=p, height=220, key=f"li_post_{i}")
    st.markdown('</div>', unsafe_allow_html=True)
    chat_ui("linkedin_chat","chat_linkedin", header="Ask LinkedIn Coach", placeholder="Ideas, hooks, outlines, edits…")

# CARS
elif menu == "Cars":
    show_logo(center=True, width_px=150)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Car Research Digest</div>", unsafe_allow_html=True)

    def _latest():
        try:
            r = requests.get(f"{API_BASE}/cars/digest", timeout=10)
            if r.ok: return r.json()
        except Exception: pass
        return {"overview":"No digest yet.","items":[],"ts":0}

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
    with c2:
        if st.button("Load Latest Digest"):
            digest = _latest()

    st.subheader("Overview")
    st.write(digest.get("overview","No overview."))

    st.subheader("Articles")
    for it in digest.get("items", []):
        st.markdown(f"**{it.get('title','')}**")
        st.write((it.get("summary","") or "")[:500] + ("…" if len(it.get("summary",""))>500 else ""))
        if it.get("link"): st.write(it["link"])
        st.markdown("---")

    st.markdown('</div>', unsafe_allow_html=True)
    chat_ui("cars_chat","chat_cars", header="Ask Cars Agent", placeholder="New models, reviews, track times…")

# SETTINGS
elif menu == "Settings":
    show_logo(center=True, width_px=140)
    st.markdown('<div class="kenzo-card">', unsafe_allow_html=True)
    st.markdown("<div class='kenzo-title'>Health Checks</div>", unsafe_allow_html=True)
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Ping Core API"):
            try:
                r = requests.get(f"{API_BASE}/health", timeout=5)
                st.json(r.json() if r.ok else {"error": r.text})
            except Exception as e:
                st.error(e)
    with col2:
        if st.button("Ping RAG Server"):
            try:
                r = requests.get(f"{RAG_BASE}/rag/health", timeout=5)
                st.json(r.json() if r.ok else {"error": r.text})
            except Exception as e:
                st.error(e)
    with col3:
        st.caption("Switch Dark/Light in the sidebar Appearance toggle.")
    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)