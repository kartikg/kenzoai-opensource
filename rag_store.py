import os
import sqlite3
import time
import uuid
from typing import Dict, List, Optional, Set

from kenzo_config import get_db_path

DB_PATH = get_db_path()


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)


def ensure_tables():
    with _connect() as con:
        cur = con.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS rag_documents(
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            size_bytes INTEGER,
            uploaded_at INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            chunk_count INTEGER NOT NULL DEFAULT 0,
            error TEXT,
            collection TEXT DEFAULT 'general'
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS rag_chunk_hashes(
            hash TEXT PRIMARY KEY,
            doc_id TEXT NOT NULL,
            FOREIGN KEY(doc_id) REFERENCES rag_documents(id)
        )""")
        _ensure_column(con, "rag_documents", "collection", "TEXT DEFAULT 'general'")
        cur.execute("UPDATE rag_documents SET collection='general' WHERE collection IS NULL")
        con.commit()


def _ensure_column(con: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cur = con.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    if column not in {row[1] for row in cur.fetchall()}:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def register_document(filename: str, stored_path: str, size_bytes: int, collection: str = "general") -> str:
    doc_id = str(uuid.uuid4())
    ts = int(time.time())
    with _connect() as con:
        cur = con.cursor()
        cur.execute("""
            INSERT INTO rag_documents(id, filename, stored_path, size_bytes, uploaded_at, status, chunk_count, error, collection)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (doc_id, filename, stored_path, size_bytes, ts, "pending", 0, None, collection))
        con.commit()
    return doc_id


def update_document(doc_id: str, status: Optional[str] = None, chunk_count: Optional[int] = None, error: Optional[str] = None):
    sets = []
    params: List[object] = []
    if status is not None:
        sets.append("status=?")
        params.append(status)
    if chunk_count is not None:
        sets.append("chunk_count=?")
        params.append(chunk_count)
    if error is not None:
        sets.append("error=?")
        params.append(error)
    if not sets:
        return
    params.append(doc_id)
    with _connect() as con:
        cur = con.cursor()
        cur.execute(f"UPDATE rag_documents SET {', '.join(sets)} WHERE id=?", tuple(params))
        con.commit()


def list_documents(collection: Optional[str] = None) -> List[Dict[str, object]]:
    with _connect() as con:
        cur = con.cursor()
        if collection:
            cur.execute("SELECT id, filename, size_bytes, uploaded_at, status, chunk_count, error, collection FROM rag_documents WHERE collection=? ORDER BY uploaded_at DESC", (collection,))
        else:
            cur.execute("SELECT id, filename, size_bytes, uploaded_at, status, chunk_count, error, collection FROM rag_documents ORDER BY uploaded_at DESC")
        rows = cur.fetchall()
    return [
        {
            "id": row[0],
            "filename": row[1],
            "size_bytes": row[2],
            "uploaded_at": row[3],
            "status": row[4],
            "chunk_count": row[5],
            "error": row[6],
            "collection": row[7],
        }
        for row in rows
    ]


def get_document(doc_id: str) -> Optional[Dict[str, object]]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("SELECT id, filename, stored_path, size_bytes, uploaded_at, status, chunk_count, error FROM rag_documents WHERE id=?", (doc_id,))
        row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "filename": row[1],
        "stored_path": row[2],
        "size_bytes": row[3],
        "uploaded_at": row[4],
        "status": row[5],
        "chunk_count": row[6],
        "error": row[7],
    }


def delete_document(doc_id: str) -> Optional[str]:
    doc = get_document(doc_id)
    if not doc:
        return None
    with _connect() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM rag_documents WHERE id=?", (doc_id,))
        cur.execute("DELETE FROM rag_chunk_hashes WHERE doc_id=?", (doc_id,))
        con.commit()
    path = doc.get("stored_path")
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except Exception:
            pass
    return doc_id


def existing_hashes(hashes: List[str]) -> Set[str]:
    if not hashes:
        return set()
    qs = ",".join(["?"] * len(hashes))
    with _connect() as con:
        cur = con.cursor()
        cur.execute(f"SELECT hash FROM rag_chunk_hashes WHERE hash IN ({qs})", tuple(hashes))
        rows = cur.fetchall()
    return {row[0] for row in rows}


def register_hashes(doc_id: str, hashes: List[str]):
    if not hashes:
        return
    data = [(h, doc_id) for h in hashes]
    with _connect() as con:
        cur = con.cursor()
        cur.executemany("INSERT OR IGNORE INTO rag_chunk_hashes(hash, doc_id) VALUES(?,?)", data)
        con.commit()
