import hashlib
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from fastapi import FastAPI, UploadFile, File, Query, HTTPException, Body, Depends, Header
from pypdf import PdfReader

from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from sentence_transformers import SentenceTransformer

from chroma_helper import persistent_client
from kenzo_config import get_rag_data_dir, get_chroma_dir, get_api_key
from rag_store import (
    ensure_tables as ensure_rag_tables,
    register_document,
    update_document,
    list_documents,
    get_document,
    delete_document as delete_document_record,
    existing_hashes,
    register_hashes,
)

app = FastAPI(title="KenzoAI RAG", version="0.3")

DATA_DIR = get_rag_data_dir()
DB_DIR = get_chroma_dir()
API_KEY = get_api_key()

EMB_MODEL_NAME = "all-MiniLM-L6-v2"
_model = SentenceTransformer(EMB_MODEL_NAME)

client = persistent_client(path=DB_DIR)
docs_collection = client.get_or_create_collection("kenzo_docs")
ensure_rag_tables()

_executor = ThreadPoolExecutor(max_workers=2)
_jobs_lock = threading.Lock()
_jobs: Dict[str, Dict[str, Optional[str]]] = {}


async def require_api_key(
    x_kenzo_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
):
    if not API_KEY:
        return
    token = x_kenzo_api_key
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    if token != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@dataclass
class Chunk:
    text: str
    page: int
    order: int
    chunk_hash: str


def _read_pdf_pages(path: str) -> List[Tuple[int, str]]:
    reader = PdfReader(path)
    pages: List[Tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            pages.append((idx, page.extract_text() or ""))
        except Exception:
            pages.append((idx, ""))
    return pages


def _chunk_text(text: str, page: int, size: int = 800, overlap: int = 120) -> List[Chunk]:
    words = text.split()
    if not words:
        return []
    chunks: List[Chunk] = []
    i = 0
    order = 0
    while i < len(words):
        piece = " ".join(words[i:i + size]).strip()
        if piece:
            digest = hashlib.sha256(piece.encode("utf-8")).hexdigest()
            chunks.append(Chunk(text=piece, page=page, order=order, chunk_hash=digest))
            order += 1
        step = max(1, size - overlap)
        i += step
    return chunks


def _chunk_document(path: str, mime: str) -> List[Chunk]:
    ext = os.path.splitext(path)[1].lower()
    chunks: List[Chunk] = []
    if ext == ".pdf" or mime == "application/pdf":
        for page, text in _read_pdf_pages(path):
            chunks.extend(_chunk_text(text, page=page))
    else:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="ignore")
        chunks.extend(_chunk_text(text, page=1))
    return [chunk for chunk in chunks if chunk.text.strip()]


def _record_job(job_id: str, doc_id: str, status: str, error: Optional[str] = None):
    with _jobs_lock:
        _jobs[job_id] = {"job_id": job_id, "doc_id": doc_id, "status": status, "error": error}


def _process_document(job_id: str, doc_id: str, stored_path: str, filename: str, mime: str, collection_name: str):
    _record_job(job_id, doc_id, "processing")
    update_document(doc_id, status="processing", error=None)
    try:
        chunks = _chunk_document(stored_path, mime)
        if not chunks:
            raise ValueError("No text extracted")
        hashes = [chunk.chunk_hash for chunk in chunks]
        existing = existing_hashes(hashes)
        filtered = [chunk for chunk in chunks if chunk.chunk_hash not in existing]
        if not filtered:
            update_document(doc_id, status="ready", chunk_count=0, error=None)
            _record_job(job_id, doc_id, "completed")
            return
        texts = [chunk.text for chunk in filtered]
        embeddings = _model.encode(texts, batch_size=32, normalize_embeddings=True).tolist()
        ids = [str(uuid.uuid4()) for _ in filtered]
        metadatas = [
            {
                "doc_id": doc_id,
                "source": filename,
                "page": chunk.page,
                "chunk_order": chunk.order,
                "chunk_hash": chunk.chunk_hash,
                "collection": collection_name,
            }
            for chunk in filtered
        ]
        docs_collection.add(ids=ids, documents=texts, metadatas=metadatas, embeddings=embeddings)
        register_hashes(doc_id, [chunk.chunk_hash for chunk in filtered])
        update_document(doc_id, status="ready", chunk_count=len(filtered), error=None)
        _record_job(job_id, doc_id, "completed")
    except Exception as exc:
        update_document(doc_id, status="error", error=str(exc))
        _record_job(job_id, doc_id, "error", error=str(exc))


@app.get("/rag/health")
def health():
    return {"status": "ok", "time": int(time.time()), "embeddings": EMB_MODEL_NAME}


@app.post("/rag/upload", dependencies=[Depends(require_api_key)])
async def rag_upload(file: UploadFile = File(...), collection: str = Query("general")):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")
    fname = file.filename or f"upload_{int(time.time())}"
    stored_name = f"{int(time.time())}_{uuid.uuid4().hex}_{fname}"
    path = os.path.join(DATA_DIR, stored_name)
    with open(path, "wb") as f:
        f.write(raw)
    doc_id = register_document(fname, path, len(raw), collection=collection)
    job_id = str(uuid.uuid4())
    _record_job(job_id, doc_id, "queued")
    _executor.submit(
        _process_document,
        job_id,
        doc_id,
        path,
        fname,
        file.content_type or "text/plain",
        collection,
    )
    return {"ok": True, "doc_id": doc_id, "job_id": job_id, "status": "processing"}


@app.get("/rag/jobs/{job_id}", dependencies=[Depends(require_api_key)])
def rag_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job": job}


@app.get("/rag/documents", dependencies=[Depends(require_api_key)])
def rag_documents(collection: Optional[str] = Query(default=None)):
    return {"documents": list_documents(collection)}


@app.delete("/rag/documents/{doc_id}", dependencies=[Depends(require_api_key)])
def rag_delete(doc_id: str):
    doc = get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        docs_collection.delete(where={"doc_id": doc_id})
    except Exception:
        pass
    delete_document_record(doc_id)
    return {"ok": True}


@app.get("/rag/query", dependencies=[Depends(require_api_key)])
def rag_query(q: str = Query(...), k: int = 5, collection: Optional[str] = Query(default=None)):
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    q_emb = _model.encode([query], normalize_embeddings=True).tolist()[0]
    where = {"collection": collection} if collection else None
    res = docs_collection.query(
        query_embeddings=[q_emb],
        n_results=max(1, min(k, 10)),
        where=where,
    )
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    matches = []
    for doc, meta in zip(docs, metas):
        if not doc:
            continue
        meta = meta or {}
        matches.append({
            "text": doc,
            "meta": {
                "doc_id": meta.get("doc_id"),
                "source": meta.get("source"),
                "page": meta.get("page"),
                "chunk_order": meta.get("chunk_order"),
            }
        })
    return {"matches": matches}
