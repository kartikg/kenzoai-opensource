import os, json, time, uuid, feedparser, requests
from typing import List, Dict, Any
DATA_DIR=os.path.join(os.path.dirname(__file__),'..','data','cars')
os.makedirs(DATA_DIR, exist_ok=True)
FEEDS=['https://www.caranddriver.com/rss/all.xml/','https://www.motortrend.com/feed/','https://www.autoblog.com/rss.xml']

def _ollama_summarize(text: str, model: str = 'llama3.1:8b'):
    try:
        r=requests.post('http://localhost:11434/api/generate', json={'model':model,'prompt':f'Summarize succinctly for a car enthusiast who likes Porsche and supercars:\n\n{text}','stream':False}, timeout=120)
        if r.ok: return r.json().get('response','').strip()
        return f'Ollama error: {r.status_code}'
    except Exception as e: return f'Ollama unreachable: {e}'

def refresh_digest(max_items: int = 12) -> Dict[str,Any]:
    items=[]
    for url in FEEDS:
        try:
            feed=feedparser.parse(url)
            for e in feed.entries[:6]:
                title=getattr(e,'title',''); link=getattr(e,'link',''); summary=getattr(e,'summary','') or getattr(e,'description','')
                items.append({'title':title,'link':link,'summary':summary})
        except Exception: continue
    items=items[:max_items]
    joined='\n\n'.join(f"{it['title']}\n{it['summary']}" for it in items)
    overview=_ollama_summarize(joined)
    digest={'id':str(uuid.uuid4())[:8],'ts':int(time.time()),'overview':overview,'items':items}
    path = os.path.join(DATA_DIR, f"digest_{digest['id']}.json")
    with open(path,'w') as f: json.dump(digest,f,indent=2)
    with open(os.path.join(DATA_DIR,'latest.json'),'w') as f: json.dump(digest,f,indent=2)
    return digest

def latest_digest() -> Dict[str,Any]:
    path=os.path.join(DATA_DIR,'latest.json')
    if os.path.exists(path):
        with open(path,'r') as f: return json.load(f)
    return {'overview':'No digest yet. Click Refresh to fetch.','items':[]}
