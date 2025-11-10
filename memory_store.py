import sqlite3, time
from typing import List, Dict, Any, Optional

from kenzo_config import get_db_path

DB_PATH = get_db_path()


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
            FOREIGN KEY(chat_id) REFERENCES conversations(id)
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS memory(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT,
            value TEXT,
            created_at INTEGER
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

def add_message(chat_id: int, role: str, content: str) -> int:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("INSERT INTO messages(chat_id, role, content, created_at) VALUES(?,?,?,?)",
                    (chat_id, role, content, int(time.time())))
        con.commit()
        return cur.lastrowid

def get_messages(chat_id: int, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    with _connect() as con:
        cur = con.cursor()
        query = "SELECT role, content, created_at FROM messages WHERE chat_id=? ORDER BY id ASC"
        params: List[Any] = [chat_id]
        if isinstance(limit, int) and limit > 0:
            query = "SELECT role, content, created_at FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?"
            params.append(limit)
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
    if isinstance(limit, int) and limit > 0:
        rows.reverse()
    return [{"role": r[0], "content": r[1], "created_at": r[2]} for r in rows]

def load_memory(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    with _connect() as con:
        cur = con.cursor()
        query = "SELECT id, key, value, created_at FROM memory ORDER BY id DESC"
        params: List[Any] = []
        if isinstance(limit, int) and limit > 0:
            query += " LIMIT ?"
            params.append(limit)
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
    return [{"id": r[0], "key": r[1], "value": r[2], "created_at": r[3]} for r in rows]

def upsert_memory_note(text: str) -> Dict[str, Any]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("INSERT INTO memory(key, value, created_at) VALUES(?,?,?)",
                    ("note", text, int(time.time())))
        con.commit()
        return {"ok": True}
