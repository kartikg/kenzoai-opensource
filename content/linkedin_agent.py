import os, json, uuid, time, requests
from typing import Dict, Any, List
DATA_DIR=os.path.join(os.path.dirname(__file__),'..','data','linkedin')
os.makedirs(DATA_DIR, exist_ok=True)

def _ollama(prompt: str, model: str = 'llama3.1:8b', system: str = 'You are an expert B2B content marketer for Technical Program Management and AI. Write clear, authoritative LinkedIn posts with a strong hook and practical insights.'):
    try:
        r=requests.post('http://localhost:11434/api/generate', json={'model':model,'prompt':f"{system}\n\n{prompt}",'stream':False}, timeout=120)
        if r.ok: return r.json().get('response','').strip()
        return f"Ollama error: {r.status_code} {r.text[:200]}"
    except Exception as e:
        return f'Ollama unreachable: {e}'

def generate_posts(topic: str, audience: str, tone: str, length: str, count: int) -> List[str]:
    posts=[]
    for i in range(count):
        prompt=f"""Create a LinkedIn post for {audience}.
Topic: {topic}
Tone: {tone}
Length: {length} (short lines, crisp bullets).
Start with a hook, add 3-5 insights, avoid fluff/emojis, end with a question to invite discussion."""
        posts.append(_ollama(prompt))
    return posts

def save_draft(content: str, meta: Dict[str,Any]) -> Dict[str,Any]:
    draft_id=str(uuid.uuid4())[:8]; path=os.path.join(DATA_DIR,f'{draft_id}.json')
    payload={'id':draft_id,'created':int(time.time()),'meta':meta,'content':content}
    with open(path,'w') as f: json.dump(payload,f,indent=2)
    return payload

def list_drafts() -> List[Dict[str,Any]]:
    out=[]
    for fn in os.listdir(DATA_DIR):
        if fn.endswith('.json'):
            with open(os.path.join(DATA_DIR,fn),'r') as f: out.append(json.load(f))
    return sorted(out, key=lambda x: x.get('created',0), reverse=True)
