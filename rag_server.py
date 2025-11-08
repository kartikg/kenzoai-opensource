from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import uvicorn
import os
from rag_engine import add_pdf, query

app = FastAPI(title="KenzoAI RAG Server", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class QIn(BaseModel):
    question: str
    k: Optional[int] = 5

@app.get("/rag/health")
def health():
    return {"status": "ok"}

@app.post("/rag/upload")
async def rag_upload(file: UploadFile = File(...)):
    data = await file.read()
    res = add_pdf(data, file.filename)
    return res

@app.post("/rag/upload_many")
async def rag_upload_many(files: List[UploadFile] = File(...)):
    out = []
    for f in files:
        data = await f.read()
        out.append({"file": f.filename, **add_pdf(data, f.filename)})
    return {"ok": True, "results": out}

@app.post("/rag/query")
def rag_query(q: QIn):
    res = query(q.question, n_results=q.k or 5)
    return res

if __name__ == "__main__":
    port = int(os.environ.get("RAG_PORT", 8010))
    uvicorn.run("rag_server:app", host="127.0.0.1", port=port, reload=False)