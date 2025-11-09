import os, uuid, tempfile
from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from chromadb.utils import embedding_functions
from pypdf import PdfReader

from chroma_helper import persistent_client
from kenzo_config import get_rag_data_dir, get_chroma_dir

DATA_DIR = get_rag_data_dir()
DB_DIR = get_chroma_dir()

client = persistent_client(path=DB_DIR)
embed_fn = embedding_functions.OllamaEmbeddingFunction(model_name="nomic-embed-text")

def load_pdf_text(pdf_bytes: bytes) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(pdf_bytes)
    tmp.close()
    reader = PdfReader(tmp.name)
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    os.unlink(tmp.name)
    return text

def add_pdf(pdf_bytes: bytes, filename: str):
    text = load_pdf_text(pdf_bytes)
    collection = client.get_or_create_collection("docs", embedding_function=embed_fn)
    doc_id = str(uuid.uuid4())
    collection.add(documents=[text], ids=[doc_id], metadatas=[{"source": filename}])
    return {"id": doc_id, "filename": filename, "chars": len(text)}

def query(question: str, n_results: int = 5):
    collection = client.get_or_create_collection("docs", embedding_function=embed_fn)
    res = collection.query(query_texts=[question], n_results=n_results)
    docs = res.get("documents", [[]])[0]
    sources = [m.get("source") for m in res.get("metadatas", [[]])[0]]
    context = "\n\n".join([f"From {s or 'Unknown'}:\n{d}" for s, d in zip(sources, docs)])
    return {"context": context, "sources": sources}
