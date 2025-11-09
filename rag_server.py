import os, time, uuid
from typing import List
from fastapi import FastAPI, UploadFile, File, Query
from pypdf import PdfReader
import chromadb
from sentence_transformers import SentenceTransformer

app = FastAPI(title="KenzoAI RAG", version="0.2")

BASE_DIR = os.path.join(os.path.expanduser("~"), "Documents", "KenzoAI")
DATA_DIR = os.path.join(BASE_DIR, "rag_data")
DB_DIR   = os.path.join(BASE_DIR, "chroma")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(DB_DIR, exist_ok=True)

EMB_MODEL_NAME = "all-MiniLM-L6-v2"
_model = SentenceTransformer(EMB_MODEL_NAME)

client = chromadb.PersistentClient(path=DB_DIR)
collection = client.get_or_create_collection("kenzo_docs")

def _read_pdf_text(path: str) -> str:
    reader = PdfReader(path)
    parts = []
    for p in reader.pages:
        try:
            parts.append(p.extract_text() or "")
        except:
            parts.append("")
    return "\n".join(parts)

def _chunk(text: str, size: int = 800, overlap: int = 120) -> List[str]:
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunk = words[i:i+size]
        chunks.append(" ".join(chunk))
        i += size - overlap
        if i <= 0: break
    return chunks

@app.get("/rag/health")
def health():
    return {"status":"ok","time":int(time.time()), "embeddings": EMB_MODEL_NAME}

@app.post("/rag/upload")
async def rag_upload(file: UploadFile = File(...)):
    fname = f"{int(time.time())}_{file.filename}"
    path = os.path.join(DATA_DIR, fname)
    content = await file.read()
    with open(path, "wb") as f:
        f.write(content)

    if fname.lower().endswith(".pdf"):
        text = _read_pdf_text(path)
    else:
        text = content.decode("utf-8", errors="ignore")

    text = text.strip()
    if not text:
        return {"ok": False, "error": "No text extracted"}

    chunks = _chunk(text)
    embeddings = _model.encode(chunks, batch_size=32, normalize_embeddings=True).tolist()
    ids = [str(uuid.uuid4()) for _ in chunks]
    collection.add(ids=ids, documents=chunks, metadatas=[{"source": fname}] * len(chunks), embeddings=embeddings)
    return {"ok": True, "stored": path, "chunks": len(chunks)}

@app.get("/rag/query")
def rag_query(q: str = Query(...), k: int = 5):
    q_emb = _model.encode([q], normalize_embeddings=True).tolist()[0]
    res = collection.query(query_embeddings=[q_emb], n_results=max(1, min(k, 10)))
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    return {"matches": [{"text": d, "meta": m} for d, m in zip(docs, metas)]}