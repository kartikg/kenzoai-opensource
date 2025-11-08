import sqlite3, os
from contextlib import contextmanager
from typing import List, Dict, Any
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'portfolios.db')
SCHEMA='''
CREATE TABLE IF NOT EXISTS positions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT, account TEXT, symbol TEXT, description TEXT,
  quantity REAL, price REAL, market_value REAL, cost_basis REAL, unrealized REAL, asof TEXT DEFAULT (DATE('now'))
);
CREATE INDEX IF NOT EXISTS idx_symbol ON positions(symbol);
'''
@contextmanager
def conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c=sqlite3.connect(DB_PATH)
    try: yield c
    finally:
        c.commit(); c.close()

def init_db():
    with conn() as c: c.executescript(SCHEMA)

def clear_positions():
    with conn() as c: c.execute('DELETE FROM positions')

def insert_positions(rows: List[Dict[str, Any]]):
    with conn() as c:
        c.executemany('''INSERT INTO positions (source, account, symbol, description, quantity, price, market_value, cost_basis, unrealized, asof) VALUES (:source,:account,:symbol,:description,:quantity,:price,:market_value,:cost_basis,:unrealized,:asof)''', rows)

def fetch_positions() -> List[Dict[str, Any]]:
    with conn() as c:
        cur=c.execute('SELECT source, account, symbol, description, quantity, price, market_value, cost_basis, unrealized, asof FROM positions')
        cols=[d[0] for d in cur.description]
        return [dict(zip(cols,row)) for row in cur.fetchall()]
