import os, json, sqlite3, time
from typing import List, Dict, Any, Optional

APP_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(APP_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "kenzoai.db")
MEMORY_JSON = os.path.join(DATA_DIR, "memory.json")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent TEXT NOT NULL,
  title TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL,
  ts INTEGER NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
"""

def _conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def ensure_db():
    with _conn() as con:
        con.executescript(SCHEMA_SQL)

def list_conversations(agent: str) -> List[Dict[str, Any]]:
    ensure_db()
    with _conn() as con:
        cur = con.execute(
            "SELECT id, title, created_at FROM conversations WHERE agent=? ORDER BY created_at DESC",
            (agent,))
        return [dict(row) for row in cur.fetchall()]

def create_conversation(agent: str, title: Optional[str] = None) -> int:
    ensure_db()
    title = title or f"{agent} chat {time.strftime('%Y-%m-%d %H:%M')}"
    now = int(time.time())
    with _conn() as con:
        cur = con.execute(
            "INSERT INTO conversations(agent, title, created_at) VALUES(?,?,?)",
            (agent, title, now))
        return cur.lastrowid

def delete_conversation(conv_id: int) -> None:
    ensure_db()
    with _conn() as con:
        con.execute("DELETE FROM messages WHERE conversation_id=?", (conv_id,))
        con.execute("DELETE FROM conversations WHERE id=?", (conv_id,))

def get_messages(conv_id: int) -> List[Dict[str, Any]]:
    ensure_db()
    with _conn() as con:
        cur = con.execute(
            "SELECT id, ts, role, content FROM messages WHERE conversation_id=? ORDER BY id ASC",
            (conv_id,))
        return [dict(row) for row in cur.fetchall()]

def add_message(conv_id: int, role: str, content: str) -> int:
    ensure_db()
    ts = int(time.time())
    with _conn() as con:
        cur = con.execute(
            "INSERT INTO messages(conversation_id, ts, role, content) VALUES(?,?,?,?)",
            (conv_id, ts, role, content))
        return cur.lastrowid

def load_memory() -> Dict[str, Any]:
    if not os.path.exists(MEMORY_JSON):
        return {"profile": {}, "notes": []}
    try:
        with open(MEMORY_JSON, "r") as f:
            return json.load(f)
    except Exception:
        return {"profile": {}, "notes": []}

def save_memory(mem: Dict[str, Any]) -> None:
    tmp = MEMORY_JSON + ".tmp"
    with open(tmp, "w") as f:
        json.dump(mem, f, indent=2)
    os.replace(tmp, MEMORY_JSON)

def upsert_memory_note(text: str) -> Dict[str, Any]:
    m = load_memory()
    notes = m.get("notes", [])
    notes.append({"ts": int(time.time()), "text": text})
    m["notes"] = notes
    save_memory(m)
    return m