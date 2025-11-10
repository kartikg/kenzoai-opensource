import json
import sqlite3, time
from typing import List, Dict, Any, Optional, Tuple

from kenzo_config import get_db_path

DB_PATH = get_db_path()
_DEFAULT_MEMORY_LIMIT = 40
_SUMMARY_LIMIT = 200


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=5000")
    return con


def ensure_db():
    with _connect() as con:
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
            metadata TEXT,
            FOREIGN KEY(chat_id) REFERENCES conversations(id)
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS memory(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT,
            value TEXT,
            created_at INTEGER,
            semantic_id TEXT
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS investment_statements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            uploaded_at INTEGER NOT NULL,
            account_type TEXT NOT NULL DEFAULT 'Investment'
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS investment_positions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            statement_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            quantity REAL,
            avg_cost REAL,
            market_value REAL,
            cost_basis REAL,
            currency TEXT,
            FOREIGN KEY(statement_id) REFERENCES investment_statements(id)
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_positions_statement ON investment_positions(statement_id)")
        _ensure_column(con, "messages", "metadata", "TEXT")
        _ensure_column(con, "memory", "semantic_id", "TEXT")
        _ensure_column(con, "investment_statements", "account_type", "TEXT NOT NULL DEFAULT 'Investment'")
        _ensure_column(con, "investment_positions", "cost_basis", "REAL")
        con.commit()


def _ensure_column(con: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cur = con.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    cols = {row[1] for row in cur.fetchall()}
    if column not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

def list_conversations(agent: str) -> List[Dict[str, Any]]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("SELECT id, agent, title, created_at FROM conversations WHERE agent=? ORDER BY id DESC", (agent,))
        rows = cur.fetchall()
    return [{"id": r[0], "agent": r[1], "title": r[2], "created_at": r[3]} for r in rows]

def create_conversation(agent: str, title: Optional[str] = None) -> int:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("INSERT INTO conversations(agent, title, created_at) VALUES(?,?,?)",
                    (agent, title or f"{agent} chat", int(time.time())))
        con.commit()
        return cur.lastrowid

def delete_conversation(chat_id: int) -> None:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
        cur.execute("DELETE FROM conversations WHERE id=?", (chat_id,))
        con.commit()

def add_message(chat_id: int, role: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> int:
    with _connect() as con:
        cur = con.cursor()
        meta_json = json.dumps(metadata) if metadata else None
        cur.execute("INSERT INTO messages(chat_id, role, content, created_at, metadata) VALUES(?,?,?,?,?)",
                    (chat_id, role, content, int(time.time()), meta_json))
        con.commit()
        return cur.lastrowid

def get_messages(chat_id: int, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    with _connect() as con:
        cur = con.cursor()
        query = "SELECT role, content, created_at, metadata FROM messages WHERE chat_id=? ORDER BY id ASC"
        params: List[Any] = [chat_id]
        if isinstance(limit, int) and limit > 0:
            query = "SELECT role, content, created_at, metadata FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?"
            params.append(limit)
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
    if isinstance(limit, int) and limit > 0:
        rows.reverse()
    parsed: List[Dict[str, Any]] = []
    for role, content, created_at, metadata in rows:
        meta_obj = None
        if metadata:
            try:
                meta_obj = json.loads(metadata)
            except Exception:
                meta_obj = None
        parsed.append({"role": role, "content": content, "created_at": created_at, "metadata": meta_obj})
    return parsed

def load_memory(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    return load_memory_by_agent(None, limit)

def load_memory_by_agent(agent: Optional[str], limit: Optional[int] = None) -> List[Dict[str, Any]]:
    with _connect() as con:
        cur = con.cursor()
        clauses = []
        params: List[Any] = []
        query = "SELECT id, key, value, created_at, semantic_id FROM memory"
        if agent:
            clauses.append("key=?")
            params.append(agent.strip())
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC, id DESC"
        if isinstance(limit, int) and limit > 0:
            query += " LIMIT ?"
            params.append(limit)
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
    return [{"id": r[0], "key": r[1], "value": r[2], "created_at": r[3], "semantic_id": r[4]} for r in rows]

def _normalize_agent(agent: Optional[str]) -> str:
    if not agent:
        return "general"
    clean = agent.strip()
    return clean or "general"

def add_memory_note(agent: Optional[str], text: str, semantic_id: Optional[str] = None, limit: int = _DEFAULT_MEMORY_LIMIT) -> Dict[str, Any]:
    key = _normalize_agent(agent)
    ts = int(time.time())
    evicted_ids: List[Tuple[int, Optional[str]]] = []
    with _connect() as con:
        cur = con.cursor()
        cur.execute("INSERT INTO memory(key, value, created_at, semantic_id) VALUES(?,?,?,?)",
                    (key, text, ts, semantic_id))
        note_id = cur.lastrowid
        cur.execute("SELECT id, value, created_at, semantic_id FROM memory WHERE key=? ORDER BY created_at DESC, id DESC", (key,))
        rows = cur.fetchall()
        if len(rows) > limit:
            surplus = rows[limit:]
            summary_text = _summarize_notes([row[1] for row in surplus if row[1]])
            evicted_ids = [(row[0], row[3]) for row in surplus]
            cur.executemany("DELETE FROM memory WHERE id=?", [(row[0],) for row in surplus])
            if summary_text:
                cur.execute("INSERT INTO memory(key, value, created_at, semantic_id) VALUES(?,?,?,?)",
                            (key, f"Summary ({time.strftime('%Y-%m-%d')}): {summary_text}", ts, None))
        con.commit()
    return {
        "id": note_id,
        "key": key,
        "value": text,
        "created_at": ts,
        "semantic_id": semantic_id,
        "evicted": [sid for _, sid in evicted_ids if sid]
    }


def _summarize_notes(chunks: List[str]) -> Optional[str]:
    chunks = [c.strip() for c in chunks if c and c.strip()]
    if not chunks:
        return None
    if len(chunks) <= 3:
        return " | ".join(chunks)
    return " | ".join(chunks[:3]) + f" (+{len(chunks)-3} more)"

def delete_memory_note(note_id: int) -> Optional[str]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("SELECT semantic_id FROM memory WHERE id=?", (note_id,))
        row = cur.fetchone()
        if not row:
            return None
        semantic_id = row[0]
        cur.execute("DELETE FROM memory WHERE id=?", (note_id,))
        con.commit()
    return semantic_id

def upsert_memory_note(text: str, agent: Optional[str] = None) -> Dict[str, Any]:
    add_memory_note(agent, text)
    return {"ok": True}
