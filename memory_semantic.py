import os, time, shutil, sqlite3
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
        self.embedder = _make_embedder()
        self._reset_once = False
        self._setup_client()

    def _setup_client(self):
        self.client = persistent_client(path=CHROMA_DIR)
        self._ensure_collection()

    def _reset_storage(self):
        shutil.rmtree(CHROMA_DIR, ignore_errors=True)
        self._setup_client()

    def _ensure_collection(self):
        try:
            self.col = self.client.get_collection(
                MEMORY_COLLECTION,
                embedding_function=self.embedder
            )
        except sqlite3.OperationalError as exc:
            if self._handle_schema_error(exc):
                return
            raise
        except Exception:
            try:
                self.col = self.client.create_collection(
                    MEMORY_COLLECTION,
                    embedding_function=self.embedder
                )
            except sqlite3.OperationalError as exc:
                if self._handle_schema_error(exc):
                    return
                raise

    def _handle_schema_error(self, exc: Exception) -> bool:
        if "collections.topic" in str(exc).lower() and not self._reset_once:
            self._reset_once = True
            self._reset_storage()
            return True
        return False

    def _guarded(self, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except sqlite3.OperationalError as exc:
            if self._handle_schema_error(exc):
                return func(*args, **kwargs)
            raise

    def add_notes(self, notes: List[Dict[str, Any]]) -> List[str]:
        if not notes:
            return []
        try:
            ids = [n["id"] for n in notes]
            docs = [n["text"] for n in notes]
            metadatas = [{"tags": n.get("tags", []), "ts": int(n.get("ts", int(time.time())))} for n in notes]
            # If embedder is None, upsert still works; queries will be no-op below.
            self._guarded(self.col.upsert, ids=ids, documents=docs, metadatas=metadatas)
            return ids
        except Exception:
            # swallow errors to avoid crashing API
            return []

    def delete_note(self, note_id: str):
        if not note_id:
            return
        try:
            self._guarded(self.col.delete, ids=[note_id])
        except Exception:
            pass

    def search(self, query: str, k: int = 5, where: Optional[Dict[str, Any]] = None) -> List[str]:
        # If we have no embedding function, return empty to keep system responsive.
        if self.embedder is None:
            return []
        try:
            res = self._guarded(self.col.query, query_texts=[query], n_results=k, where=where)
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

def save_semantic_note(text: str, tags: List[str] | None = None) -> Optional[str]:
    note_id = f"mem-{int(time.time()*1000)}"
    inserted = mem.add_notes([
        {"id": note_id, "text": text, "tags": tags or [], "ts": int(time.time())}
    ])
    return inserted[0] if inserted else None

def recall_semantic(query: str, k: int = 5, tag: str | None = None) -> List[str]:
    where = {"tags": {"$contains": tag}} if tag else None
    return mem.search(query, k=k, where=where)

def delete_semantic_note(note_id: str):
    mem.delete_note(note_id)
