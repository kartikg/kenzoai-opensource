import os, time, uuid, sqlite3, tempfile, io, hashlib, re, yaml
from typing import List, Dict, Optional, Tuple

from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from chromadb.utils import embedding_functions
from pypdf import PdfReader
import pandas as pd
import yfinance as yf

from chroma_helper import persistent_client
from kenzo_config import get_base_dir, get_chroma_dir, get_db_path

STATEMENTS_DIR = os.path.join(get_base_dir(), "portfolio", "statements")
os.makedirs(STATEMENTS_DIR, exist_ok=True)

DB_PATH = get_db_path()
PROFILES_PATH = os.path.join(get_base_dir(), "statement_profiles.yaml")
SYMBOL_ALIASES: Dict[str, str] = {}


def _load_profiles() -> List[Dict[str, List[str]]]:
    if not os.path.exists(PROFILES_PATH):
        return []
    try:
        with open(PROFILES_PATH, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
            profiles = data.get("profiles") or {}
            normalized = []
            for name, fields in profiles.items():
                normalized.append({
                    "name": name,
                    **{field: [s.strip().lower() for s in names] for field, names in (fields or {}).items()}
                })
            return normalized
    except Exception:
        return []


def _load_aliases() -> Dict[str, str]:
    if not os.path.exists(PROFILES_PATH):
        return {}
    try:
        with open(PROFILES_PATH, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
            aliases = data.get("aliases") or {}
            return {str(k).strip().upper(): str(v).strip().upper() for k, v in aliases.items() if k and v}
    except Exception:
        return {}


SYMBOL_ALIASES = _load_aliases()


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)


SYMBOL_COLS = ["symbol", "ticker", "security", "fund"]
QTY_COLS = ["quantity", "qty", "shares", "units"]
COST_COLS = ["avg cost", "cost basis", "cost", "average cost"]
VALUE_COLS = ["market value", "mkt val", "value", "current value"]
PRICE_COLS = ["price", "last price", "current price", "close"]
DEFAULT_ACCOUNT = "Investment"
ALT_ACCOUNT = "Retirement"
_PRICE_CACHE: Dict[str, Tuple[float, float]] = {}
_PRICE_TTL = 60 * 60  # 1 hour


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


def normalize_account_type(value: Optional[str]) -> str:
    if not value:
        return DEFAULT_ACCOUNT
    clean = value.strip().title()
    if not clean:
        return DEFAULT_ACCOUNT
    if clean.lower().startswith("retire"):
        return ALT_ACCOUNT
    return clean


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

    def _insert_record(self, filename: str, stored_path: str, account_type: str) -> Dict:
        ts = int(time.time())
        with _connect() as con:
            cur = con.cursor()
            cur.execute(
                "INSERT INTO investment_statements(filename, stored_path, uploaded_at, account_type) VALUES(?,?,?,?)",
                (filename, stored_path, ts, account_type)
            )
            con.commit()
            return {"id": cur.lastrowid, "uploaded_at": ts}

    def list_records(self) -> List[Dict]:
        with _connect() as con:
            cur = con.cursor()
            cur.execute("SELECT id, filename, stored_path, uploaded_at, account_type FROM investment_statements ORDER BY uploaded_at DESC")
            rows = cur.fetchall()
        return [
            {"id": r[0], "filename": r[1], "stored_path": r[2], "uploaded_at": r[3], "account_type": r[4] or DEFAULT_ACCOUNT}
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

    def ingest_file(self, filename: str, data: bytes, account_type: Optional[str] = None) -> Dict:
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

        parsed_positions = None
        if ext == "csv":
            parsed_positions = _extract_positions_from_csv(text)
            if not parsed_positions:
                try:
                    os.remove(stored_path)
                except Exception:
                    pass
                raise ValueError("Could not parse holdings from CSV. Ensure headers include Symbol and Quantity.")

        acct = normalize_account_type(account_type)
        rec = self._insert_record(filename, stored_path, acct)
        statement_id = rec["id"]
        chunks = _chunk_text(text)
        if chunks:
            ids = [f"{statement_id}-{uuid.uuid4()}" for _ in chunks]
            metas = [{"statement_id": str(statement_id), "filename": filename}] * len(chunks)
            try:
                self.collection.add(ids=ids, documents=chunks, metadatas=metas)
            except Exception:
                pass
        if parsed_positions:
            _replace_positions(statement_id, parsed_positions)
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


def save_statement(filename: str, data: bytes, account_type: Optional[str] = None) -> Dict:
    return _store.ingest_file(filename, data, account_type)


def list_statements() -> List[Dict]:
    return _store.list_records()


def delete_statement(statement_id: int) -> bool:
    return _store.delete_record(statement_id)


def update_statement_account(statement_id: int, account_type: str) -> bool:
    acct = normalize_account_type(account_type)
    with _connect() as con:
        cur = con.cursor()
        cur.execute("UPDATE investment_statements SET account_type=? WHERE id=?", (acct, statement_id))
        updated = cur.rowcount
        con.commit()
    return updated > 0


def investment_context(query: str, k: int = 4) -> str:
    return _store.context_for(query, k=k)


def latest_positions(account_type: Optional[str] = None) -> List[Dict[str, Optional[float]]]:
    acct = None if account_type is None else normalize_account_type(account_type)
    statements = _list_statements_by_account(acct)
    combined: Dict[str, Dict[str, Optional[float]]] = {}
    for statement_id, fname, path in statements:
        rows = _statement_rows(statement_id, fname, path)
        for sym, qty, avg, val, cost, currency in rows:
            if not sym:
                continue
            symbol = sym.upper()
            entry = combined.setdefault(symbol, {
                "symbol": symbol,
                "quantity": 0.0,
                "cost_basis": 0.0,
                "avg_cost": avg,
                "market_value": 0.0,
                "currency": currency or "USD",
            })
            quantity = qty or 0.0
            entry["quantity"] = (entry.get("quantity") or 0.0) + quantity
            basis = cost if cost is not None else (quantity * avg if avg is not None else None)
            if basis is not None:
                entry["cost_basis"] = (entry.get("cost_basis") or 0.0) + basis
            if val is not None:
                entry["market_value"] = (entry.get("market_value") or 0.0) + val
    positions = list(combined.values())
    for p in positions:
        qty = p.get("quantity") or 0.0
        cost = p.get("cost_basis")
        if qty and cost:
            p["avg_cost"] = round(cost / qty, 4)
    _apply_market_prices(positions)
    _attach_cost_metrics(positions)
    return positions


def portfolio_snapshot(account_type: Optional[str] = None) -> Optional[Dict[str, Dict]]:
    positions = latest_positions(account_type)
    if not positions:
        return None
    summary = _summarize_positions(positions)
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
                p.get("cost_basis"),
                p.get("currency", "USD")
            )
            for p in positions
        ]
        if rows:
            cur.executemany(
                "INSERT INTO investment_positions(statement_id, symbol, quantity, avg_cost, market_value, cost_basis, currency) VALUES(?,?,?,?,?,?,?)",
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
            "SELECT symbol, quantity, avg_cost, market_value, cost_basis, currency FROM investment_positions WHERE statement_id=?",
            (statement_id,)
        )
        return cur.fetchall()


def _rows_to_positions(rows: List[tuple]) -> List[Dict[str, Optional[float]]]:
    result = []
    for sym, qty, avg, val, cost, currency in rows:
        result.append({
            "symbol": sym,
            "quantity": qty,
            "avg_cost": avg,
            "market_value": val,
            "cost_basis": cost,
            "currency": currency or "USD"
        })
    return result


def list_account_types() -> List[str]:
    with _connect() as con:
        cur = con.cursor()
        cur.execute("SELECT DISTINCT account_type FROM investment_statements ORDER BY account_type ASC")
        rows = cur.fetchall()
    accounts = [normalize_account_type(row[0]) for row in rows if row and row[0]]
    dedup: List[str] = []
    for acct in accounts:
        if acct not in dedup:
            dedup.append(acct)
    if DEFAULT_ACCOUNT not in dedup:
        dedup.insert(0, DEFAULT_ACCOUNT)
    if ALT_ACCOUNT not in dedup:
        dedup.append(ALT_ACCOUNT)
    return dedup


def _list_statements_by_account(account_type: Optional[str]) -> List[tuple]:
    with _connect() as con:
        cur = con.cursor()
        if account_type:
            cur.execute(
                "SELECT id, filename, stored_path FROM investment_statements WHERE account_type=? ORDER BY uploaded_at DESC",
                (account_type,)
            )
        else:
            cur.execute("SELECT id, filename, stored_path FROM investment_statements ORDER BY uploaded_at DESC")
        return cur.fetchall()


def _statement_rows(statement_id: int, filename: Optional[str], stored_path: Optional[str]) -> List[tuple]:
    if filename and filename.lower().endswith(".csv"):
        _reparse_statement(statement_id, stored_path)
    rows = _fetch_positions(statement_id)
    return rows


def _apply_market_prices(positions: List[Dict[str, Optional[float]]]) -> None:
    symbols = [p.get("symbol") for p in positions if p.get("symbol")]
    prices = _fetch_live_prices(symbols)
    for p in positions:
        sym = p.get("symbol")
        qty = p.get("quantity") or 0
        price = prices.get(sym.upper()) if sym else None
        if price is not None and qty:
            p["market_value"] = round(price * qty, 2)
            p["last_price"] = round(price, 4)


def _attach_cost_metrics(positions: List[Dict[str, Optional[float]]]) -> None:
    for p in positions:
        qty = p.get("quantity") or 0
        avg = p.get("avg_cost")
        cost_basis = p.get("cost_basis")
        if cost_basis is None and avg is not None:
            cost_basis = qty * avg
        if cost_basis is not None:
            cost_basis = round(cost_basis, 2)
            p["cost_basis"] = cost_basis
        value = p.get("market_value")
        if value is not None and cost_basis not in (None, 0):
            gain = value - cost_basis
            p["unrealized_gain"] = round(gain, 2)
            p["unrealized_gain_pct"] = round((gain / cost_basis) * 100, 2)


def _summarize_positions(positions: List[Dict[str, Optional[float]]]) -> Dict[str, Optional[float]]:
    total_value = sum(p.get("market_value") or 0 for p in positions)
    total_cost = sum(p.get("cost_basis") or 0 for p in positions if p.get("cost_basis") is not None)
    gain = total_value - total_cost
    gain_pct = (gain / total_cost * 100) if total_cost else None
    allocations_pct: Dict[str, float] = {}
    if total_value:
        for p in positions:
            value = p.get("market_value") or 0
            if value:
                allocations_pct[p["symbol"]] = round(value / total_value * 100, 2)
    return {
        "portfolio_value": round(total_value, 2),
        "cost_basis": round(total_cost, 2),
        "unrealized_gain": round(gain, 2),
        "unrealized_gain_pct": round(gain_pct, 2) if gain_pct is not None else None,
        "allocations_pct": allocations_pct,
        "holdings": len(positions),
    }


def account_value_totals() -> Dict[str, Dict[str, float]]:
    totals: Dict[str, Dict[str, float]] = {}
    for acct in list_account_types():
        positions = latest_positions(acct)
        if not positions:
            continue
        summary = _summarize_positions(positions)
        totals[acct] = {
            "value": summary["portfolio_value"],
            "cost_basis": summary["cost_basis"],
            "unrealized_gain": summary["unrealized_gain"],
            "unrealized_gain_pct": summary["unrealized_gain_pct"] or 0.0,
            "holdings": summary["holdings"],
        }
    return totals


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


def _profile_column_map(col_map: Dict[str, str]) -> Optional[Dict[str, str]]:
    profiles = _load_profiles()
    if not profiles:
        return None
    best_profile = None
    best_score = 0
    for profile in profiles:
        score = 0
        for values in profile.values():
            if isinstance(values, list):
                score += sum(1 for v in values if v in col_map)
        if score > best_score:
            best_score = score
            best_profile = profile
    if not best_profile or best_score == 0:
        return None
    resolved: Dict[str, str] = {}
    for field, names in best_profile.items():
        if field == "name" or not isinstance(names, list):
            continue
        for candidate in names:
            if candidate in col_map:
                resolved[candidate] = col_map[candidate]
                break
    return resolved or None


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
    profile_lookup = _profile_column_map(col_map)

    def _match(candidates: List[str]) -> Optional[str]:
        if profile_lookup:
            for cand in candidates:
                norm = _normalize_col(cand)
                if norm in profile_lookup:
                    return profile_lookup[norm]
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
        raw_symbol = str(row[sym_col]).strip()
        symbol = _normalize_symbol_value(raw_symbol)
        if not symbol:
            continue
        qty = _to_float(row[qty_col]) or 0
        if not qty:
            continue
        cost_total = _to_float(row[cost_col]) if cost_col else None
        avg_cost = None
        if cost_total is not None and qty:
            avg_cost = cost_total / qty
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
            "cost_basis": cost_total,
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


def _fetch_live_prices(symbols: List[str]) -> Dict[str, float]:
    if os.getenv("KENZO_SKIP_YFINANCE"):
        return {}
    unique = {sym.upper() for sym in symbols if sym}
    now = time.time()
    results: Dict[str, float] = {}
    fetch: List[str] = []
    for sym in unique:
        cached = _PRICE_CACHE.get(sym)
        if cached and now - cached[1] < _PRICE_TTL:
            results[sym] = cached[0]
        else:
            fetch.append(sym)
    if not fetch:
        return results
    try:
        tickers = yf.Tickers(" ".join(fetch))
        for sym in fetch:
            price = None
            ticker = tickers.tickers.get(sym)
            if ticker:
                info = getattr(ticker, "fast_info", None)
                if info:
                    price = info.get("last_price") or info.get("last_close") or info.get("previous_close")
                if price is None:
                    try:
                        hist = ticker.history(period="1d")
                        if not hist.empty:
                            price = float(hist["Close"].iloc[-1])
                    except Exception:
                        price = None
            if price is not None:
                price = float(price)
                _PRICE_CACHE[sym] = (price, now)
                results[sym] = price
    except Exception:
        pass
    return results


def _normalize_symbol_value(symbol: str) -> Optional[str]:
    sym = symbol.strip().upper()
    if not sym:
        return None
    if sym in {"NAN", "NA", "NONE"}:
        return None
    alias = SYMBOL_ALIASES.get(sym)
    if alias:
        return alias
    if re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", sym):
        return sym
    return None
