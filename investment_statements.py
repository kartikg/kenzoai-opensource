import os, time, uuid, sqlite3, tempfile, io, hashlib, re
from typing import List, Dict, Optional

from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from chromadb.utils import embedding_functions
from pypdf import PdfReader
import pandas as pd

from chroma_helper import persistent_client
from kenzo_config import get_base_dir, get_chroma_dir, get_db_path

STATEMENTS_DIR = os.path.join(get_base_dir(), "portfolio", "statements")
os.makedirs(STATEMENTS_DIR, exist_ok=True)

DB_PATH = get_db_path()


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)


SYMBOL_COLS = ["symbol", "ticker", "security", "fund"]
QTY_COLS = ["quantity", "qty", "shares", "units"]
COST_COLS = ["avg cost", "cost basis", "cost" , "average cost"]
VALUE_COLS = ["market value", "mkt val", "value", "current value"]
PRICE_COLS = ["price", "last price", "current price", "close"]


class LocalHashEmbeddingFunction(embedding_functions.EmbeddingFunction):
    def __init__(self, dim: int = 128):
        self.dim = dim

    def __call__(self, inputs: List[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in inputs:
            vec = [0.0] * self.dim
            tokens = text.split()
            for token in tokens:
                h = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
                idx = h % self.dim
                vec[idx] += 1.0
            if tokens:
                scale = 1.0 / len(tokens)
                vec = [v * scale for v in vec]
            vectors.append(vec)
        return vectors


def _embedding_or_default():
    return LocalHashEmbeddingFunction()


def _chunk_text(text: str, size: int = 800, overlap: int = 120) -> List[str]:
    words = text.split()
    if not words:
        return []
    chunks = []
    i = 0
    while i < len(words):
        chunk = words[i:i+size]
        chunks.append(" ".join(chunk))
        i += max(1, size - overlap)
    return chunks


def _read_pdf_bytes(data: bytes) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(data)
    tmp.close()
    try:
        reader = PdfReader(tmp.name)
        parts = []
        for page in reader.pages:
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                parts.append("")
        return "\n".join(parts)
    finally:
        os.unlink(tmp.name)


class InvestmentKnowledge:
    def __init__(self):
        self.client = persistent_client(path=get_chroma_dir())
        self.embedder = _embedding_or_default()
        self.collection = self.client.get_or_create_collection(
            "investment_statements",
            embedding_function=self.embedder
        )

    def _insert_record(self, filename: str, stored_path: str) -> Dict:
        ts = int(time.time())
        with _connect() as con:
            cur = con.cursor()
            cur.execute(
                "INSERT INTO investment_statements(filename, stored_path, uploaded_at) VALUES(?,?,?)",
                (filename, stored_path, ts)
            )
            con.commit()
            return {"id": cur.lastrowid, "uploaded_at": ts}

    def list_records(self) -> List[Dict]:
        with _connect() as con:
            cur = con.cursor()
            cur.execute("SELECT id, filename, stored_path, uploaded_at FROM investment_statements ORDER BY uploaded_at DESC")
            rows = cur.fetchall()
        return [
            {"id": r[0], "filename": r[1], "stored_path": r[2], "uploaded_at": r[3]}
            for r in rows
        ]

    def delete_record(self, statement_id: int) -> bool:
        with _connect() as con:
            cur = con.cursor()
            cur.execute("SELECT stored_path FROM investment_statements WHERE id=?", (statement_id,))
            row = cur.fetchone()
            if not row:
                return False
            stored_path = row[0]
            cur.execute("DELETE FROM investment_statements WHERE id=?", (statement_id,))
            con.commit()
        try:
            if stored_path and os.path.exists(stored_path):
                os.remove(stored_path)
        except Exception:
            pass
        try:
            self.collection.delete(where={"statement_id": str(statement_id)})
        except Exception:
            pass
        _delete_positions(statement_id)
        return True

    def ingest_file(self, filename: str, data: bytes) -> Dict:
        ext = filename.lower().rsplit('.', 1)[-1] if '.' in filename else ''
        if ext not in {"pdf", "csv"}:
            raise ValueError("Only PDF and CSV files are supported.")
        stored_name = f"{int(time.time())}_{uuid.uuid4().hex}_{filename}"
        stored_path = os.path.join(STATEMENTS_DIR, stored_name)
        with open(stored_path, "wb") as f:
            f.write(data)

        if ext == "pdf":
            text = _read_pdf_bytes(data)
        else:
            text = data.decode("utf-8", errors="ignore")

        text = text.strip()
        if not text:
            os.remove(stored_path)
            raise ValueError("No text content extracted from the file.")

        rec = self._insert_record(filename, stored_path)
        statement_id = rec["id"]
        chunks = _chunk_text(text)
        if chunks:
            ids = [f"{statement_id}-{uuid.uuid4()}" for _ in chunks]
            metas = [{"statement_id": str(statement_id), "filename": filename}] * len(chunks)
            try:
                self.collection.add(ids=ids, documents=chunks, metadatas=metas)
            except Exception:
                pass
        if ext == "csv":
            positions = _extract_positions_from_csv(text)
            if positions:
                _replace_positions(statement_id, positions)
        return {"id": statement_id, "filename": filename, "uploaded_at": rec["uploaded_at"]}

    def context_for(self, query: str, k: int = 4) -> str:
        try:
            res = self.collection.query(query_texts=[query], n_results=max(1, min(k, 8)))
        except Exception:
            return ""
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        snippets = []
        for doc, meta in zip(docs, metas):
            if not doc:
                continue
            label = meta.get("filename") if isinstance(meta, dict) else None
            label = label or "Statement"
            snippets.append(f"From {label}: {doc[:800]}")
        return "\n".join(snippets[:k])


_store = InvestmentKnowledge()


def save_statement(filename: str, data: bytes) -> Dict:
    return _store.ingest_file(filename, data)


def list_statements() -> List[Dict]:
    return _store.list_records()


def delete_statement(statement_id: int) -> bool:
    return _store.delete_record(statement_id)


def investment_context(query: str, k: int = 4) -> str:
    return _store.context_for(query, k=k)


def latest_positions() -> List[Dict[str, Optional[float]]]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("SELECT id, filename, stored_path FROM investment_statements ORDER BY uploaded_at DESC")
        statements = cur.fetchall()
    for statement_id, fname, path in statements:
        rows = _fetch_positions(statement_id)
        if rows:
            return _rows_to_positions(rows)
        if fname and fname.lower().endswith(".csv"):
            _reparse_statement(statement_id, path)
            rows = _fetch_positions(statement_id)
            if rows:
                return _rows_to_positions(rows)
    positions = []
    return positions


def portfolio_snapshot() -> Optional[Dict[str, Dict]]:
    positions = latest_positions()
    if not positions:
        return None
    total = sum(p.get("market_value") or 0 for p in positions)
    allocations = {}
    if total > 0:
        for p in positions:
            val = p.get("market_value") or 0
            allocations[p["symbol"]] = round(val / total * 100, 2) if val else 0
    summary = {
        "portfolio_value": round(total, 2),
        "allocations_pct": allocations,
        "signals": []
    }
    return {"positions": positions, "summary": summary}


def _delete_positions(statement_id: int) -> None:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM investment_positions WHERE statement_id=?", (statement_id,))
        con.commit()


def _replace_positions(statement_id: int, positions: List[Dict[str, Optional[float]]]) -> None:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM investment_positions WHERE statement_id=?", (statement_id,))
        rows = [
            (
                statement_id,
                p["symbol"],
                p.get("quantity"),
                p.get("avg_cost"),
                p.get("market_value"),
                p.get("currency", "USD")
            )
            for p in positions
        ]
        if rows:
            cur.executemany(
                "INSERT INTO investment_positions(statement_id, symbol, quantity, avg_cost, market_value, currency) VALUES(?,?,?,?,?,?)",
                rows
            )
        con.commit()


def _reparse_statement(statement_id: int, stored_path: Optional[str]) -> None:
    if not stored_path or not os.path.exists(stored_path):
        return
    try:
        with open(stored_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except Exception:
        return
    positions = _extract_positions_from_csv(text)
    if positions:
        _replace_positions(statement_id, positions)


def _fetch_positions(statement_id: int) -> List[tuple]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute(
            "SELECT symbol, quantity, avg_cost, market_value, currency FROM investment_positions WHERE statement_id=?",
            (statement_id,)
        )
        return cur.fetchall()


def _rows_to_positions(rows: List[tuple]) -> List[Dict[str, Optional[float]]]:
    result = []
    for sym, qty, avg, val, currency in rows:
        result.append({
            "symbol": sym,
            "quantity": qty,
            "avg_cost": avg,
            "market_value": val,
            "currency": currency or "USD"
        })
    return result


def _trim_to_header(text: str) -> Optional[str]:
    lines = text.splitlines()
    header_idx = None
    for i, line in enumerate(lines):
        low = line.lower()
        if "symbol" in low and ("qty" in low or "quantity" in low):
            header_idx = i
            break
    if header_idx is None:
        return text if text.strip() else None
    trimmed = "\n".join(lines[header_idx:])
    return trimmed if trimmed.strip() else None


def _normalize_col(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", " ", name.lower())
    return " ".join(base.split())


def _extract_positions_from_csv(text: str) -> List[Dict[str, Optional[float]]]:
    cleaned = _trim_to_header(text)
    if not cleaned:
        return []
    try:
        df = pd.read_csv(io.StringIO(cleaned))
    except Exception:
        return []
    if df.empty:
        return []
    col_map = {_normalize_col(col): col for col in df.columns}

    def _match(candidates: List[str]) -> Optional[str]:
        cand_norm = [_normalize_col(c) for c in candidates]
        for norm_name, original in col_map.items():
            for cand in cand_norm:
                if cand and cand in norm_name:
                    return original
        return None

    sym_col = _match(SYMBOL_COLS)
    qty_col = _match(QTY_COLS)
    if not sym_col or not qty_col:
        return []
    cost_col = _match(COST_COLS)
    val_col = _match(VALUE_COLS)
    price_col = _match(PRICE_COLS)

    positions: List[Dict[str, Optional[float]]] = []
    for _, row in df.iterrows():
        symbol = str(row[sym_col]).strip()
        if not symbol:
            continue
        qty = _to_float(row[qty_col]) or 0
        if not qty:
            continue
        avg_cost = _to_float(row[cost_col]) if cost_col else None
        market_value = _to_float(row[val_col]) if val_col else None
        if market_value is None and price_col:
            price = _to_float(row[price_col])
            if price is not None:
                market_value = price * qty
        positions.append({
            "symbol": symbol.upper(),
            "quantity": round(qty, 6),
            "avg_cost": avg_cost,
            "market_value": market_value,
            "currency": "USD"
        })
    return positions


def _to_float(value: Optional[object]) -> Optional[float]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        s = str(value).strip().replace("$", "").replace(",", "")
        if not s:
            return None
        return float(s)
    except Exception:
        return None
