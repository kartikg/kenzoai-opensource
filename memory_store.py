import os, sqlite3, time
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.expanduser("~"), "Documents", "KenzoAI", "kenzo.db")

def ensure_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS conversations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL,
            title TEXT,
            created_at INTEGER
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            role TEXT,
            content TEXT,
            created_at INTEGER,
            FOREIGN KEY(chat_id) REFERENCES conversations(id)
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS memory(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT,
            value TEXT,
            created_at INTEGER
        )""")
        con.commit()

def list_conversations(agent: str) -> List[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("SELECT id, agent, title, created_at FROM conversations WHERE agent=? ORDER BY id DESC", (agent,))
        rows = cur.fetchall()
    return [{"id": r[0], "agent": r[1], "title": r[2], "created_at": r[3]} for r in rows]

def create_conversation(agent: str, title: Optional[str] = None) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("INSERT INTO conversations(agent, title, created_at) VALUES(?,?,?)",
                    (agent, title or f"{agent} chat", int(time.time())))
        con.commit()
        return cur.lastrowid

def delete_conversation(chat_id: int) -> None:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
        cur.execute("DELETE FROM conversations WHERE id=?", (chat_id,))
        con.commit()

def add_message(chat_id: int, role: str, content: str) -> int:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("INSERT INTO messages(chat_id, role, content, created_at) VALUES(?,?,?,?)",
                    (chat_id, role, content, int(time.time())))
        con.commit()
        return cur.lastrowid

def get_messages(chat_id: int) -> List[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("SELECT role, content, created_at FROM messages WHERE chat_id=? ORDER BY id ASC", (chat_id,))
        rows = cur.fetchall()
    return [{"role": r[0], "content": r[1], "created_at": r[2]} for r in rows]

def load_memory() -> List[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("SELECT id, key, value, created_at FROM memory ORDER BY id DESC")
        rows = cur.fetchall()
    return [{"id": r[0], "key": r[1], "value": r[2], "created_at": r[3]} for r in rows]

def upsert_memory_note(text: str) -> Dict[str, Any]:
    with sqlite3.connect(DB_PATH) as con:
        cur = con.cursor()
        cur.execute("INSERT INTO memory(key, value, created_at) VALUES(?,?,?)",
                    ("note", text, int(time.time())))
        con.commit()
        return {"ok": True}