from typing import List, Dict, Any, Tuple
import pandas as pd
from datetime import datetime
SCHEMAS={'fidelity':{'account':'Account Name','symbol':'Symbol','description':'Description','quantity':'Quantity','price':'Price','market_value':'Current Value','cost_basis':'Cost Basis','unrealized':'Unrealized Gain/Loss'},'schwab':{'account':'Account','symbol':'Symbol','description':'Security Description','quantity':'Quantity','price':'Last Price','market_value':'Market Value','cost_basis':'Cost Basis','unrealized':'Unrealized Gain/Loss'}}

def _normalize_number(x):
    if pd.isna(x): return None
    if isinstance(x,(int,float)): return float(x)
    s=str(x).replace('$','').replace(',','').strip()
    if s.startswith('(') and s.endswith(')'): s='-'+s[1:-1]
    try: return float(s)
    except: return None

def detect_source(df: pd.DataFrame) -> str:
    cols=set(df.columns.str.strip())
    if {'Account Name','Symbol','Description','Quantity','Price','Current Value','Cost Basis','Unrealized Gain/Loss'}.issubset(cols): return 'fidelity'
    if {'Account','Symbol','Security Description','Quantity','Last Price','Market Value','Cost Basis','Unrealized Gain/Loss'}.issubset(cols): return 'schwab'
    if 'Security Description' in cols and 'Last Price' in cols: return 'schwab'
    if 'Current Value' in cols and 'Price' in cols: return 'fidelity'
    return 'unknown'

def parse_csv_auto(file_path: str) -> Tuple[str, List[Dict[str, Any]]]:
    df=pd.read_csv(file_path)
    source=detect_source(df)
    if source=='unknown': raise ValueError('Unknown CSV format')
    cols=SCHEMAS[source]
    rows=[]; asof=datetime.utcnow().strftime('%Y-%m-%d')
    for _,r in df.iterrows():
        row={'source':source,'account':str(r.get(cols['account'],'' )).strip(),'symbol':str(r.get(cols['symbol'],'' )).strip().upper(),'description':str(r.get(cols['description'],'' )).strip(),'quantity':_normalize_number(r.get(cols['quantity'])) or 0.0,'price':_normalize_number(r.get(cols['price'])) or 0.0,'market_value':_normalize_number(r.get(cols['market_value'])) or 0.0,'cost_basis':_normalize_number(r.get(cols['cost_basis'])) or 0.0,'unrealized':_normalize_number(r.get(cols['unrealized'])),'asof':asof}
        if row['unrealized'] is None and row['market_value'] and row['cost_basis']:
            row['unrealized']=row['market_value']-row['cost_basis']
        rows.append(row)
    return source, rows
