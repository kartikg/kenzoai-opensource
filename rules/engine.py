from typing import List, Dict, Any, Tuple
import yaml, os
from collections import defaultdict
CONFIG_PATH=os.path.join(os.path.dirname(__file__),'..','config.yaml')
MAP_PATH=os.path.join(os.path.dirname(__file__),'..','mapping.yaml')
ALLOWED={'us_equity','intl_equity','bonds','cash','alts'}

def load_config()->Dict[str,Any]:
    return yaml.safe_load(open(CONFIG_PATH,'r'))

def load_mapping()->Dict[str,str]:
    if not os.path.exists(MAP_PATH): return {}
    data=yaml.safe_load(open(MAP_PATH))
    return data.get('mapping',{}) or {}

def classify(symbol:str,mapping:Dict[str,str])->str:
    return mapping.get((symbol or '').upper(),'us_equity')

def compute_allocations(positions:List[Dict[str,Any]],mapping:Dict[str,str])->Tuple[Dict[str,float],float]:
    total=sum(max(0.0,p.get('market_value') or 0.0) for p in positions)
    buckets=defaultdict(float)
    for p in positions:
        mv=max(0.0,p.get('market_value') or 0.0)
        cls=classify(p.get('symbol'),mapping)
        if cls not in ALLOWED: cls='us_equity'
        buckets[cls]+=mv
    alloc={k:(v/total*100 if total>0 else 0.0) for k,v in buckets.items()}
    for k in ALLOWED: alloc.setdefault(k,0.0)
    return alloc,total

def drift_signals(alloc,targets,total):
    sigs=[]
    for k,tgt in targets.items():
        cur=alloc.get(k,0.0)
        if abs(cur-tgt)>=2.0:
            desired=tgt/100.0*total; current=cur/100.0*total; delta=desired-current
            action='BUY' if delta>0 else 'SELL'
            sigs.append({'type':'drift','asset_class':k,'current_pct':round(cur,2),'target_pct':tgt,'suggested_action':action,'suggested_amount_usd':round(abs(delta),2),'note':'Move toward target allocation (±2% tolerance).'})
    return sigs

def concentration_signals(positions,total,cap_pct):
    sigs=[]
    for p in positions:
        mv=max(0.0,p.get('market_value') or 0.0)
        if total<=0: continue
        pct=mv/total*100
        if pct>cap_pct:
            sigs.append({'type':'concentration','symbol':p.get('symbol'),'pct_of_portfolio':round(pct,2),'cap_pct':cap_pct,'suggested_action':'TRIM','suggested_amount_usd':round(mv-(cap_pct/100.0*total),2),'note':'Reduce single-name concentration.'})
    return sigs

def tlh_signals(positions,min_loss_pct,enabled,pairs):
    if not enabled: return []
    sigs=[]
    for p in positions:
        mv=float(p.get('market_value') or 0.0); cb=float(p.get('cost_basis') or 0.0); sym=(p.get('symbol') or '').upper()
        if mv<=0 or cb<=0: continue
        loss_pct=(mv-cb)/cb*100
        if loss_pct<=-abs(min_loss_pct):
            sigs.append({'type':'tlh','symbol':sym,'loss_pct':round(loss_pct,2),'unrealized_loss_usd':round(cb-mv,2),'rotate_to':pairs.get(sym),'note':'Harvest loss; avoid wash sale (30 days).'})
    return sigs

def daily_signals(positions):
    cfg=load_config(); mapping=load_mapping(); alloc,total=compute_allocations(positions,mapping)
    return {'asof':'today','portfolio_value':round(total,2),'allocations_pct':{k:round(v,2) for k,v in alloc.items()},'signals':drift_signals(alloc,cfg.get('targets',{}),total)+concentration_signals(positions,total,cfg.get('limits',{}).get('max_single_name_pct',20))+tlh_signals(positions,cfg.get('tax',{}).get('min_unrealized_loss_pct',5),cfg.get('tax',{}).get('tlh_enabled',True),cfg.get('tax',{}).get('preferred_pairs',{}) )}
