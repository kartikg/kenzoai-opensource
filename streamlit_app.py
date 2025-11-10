import os, time, math, subprocess, json
from pathlib import Path
import requests
import pandas as pd
import streamlit as st
from typing import Optional, List, Dict, Any

from kenzo_config import (
    get_logo_dir,
    get_api_base_url,
    get_rag_base_url,
    get_api_key,
)

st.set_page_config(page_title="Kenzo AI", page_icon="🤖", layout="wide")
API_BASE = get_api_base_url().rstrip("/")
RAG_BASE = get_rag_base_url().rstrip("/")
AGENTS = ["Home","Investment","Travel","Docs","LinkedIn","Cars"]
MEMORY_FILTERS = [("All", None), ("General", "general")] + [(agent, agent) for agent in AGENTS]
API_TOKEN = get_api_key()
ROOT_DIR = Path(__file__).resolve().parent

def _init_state():
    ss = st.session_state
    ss.setdefault("theme", "dark")
    ss.setdefault("stream_mode_global", True)
    ss.setdefault("chat_ids", {})
    ss.setdefault("metrics", {a: {"sent_tokens":0,"recv_tokens":0,"messages":0} for a in AGENTS})
    ss.setdefault("li_posts", [])
    ss.setdefault("fire_prompt", None)
    ss.setdefault("test_results", {})
    ss.setdefault("portfolio_account", "Investment")
_init_state()

def approx_tokens(text: str) -> int:
    return max(1, math.ceil(len(text)/4)) if text else 0

def apply_theme_css(theme: str):
    if theme == "light":
        bg, text = "#FDFDFD", "#0C101A"
        card, card2 = "#FFFFFF", "#F2F4F8"
        divider = "rgba(12,16,26,0.08)"
        bubble_me, bubble_ai = "#E6F0FF", "#F5F6FA"
        shadow = "0 15px 35px rgba(15,19,30,0.08)"
        accent = "#2563EB"
        sidebar_bg = "#F5F6FB"
    else:
        bg, text = "#050910", "#F5F7FA"
        card, card2 = "rgba(15,20,32,0.92)", "rgba(18,26,44,0.85)"
        divider = "rgba(255,255,255,0.08)"
        bubble_me, bubble_ai = "#0D2142", "#121A2F"
        shadow = "0 18px 45px rgba(0,0,0,0.45)"
        accent = "#4ADE80"
        sidebar_bg = "#0B1324"
    st.markdown(f"""
    <style>
    html, body, .stApp {{ background:{bg}; color:{text}; font-family:"Inter","Helvetica Neue",sans-serif; }}
    .stApp header {{ background: transparent; }}
    .shell {{ max-width:1180px; margin:0 auto; padding: 12px 18px 40px; }}
    .card {{ background:{card}; border:1px solid {divider}; border-radius:22px; padding:20px 24px; margin:16px 0 24px; box-shadow:{shadow}; backdrop-filter: blur(16px); }}
    .subcard {{ background:{card2}; border:1px solid {divider}; border-radius:16px; padding:14px 18px; }}
    .h1 {{ font-weight:700; font-size:1.45rem; margin:0 0 10px 0; letter-spacing:0.02em; }}
    .section-pill {{ text-transform:uppercase; letter-spacing:0.16em; font-size:0.72rem; color:{accent}; margin-bottom:6px; display:inline-block; }}
    .bubble {{ border-radius:16px; padding:10px 12px; margin:8px 0; line-height:1.45; }}
    .user {{ background:{bubble_me}; }}
    .ai {{ background:{bubble_ai}; }}
    .divider {{ height:1px; background:{divider}; margin:14px 0; }}
    button[kind="primary"] {{ border-radius:999px; border:none; background:linear-gradient(90deg,{accent},#14B8A6); color:#0F172A; font-weight:600; }}
    button[kind="primary"]:hover {{ opacity:0.9; }}
    .status-badge {{ padding:2px 10px; border-radius:999px; font-size:0.75rem; font-weight:600; display:inline-block; }}
    .status-ready {{ background:rgba(74,222,128,0.12); color:#4ADE80; }}
    .status-processing {{ background:rgba(250,204,21,0.12); color:#FACC15; }}
    .status-pending {{ background:rgba(37,99,235,0.12); color:{accent}; }}
    .status-error {{ background:rgba(248,113,113,0.12); color:#F87171; }}
    .tag-chip {{ padding:2px 12px; border-radius:999px; border:1px solid {divider}; font-size:0.7rem; margin-right:6px; text-transform:uppercase; letter-spacing:0.08em; }}
    .hero-headline {{ font-size:2.3rem; font-weight:700; margin-bottom:6px; letter-spacing:0.02em; }}
    .hero-subtext {{ font-size:1rem; color:rgba(245,247,250,0.85); }}
    .hero-band {{ background:linear-gradient(120deg,rgba(37,99,235,0.5),rgba(13,148,136,0.45)); border-radius:24px; padding:24px 28px; margin-bottom:24px; display:flex; align-items:center; gap:24px; }}
    [data-testid="stSidebar"] {{
        min-width:270px;
        max-width:270px;
        background:{sidebar_bg};
        padding:20px 16px 60px;
        box-shadow: 8px 0 30px rgba(0,0,0,0.25);
    }}
    [data-testid="stSidebar"] .stMarkdown p, [data-testid="stSidebar"] label {{ color:{text}; }}
    </style>
    """, unsafe_allow_html=True)
apply_theme_css(st.session_state["theme"])

LOGO_DIR = get_logo_dir()
LIGHT_LOGO = os.path.join(LOGO_DIR, "lightlogo.png")
DARK_LOGO  = os.path.join(LOGO_DIR, "darklogo.png")
def show_logo(width=120):
    path = DARK_LOGO if st.session_state["theme"] == "dark" else LIGHT_LOGO
    if os.path.exists(path): st.image(path, width=width)


def _request(method: str, url: str, **kwargs):
    headers = kwargs.pop("headers", {})
    if url.startswith(API_BASE) and API_TOKEN:
        headers = {**headers, "X-KENZO-API-KEY": API_TOKEN}
    return requests.request(method, url, headers=headers, **kwargs)


def _api_error_text(resp):
    try:
        data = resp.json()
        if isinstance(data, dict):
            detail = data.get("detail")
            if isinstance(detail, str):
                return detail
            return json.dumps(data)
    except Exception:
        pass
    return resp.text


def status_badge(status: str) -> str:
    label = (status or "pending").title()
    cls = (status or "pending").lower()
    return f"<span class='status-badge status-{cls}'>{label}</span>"


def freshness_badge(updated_at: Optional[int], interval: int) -> str:
    if not updated_at:
        return status_badge("pending")
    age = time.time() - updated_at
    if age <= interval * 1.2:
        return status_badge("ready")
    if age <= interval * 3:
        return status_badge("processing")
    return status_badge("error")


def render_tool_traces(traces: Optional[List[Dict[str, Any]]]):
    if not traces:
        return
    with st.container():
        st.caption("Tool traces")
        for trace in traces:
            title = trace.get("title") or trace.get("name") or "Tool"
            duration = trace.get("duration_ms")
            meta = trace.get("meta") or {}
            bits = []
            if duration is not None:
                bits.append(f"{duration} ms")
            if meta.get("matches") is not None:
                bits.append(f"{meta['matches']} matches")
            if meta.get("k") is not None:
                bits.append(f"k={meta['k']}")
            summary = " · ".join(bits) if bits else ""
            st.caption(f"🔧 {title}{f' ({summary})' if summary else ''}")
            snippet = (trace.get("content") or "").strip()
            if snippet:
                if len(snippet) > 320:
                    snippet = snippet[:320].rstrip() + "..."
                st.write(snippet)


def _run_test_command(key: str, cmd: list[str], timeout: int = 300, env: Optional[dict] = None):
    st.session_state.setdefault("test_results", {})
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    try:
        res = subprocess.run(
            cmd,
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=merged_env,
        )
        ok = res.returncode == 0
        output = f"{res.stdout}{res.stderr}".strip()
    except Exception as e:
        ok = False
        output = str(e)
    st.session_state["test_results"][key] = {
        "ok": ok,
        "output": output,
        "ts": time.time(),
    }


def _render_test_status(key: str, label: str):
    data = st.session_state.get("test_results", {}).get(key)
    if not data:
        st.caption(f"{label}: not run yet")
        return
    icon = "✅" if data.get("ok") else "❌"
    ts = data.get("ts")
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else ""
    st.caption(f"{label}: {icon} {stamp}")
    output = data.get("output") or "(no output)"
    if len(output) > 1500:
        output = output[-1500:]
        output = "...\n" + output
    with st.expander(f"View log — {label}", expanded=not data.get("ok")):
        st.code(output, language="bash")

# ---------- Sidebar ----------
with st.sidebar:
    show_logo(120)
    st.markdown("### KenzoAI")
    st.caption("Dark theme active")
    st.session_state["theme"] = "dark"
    st.session_state["stream_mode_global"] = st.toggle("Stream responses", value=st.session_state["stream_mode_global"])
    st.markdown("---")
    menu = st.radio(
        "Workspace",
        ["Home","Investment","Statement Upload","Travel","Docs","LinkedIn","Cars","Memory","Monitor"],
        index=0
    )
    new_chat_disabled = menu not in AGENTS
    if st.button("➕ New chat", disabled=new_chat_disabled):
        try:
            r = _request("POST", f"{API_BASE}/history/conversations", params={"agent": menu}, timeout=10)
            if r.ok:
                chat_id = r.json().get("id")
                st.session_state["chat_ids"][menu] = chat_id
                st.success("New chat started.")
            else:
                st.error(r.text)
        except Exception as e:
            st.error(e)
        st.rerun()

def ensure_chat_id(agent: str):
    cid = st.session_state["chat_ids"].get(agent)
    if cid: return cid
    try:
        r = _request("POST", f"{API_BASE}/history/conversations", params={"agent": agent}, timeout=10)
        if r.ok:
            cid = r.json().get("id")
            st.session_state["chat_ids"][agent] = cid
            return cid
    except:
        pass
    return None

def load_messages(chat_id: int):
    try:
        r = _request("GET", f"{API_BASE}/history/messages", params={"chat_id": chat_id}, timeout=10)
        return r.json() if r.ok else []
    except:
        return []

def fetch_suggest(agent: str, chat_id: int):
    try:
        r = _request("GET", f"{API_BASE}/suggest", params={"agent": agent, "chat_id": chat_id, "n": 3}, timeout=20)
        if r.ok:
            data = r.json()
            return data.get("suggest") or data.get("suggestions") or []
    except:
        pass
    return []


def fetch_accounts() -> List[str]:
    try:
        resp = _request("GET", f"{API_BASE}/investment/accounts", timeout=10)
        if resp.ok:
            accounts = resp.json().get("accounts", [])
            accounts = [a for a in accounts if a]
            dedup = []
            for acct in accounts:
                if acct not in dedup:
                    dedup.append(acct)
            return dedup or ["Investment", "Retirement"]
    except Exception:
        pass
    return ["Investment", "Retirement"]

def fetch_memory_notes(agent: Optional[str] = None, limit: int = 40) -> List[Dict[str, Any]]:
    params = {"limit": limit}
    if agent:
        params["agent"] = agent
    try:
        resp = _request("GET", f"{API_BASE}/memory", params=params, timeout=10)
        if resp.ok:
            return resp.json().get("memory", [])
    except Exception:
        pass
    return []

def add_memory_note_remote(text: str, agent: Optional[str]):
    params = {"text": text}
    if agent:
        params["agent"] = agent
    resp = _request("POST", f"{API_BASE}/memory/upsert", params=params, timeout=10)
    resp.raise_for_status()

def delete_memory_note_remote(note_id: int):
    resp = _request("DELETE", f"{API_BASE}/memory/{note_id}", timeout=10)
    resp.raise_for_status()

def fetch_docs_index(collection: Optional[str] = None) -> List[Dict[str, Any]]:
    params = {"collection": collection} if collection else {}
    try:
        resp = _request("GET", f"{RAG_BASE}/rag/documents", params=params or None, timeout=15)
        if resp.ok:
            return resp.json().get("documents", [])
    except Exception:
        pass
    return []

def delete_doc_remote(doc_id: str):
    resp = _request("DELETE", f"{RAG_BASE}/rag/documents/{doc_id}", timeout=30)
    resp.raise_for_status()

def fetch_cache_status() -> Dict[str, Dict[str, Any]]:
    try:
        resp = _request("GET", f"{API_BASE}/status/caches", timeout=10)
        if resp.ok:
            return resp.json().get("caches", {})
    except Exception:
        pass
    return {}

def send_prompt_stream(agent: str, chat_id: int, prompt: str):
    st.session_state["metrics"][agent]["sent_tokens"] += approx_tokens(prompt)
    st.session_state["metrics"][agent]["messages"] += 1
    with st.chat_message("user", avatar="🧑"):
        st.markdown(f"<div class='bubble user'>{prompt}</div>", unsafe_allow_html=True)
    with st.chat_message("assistant", avatar="🤖"):
        ph = st.empty()
        acc = []
        try:
            r = _request(
                "POST",
                f"{API_BASE}/chat_stream",
                json={"prompt": prompt, "chat_id": chat_id, "agent": agent},
                stream=True,
                timeout=None,
            )
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line: continue
                acc.append(line)
                ph.markdown(f"<div class='bubble ai'>{''.join(acc)}</div>", unsafe_allow_html=True)
        except Exception as e:
            st.error(str(e))
    st.session_state["metrics"][agent]["recv_tokens"] += approx_tokens("".join(acc))
    st.rerun()

def chat_section(agent: str, header: str, placeholder: str):
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown(f"<div class='h1'>{header}</div>", unsafe_allow_html=True)
    chat_id = ensure_chat_id(agent)
    if chat_id is None:
        st.error("Could not start chat. Check API /health.")
        st.markdown('</div>', unsafe_allow_html=True)
        return
    for m in load_messages(chat_id):
        css = "ai" if m["role"] == "assistant" else "user"
        avatar = "🤖" if m["role"] == "assistant" else "🧑"
        with st.chat_message(m["role"], avatar=avatar):
            st.markdown(f"<div class='bubble {css}'>{m['content']}</div>", unsafe_allow_html=True)
            if m["role"] == "assistant":
                meta = m.get("metadata") or {}
                traces = meta.get("tool_traces") if isinstance(meta, dict) else None
                render_tool_traces(traces)

    suggests = fetch_suggest(agent, chat_id)
    if suggests:
        st.markdown("<div class='divider'></div>", unsafe_allow_html=True)
        cols = st.columns(len(suggests))
        for i, q in enumerate(suggests):
            key = f"sug_{agent}_{chat_id}_{i}_{abs(hash(q))%100000}"
            if cols[i].button(f"➡️ {q}", key=key):
                st.session_state["fire_prompt"] = {"agent":agent, "chat_id":chat_id, "q":q, "ts":time.time()}
                st.toast(f"Asking: {q[:80]}")
                st.rerun()

    user_prompt = st.chat_input(placeholder)
    if user_prompt:
        if st.session_state["stream_mode_global"]:
            send_prompt_stream(agent, chat_id, user_prompt)
        else:
            r = _request("POST", f"{API_BASE}/chat", json={"prompt": user_prompt, "chat_id": chat_id, "agent": agent}, timeout=240)
            payload = r.json() if r.ok else {"answer": r.text}
            ans = payload.get("answer","")
            with st.chat_message("assistant", avatar="🤖"):
                st.markdown(f"<div class='bubble ai'>{ans}</div>", unsafe_allow_html=True)
                render_tool_traces(payload.get("tool_traces"))
            st.session_state["metrics"][agent]["sent_tokens"] += approx_tokens(user_prompt)
            st.session_state["metrics"][agent]["recv_tokens"] += approx_tokens(ans)
            st.session_state["metrics"][agent]["messages"] += 1

    fp = st.session_state.get("fire_prompt")
    if fp and fp.get("agent")==agent and fp.get("chat_id")==chat_id:
        q = fp.get("q","")
        st.session_state["fire_prompt"] = None
        if q:
            if st.session_state["stream_mode_global"]:
                send_prompt_stream(agent, chat_id, q)
            else:
                r = _request("POST", f"{API_BASE}/chat", json={"prompt": q, "chat_id": chat_id, "agent": agent}, timeout=240)
                ans = (r.json() if r.ok else {"answer": r.text}).get("answer","")
                with st.chat_message("assistant", avatar="🤖"):
                    st.markdown(f"<div class='bubble ai'>{ans}</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<div class="shell">', unsafe_allow_html=True)
st.markdown("<div class='hero-band'>", unsafe_allow_html=True)
hero_cols = st.columns([1,3])
with hero_cols[0]:
    show_logo(90)
with hero_cols[1]:
    st.markdown("<div class='hero-headline'>KenzoAI</div>", unsafe_allow_html=True)
    st.markdown("<div class='hero-subtext'>Your private multi-agent command center for portfolios, travel, docs, and more — all on-device.</div>", unsafe_allow_html=True)
st.markdown("</div>", unsafe_allow_html=True)

# ---------- Pages ----------
if menu == "Home":
    chat_section("Home", "KenzoAI — Unified Chat", "Ask anything…")

elif menu == "Investment":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Portfolio Dashboard</div>", unsafe_allow_html=True)
    accounts = fetch_accounts()
    default_acct = st.session_state.get("portfolio_account", accounts[0])
    if default_acct not in accounts:
        default_acct = accounts[0]
    portfolio_acct = st.selectbox("Account", accounts, index=accounts.index(default_acct))
    st.session_state["portfolio_account"] = portfolio_acct
    if st.button("Refresh portfolio now", key="refresh_portfolio_btn"):
        try:
            _request("POST", f"{API_BASE}/portfolio/refresh", timeout=60)
            st.success("Portfolio refreshed.")
            st.rerun()
        except Exception as e:
            st.error(f"Refresh failed: {e}")
    try:
        r = _request("GET", f"{API_BASE}/portfolio/summary", timeout=20)
        data = r.json() if r.ok else {"overall": {}, "accounts": {}}
        overall = data.get("overall", {})
        value = overall.get("portfolio_value") or 0
        cost_basis = overall.get("cost_basis") or 0
        gain = overall.get("unrealized_gain") or (value - cost_basis)
        gain_pct = overall.get("unrealized_gain_pct")
        holdings = overall.get("holdings", 0)
        st.markdown("#### Overall Portfolio")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Portfolio Value", f"${value:,.0f}")
        c2.metric("Cost Basis", f"${cost_basis:,.0f}")
        c3.metric("Unrealized Gain", f"${gain:,.0f}")
        c4.metric("Gain %", f"{gain_pct:.2f}%" if gain_pct is not None else "–")
        c5.metric("Holdings", str(holdings))

        acct_payload = data.get("accounts", {})
        if acct_payload:
            st.markdown("#### Account Breakdown")
            ordered_accounts = ["Investment", "Retirement"]
            ordered_accounts += [acct for acct in acct_payload.keys() if acct not in ordered_accounts]
            for acct_name in ordered_accounts:
                payload = acct_payload.get(acct_name)
                if not payload:
                    continue
                summary = payload.get("summary", {})
                positions = payload.get("positions", [])
                st.markdown(f"##### {acct_name} Portfolio")
                cols = st.columns(4)
                cols[0].metric("Value", f"${summary.get('portfolio_value',0):,.0f}")
                cols[1].metric("Cost Basis", f"${summary.get('cost_basis',0):,.0f}")
                cols[2].metric("Gain", f"${summary.get('unrealized_gain',0):,.0f}")
                gain_pct_acct = summary.get("unrealized_gain_pct")
                cols[3].metric("Gain %", f"{gain_pct_acct:.2f}%" if gain_pct_acct is not None else "–")
                if positions:
                    table_rows = []
                    for p in positions:
                        table_rows.append({
                            "symbol": p.get("symbol"),
                            "quantity": p.get("quantity"),
                            "avg_cost": p.get("avg_cost"),
                            "cost_basis": p.get("cost_basis"),
                            "last_price": p.get("last_price"),
                            "market_value": p.get("market_value"),
                            "unrealized_gain": p.get("unrealized_gain"),
                            "unrealized_gain_pct": p.get("unrealized_gain_pct"),
                            "currency": p.get("currency", "USD"),
                        })
                    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
                else:
                    st.info("No holdings for this account yet.")
        else:
            st.info("Upload positions later, then refresh.")
    except Exception as e:
        st.info(f"Upload positions later, then refresh. ({e})")
    st.markdown('</div>', unsafe_allow_html=True)
    try:
        alerts_resp = _request("GET", f"{API_BASE}/portfolio/alerts", timeout=10)
        if alerts_resp.ok:
            alerts = alerts_resp.json().get("alerts", {})
            if alerts:
                st.markdown('<div class="card">', unsafe_allow_html=True)
                st.markdown("<div class='h1'>Daily Signals</div>", unsafe_allow_html=True)
                risk = alerts.get("risk") or []
                opp = alerts.get("opportunity") or []
                if risk:
                    st.markdown("#### ⚠️ Watchlist")
                    for item in risk:
                        st.write(f"• {item}")
                if opp:
                    st.markdown("#### 📈 Momentum")
                    for item in opp:
                        st.write(f"• {item}")
                if not (risk or opp):
                    st.caption("All quiet today.")
                st.markdown('</div>', unsafe_allow_html=True)
    except Exception:
        pass
    chat_section("Investment", "Investment Agent", "Ask about allocations, risks, rebalancing…")

elif menu == "Statement Upload":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Statement Uploads</div>", unsafe_allow_html=True)
    st.caption("Upload CSV or PDF statements for the Investment agent to learn from.")
    account_options = ["Investment", "Retirement"]
    current_acct = st.session_state.get("portfolio_account", "Investment")
    try:
        fetched_accounts = fetch_accounts()
        for acct in fetched_accounts:
            if acct not in account_options:
                account_options.append(acct)
    except Exception:
        pass
    acct_index = account_options.index(current_acct) if current_acct in account_options else 0
    upload_account = st.selectbox("Account Type", account_options, index=acct_index)
    st.session_state["portfolio_account"] = upload_account
    files = st.file_uploader("Upload statements", type=["csv","pdf"], accept_multiple_files=True)
    if st.button("Upload Files", disabled=not files):
        refreshed = False
        for f in files:
            mime = f.type or ("application/pdf" if f.name.lower().endswith(".pdf") else "text/csv")
            with st.status(f"Uploading {f.name}…", expanded=True) as status:
                try:
                    resp = _request(
                        "POST",
                        f"{API_BASE}/investment/statements/upload",
                        params={"account_type": upload_account},
                        files={"file": (f.name, f.getvalue(), mime)},
                        timeout=240,
                    )
                    if resp.ok:
                        status.update(label=f"{f.name} uploaded", state="complete")
                        refreshed = True
                        st.toast(f"Uploaded {f.name}", icon="✅")
                    else:
                        detail = _api_error_text(resp)
                        status.update(label=f"Failed {f.name}: {detail}", state="error")
                        st.toast(f"{f.name} failed — {detail}", icon="⚠️")
                except Exception as e:
                    status.update(label=f"{f.name} → {e}", state="error")
        if refreshed:
            try:
                _request("POST", f"{API_BASE}/portfolio/refresh", timeout=60)
            except Exception as e:
                st.warning(f"Portfolio refresh failed: {e}")
        st.rerun()

    def _load_statements():
        try:
            resp = _request("GET", f"{API_BASE}/investment/statements", timeout=20)
            if resp.ok:
                return resp.json().get("statements", [])
            st.error(f"Failed to fetch statements: {resp.text}")
        except Exception as e:
            st.error(f"Unable to fetch statements: {e}")
        return []

    statements = _load_statements()
    st.markdown("---")
    st.subheader("Uploaded Statements")
    if statements:
        table_rows = []
        for row in statements:
            ts = int(row.get("uploaded_at", 0) or 0)
            human = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"
            table_rows.append({
                "ID": row.get("id"),
                "Filename": row.get("filename"),
                "Account": row.get("account_type", "Investment"),
                "Uploaded": human
            })
        st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
        st.markdown("### Manage Files")
        for row in statements:
            cols = st.columns([4,3,2,2])
            ts = int(row.get("uploaded_at", 0) or 0)
            human = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"
            cols[0].markdown(f"**{row.get('filename')}**")
            acct = row.get("account_type", "Investment")
            new_acct = cols[1].selectbox(
                "Account",
                account_options,
                index=account_options.index(acct) if acct in account_options else 0,
                key=f"acct_sel_{row['id']}"
            )
            if new_acct != acct:
                try:
                    resp = _request(
                        "POST",
                        f"{API_BASE}/investment/statements/{row['id']}/account",
                        params={"account_type": new_acct},
                        timeout=20
                    )
                    if resp.ok:
                        st.success(f"Updated {row.get('filename')} to {new_acct}")
                    else:
                        st.error(resp.text)
                except Exception as e:
                    st.error(e)
                st.rerun()
            cols[2].write(human)
            if cols[3].button("Delete", key=f"del_stmt_{row['id']}"):
                try:
                    resp = _request("DELETE", f"{API_BASE}/investment/statements/{row['id']}", timeout=30)
                    if resp.ok:
                        st.success(f"Deleted {row.get('filename')}")
                    else:
                        st.error(resp.text)
                except Exception as e:
                    st.error(e)
                st.rerun()
    else:
        st.info("No statements uploaded yet.")
    st.markdown('</div>', unsafe_allow_html=True)

elif menu == "Travel":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Travel Tools</div>", unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    origin = c1.text_input("Origin","SFO")
    dest   = c2.text_input("Destination","JFK")
    depart = c3.text_input("Depart YYYY-MM-DD","")
    ret    = c4.text_input("Return YYYY-MM-DD (optional)","")
    pax    = st.number_input("Passengers",1,10,1,1)
    if st.button("Search Flights"):
        try:
            r = _request(
                "GET",
                f"{API_BASE}/travel/flights",
                params={"origin":origin,"dest":dest,"depart":depart,"return_date":ret or None,"pax":pax},
                timeout=20
            )
            if r.ok:
                st.json(r.json())
            else:
                st.error(f"API error: {r.status_code} — {r.text}")
        except Exception as e:
            st.error(f"Travel search failed: {e}")
    st.markdown('</div>', unsafe_allow_html=True)
    chat_section("Travel", "Travel Agent", "Routes, dates, hotels, itineraries…")

elif menu == "Docs":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Your Documents</div>", unsafe_allow_html=True)
    left,right = st.columns([1,1])
    with left:
        files = st.file_uploader("Upload PDFs or TXT", type=["pdf","txt"], accept_multiple_files=True)
        collection = st.text_input("Collection / Tag", "general")
        if st.button("Upload to RAG", disabled=not files):
            for f in files:
                try:
                    mime = f.type or ("application/pdf" if f.name.lower().endswith(".pdf") else "text/plain")
                    r = _request(
                        "POST",
                        f"{RAG_BASE}/rag/upload",
                        params={"collection": collection or "general"},
                        files={"file": (f.name, f.getvalue(), mime)},
                        timeout=180
                    )
                    if r.ok:
                        data = r.json()
                        st.success(f"Queued {f.name} (job {data.get('job_id')})")
                        st.toast(f"{f.name} queued for ingestion", icon="📄")
                    else:
                        detail = _api_error_text(r)
                        st.error(f"Failed {f.name}: {detail}")
                        st.toast(f"{f.name} failed — {detail}", icon="⚠️")
                except Exception as e:
                    st.error(f"{f.name} → {e}")
                    st.toast(f"{f.name} → {e}", icon="⚠️")
    with right:
        q = st.text_input("Ask your documents","What are the key action items?")
        if st.button("Search"):
            try:
                r = _request("GET", f"{RAG_BASE}/rag/query", params={"q": q, "k": 5}, timeout=30)
                if r.ok:
                    hits = r.json().get("matches", [])
                    for h in hits:
                        st.markdown(f"**{h['meta'].get('source','')}**")
                        st.write(h["text"][:600])
                        st.markdown("---")
                else:
                    st.error(r.text)
            except Exception as e:
                st.error(e)
    st.markdown('</div>', unsafe_allow_html=True)
    collection_tabs = ["All", "general", "travel", "investments", "research"]
    selected_collection = st.radio("Filter collections", collection_tabs, horizontal=True)
    filter_value = None if selected_collection == "All" else selected_collection
    docs = fetch_docs_index(filter_value)
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Document Catalog</div>", unsafe_allow_html=True)
    if docs:
        for doc in docs:
            status = doc.get("status", "pending")
            cols = st.columns([4, 2, 2, 1])
            badge = status_badge(status)
            size = doc.get("size_bytes") or 0
            ts = int(doc.get("uploaded_at") or 0)
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"
            cols[0].markdown(f"**{doc.get('filename')}**<br>{badge}", unsafe_allow_html=True)
            cols[1].caption(f"Uploaded {stamp}")
            cols[2].caption(f"{doc.get('chunk_count',0)} chunks • {size/1024:.1f} KB")
            if cols[3].button("Delete", key=f"doc_del_{doc['id']}"):
                try:
                    delete_doc_remote(doc["id"])
                    st.success("Deleted document.")
                except Exception as e:
                    st.error(e)
                st.rerun()
            if doc.get("error"):
                st.warning(doc.get("error"))
        st.caption("Tip: statuses update automatically every few seconds. Processing jobs will show the yellow badge.")
    else:
        st.caption("No documents ingested yet.")
    st.markdown('</div>', unsafe_allow_html=True)
    chat_section("Docs", "Docs RAG Agent", "Ask about your uploaded PDFs…")

elif menu == "LinkedIn":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>LinkedIn Drafts</div>", unsafe_allow_html=True)
    use_case = st.selectbox("Template", ["LinkedIn Post", "Weekly Recap Email", "Standup Update"])
    tone     = st.selectbox("Tone",["authoritative","practical","thoughtful","storytelling"],0)
    length   = st.selectbox("Length",["Short","Medium","Long"],1)
    subject  = st.text_input("Topic / Subject","AI for EPMs")
    audience = st.text_input("Audience","TPMs in AI orgs")
    count    = st.number_input("Drafts to generate",1,10,1,1)
    if st.button("Generate", key="li_generate"):
        try:
            payload = {"topic":subject,"audience":audience,"tone":tone,"length":length,"count":int(count),"template":use_case}
            r = _request("POST", f"{API_BASE}/content/generate", json=payload, timeout=60)
            if r.ok:
                st.session_state["li_posts"] = r.json().get("drafts", [])
                if not st.session_state["li_posts"]:
                    st.warning("No posts returned. (Empty list)")
                st.rerun()
            else:
                st.error(f"API error: {r.status_code} — {r.text}")
        except Exception as e:
            st.error(f"Request failed: {e}")
    for i, p in enumerate(st.session_state.get("li_posts",[]), 1):
        st.subheader(f"Draft {i}")
        st.text_area(f"Post {i}", value=p, height=220, key=f"li_post_{i}")
    st.markdown('</div>', unsafe_allow_html=True)
    chat_section("LinkedIn", "LinkedIn Coach", "Hooks, outlines, edits…")

elif menu == "Cars":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Car Research Digest</div>", unsafe_allow_html=True)
    def _latest():
        try:
            r = _request("GET", f"{API_BASE}/cars/digest", timeout=10)
            return r.json() if r.ok else {"overview":"", "items":[], "ts":0}
        except:
            return {"overview":"", "items":[], "ts":0}
    digest = _latest()
    ts = int(digest.get("ts") or 0)
    if ts: st.caption(f"Last updated: {time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}")
    c1,c2 = st.columns(2)
    with c1:
        if st.button("Refresh Digest Now"):
            r = _request("POST", f"{API_BASE}/cars/refresh", timeout=180)
            st.success("Digest refreshed.") if r.ok else st.error(r.text)
            digest = _latest()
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

elif menu == "Memory":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Memory Console</div>", unsafe_allow_html=True)
    tabs = st.tabs([label for label, _ in MEMORY_FILTERS])
    for (label, agent_key), tab in zip(MEMORY_FILTERS, tabs):
        with tab:
            st.caption(f"Notes for {label}")
            notes = fetch_memory_notes(agent_key)
            if notes:
                for note in notes:
                    note_id = note.get("id")
                    ts = int(note.get("created_at") or 0)
                    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"
                    key_label = note.get("key") or agent_key or "general"
                    cols = st.columns([7, 1])
                    with cols[0]:
                        chips = f"<span class='tag-chip'>{key_label.title()}</span>"
                        st.markdown(f"{chips}<strong>{stamp}</strong>", unsafe_allow_html=True)
                        st.write(note.get("value",""))
                    with cols[1]:
                        if note_id and st.button("Delete", key=f"mem_del_{label}_{note_id}"):
                            try:
                                delete_memory_note_remote(note_id)
                                st.success("Deleted note.")
                            except Exception as e:
                                st.error(e)
                            st.rerun()
                    st.divider()
            else:
                st.info("No notes yet.")
            if label != "All":
                st.markdown("**Add note**")
                new_note = st.text_area("Details", key=f"mem_new_{label}")
                btn_label = f"Save ({label})"
                if st.button(btn_label, key=f"mem_save_{label}", disabled=not new_note.strip()):
                    try:
                        add_memory_note_remote(new_note, agent_key or "general")
                        st.success("Saved note.")
                    except Exception as e:
                        st.error(e)
                    st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

elif menu == "Monitor":
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("<div class='h1'>Health & Status</div>", unsafe_allow_html=True)
    a,b,c = st.columns(3)
    try: core_ok = _request("GET", f"{API_BASE}/health", timeout=4).ok
    except: core_ok = False
    try: rag_ok = _request("GET", f"{RAG_BASE}/rag/health", timeout=4).ok
    except: rag_ok = False
    try:
        tags = _request("GET", "http://127.0.0.1:11434/api/tags", timeout=4)
        ollama_ok = tags.ok and bool(tags.json().get("models",[]))
    except: ollama_ok = False
    a.metric("Core API", "OK" if core_ok else "DOWN")
    b.metric("RAG", "OK" if rag_ok else "DOWN")
    c.metric("Ollama", "OK" if ollama_ok else "None")

    st.markdown("---")
    st.subheader("Data Refreshers")
    caches = fetch_cache_status()
    if caches:
        for name, meta in caches.items():
            ts = meta.get("updated_at")
            badge = freshness_badge(ts, meta.get("interval") or 300)
            stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "—"
            st.markdown(f"**{name.title()}** {badge}", unsafe_allow_html=True)
            st.caption(f"Last update: {stamp} • Interval: {meta.get('interval')}s")
            if meta.get("error"):
                err_stamp = meta.get("error_at")
                human = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(err_stamp)) if err_stamp else "recent"
                st.warning(f"{meta['error']} (since {human})")
            st.divider()
    else:
        st.caption("No cache status available.")

    st.markdown("---")
    st.subheader("Usage Metrics")
    metric_rows = []
    totals = {"messages":0,"sent":0,"recv":0}
    for agent, data in st.session_state["metrics"].items():
        metric_rows.append({
            "Agent": agent,
            "Messages": data["messages"],
            "Tokens sent": data["sent_tokens"],
            "Tokens recv": data["recv_tokens"],
        })
        totals["messages"] += data["messages"]
        totals["sent"] += data["sent_tokens"]
        totals["recv"] += data["recv_tokens"]
    st.dataframe(pd.DataFrame(metric_rows), hide_index=True, use_container_width=True)
    st.caption(f"Total messages: {totals['messages']} • Tokens sent {totals['sent']:,} • Tokens recv {totals['recv']:,}")

    st.markdown("---")
    st.subheader("Smoke & E2E Tests")
    doc_col, e2e_col = st.columns(2)

    with doc_col:
        st.markdown("**Docs Upload Smoke Test**")
        if st.button("Run Docs Smoke Test", key="btn_docs_smoke"):
            with st.spinner("Running docs smoke test…"):
                _run_test_command(
                    "docs_smoke",
                    ["python3", "tests/test_docs_upload.py"],
                    timeout=180,
                    env={"RAG_BASE_URL": RAG_BASE},
                )
            st.rerun()
        _render_test_status("docs_smoke", "Docs Smoke Test")

    with e2e_col:
        st.markdown("**Kenzo E2E Test Suite**")
        if st.button("Run Kenzo E2E", key="btn_e2e"):
            with st.spinner("Running kenzo_e2e_test.sh…"):
                _run_test_command(
                    "kenzo_e2e",
                    ["/bin/zsh", "kenzo_e2e_test.sh"],
                    timeout=480,
                )
            st.rerun()
        _render_test_status("kenzo_e2e", "Kenzo E2E Test")

    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)
