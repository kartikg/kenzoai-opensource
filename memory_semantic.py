import os, time
from typing import List, Dict, Any, Optional
from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from chromadb.utils import embedding_functions

from chroma_helper import persistent_client

APP_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(APP_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

CHROMA_DIR = os.path.join(DATA_DIR, "chroma_db")
MEMORY_COLLECTION = "memories"

# Try sentence-transformers (best), else fall back to Chroma's default small embedder,
# else disable embeddings but keep the API safe (no exceptions).
def _make_embedder():
    try:
        return embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
    except Exception:
        try:
            return embedding_functions.DefaultEmbeddingFunction()
        except Exception:
            return None  # we'll guard against this

class SemanticMemory:
    def __init__(self):
        self.client = persistent_client(path=CHROMA_DIR)
        self.embedder = _make_embedder()
        try:
            self.col = self.client.get_collection(
                MEMORY_COLLECTION,
                embedding_function=self.embedder
            )
        except Exception:
            self.col = self.client.create_collection(
                MEMORY_COLLECTION,
                embedding_function=self.embedder
            )

    def add_notes(self, notes: List[Dict[str, Any]]):
        if not notes:
            return
        try:
            ids = [n["id"] for n in notes]
            docs = [n["text"] for n in notes]
            metadatas = [{"tags": ",".join(n.get("tags", [])), "ts": str(n.get("ts", int(time.time())))} for n in notes]
            # If embedder is None, upsert still works; queries will be no-op below.
            self.col.upsert(ids=ids, documents=docs, metadatas=metadatas)
        except Exception:
            # swallow errors to avoid crashing API
            pass

    def search(self, query: str, k: int = 5, where: Optional[Dict[str, Any]] = None) -> List[str]:
        # If we have no embedding function, return empty to keep system responsive.
        if self.embedder is None:
            return []
        try:
            res = self.col.query(query_texts=[query], n_results=k, where=where)
            return res.get("documents", [[]])[0] if res else []
        except Exception:
            return []

    def delete_all(self):
        try:
            self.client.delete_collection(MEMORY_COLLECTION)
            self.col = self.client.create_collection(MEMORY_COLLECTION, embedding_function=self.embedder)
        except Exception:
            pass

mem = SemanticMemory()

def save_semantic_note(text: str, tags: List[str] | None = None):
    mem.add_notes([{"id": f"mem-{int(time.time()*1000)}", "text": text, "tags": tags or [], "ts": int(time.time())}])

def recall_semantic(query: str, k: int = 5, tag: str | None = None) -> List[str]:
    where = {"tags": {"$contains": tag}} if tag else None
    return mem.search(query, k=k, where=where)
