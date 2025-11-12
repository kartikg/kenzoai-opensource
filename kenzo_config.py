"""Shared configuration helpers for KenzoAI services."""
import os
from functools import lru_cache
from typing import List, Optional


def _expand(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


_REPO_ROOT = _expand(os.path.dirname(__file__))
_DEFAULT_BASE_DIR = _expand(os.getenv("KENZO_DEFAULT_BASE_DIR", _REPO_ROOT))


@lru_cache(maxsize=None)
def get_base_dir() -> str:
    return _expand(os.getenv("KENZO_BASE_DIR", _DEFAULT_BASE_DIR))


def _ensure(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def get_db_path() -> str:
    return os.path.join(get_base_dir(), os.getenv("KENZO_DB_NAME", "kenzo.db"))


def get_rag_data_dir() -> str:
    return _ensure(os.path.join(get_base_dir(), "rag_data"))


def get_chroma_dir() -> str:
    return _ensure(os.path.join(get_base_dir(), "chroma"))


def get_logo_dir() -> str:
    return os.path.join(get_base_dir(), "logo")


def get_ollama_url() -> str:
    return os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")


def get_default_model() -> str:
    return os.getenv("OLLAMA_MODEL", "llama3.1:8b")


def get_api_base_url() -> str:
    return os.getenv("KENZO_API_BASE_URL", "http://127.0.0.1:8000")


def get_rag_base_url() -> str:
    return os.getenv("KENZO_RAG_BASE_URL", "http://127.0.0.1:8010")


def get_api_key() -> Optional[str]:
    key = os.getenv("KENZO_API_KEY")
    if key:
        return key.strip()
    return None


def get_allowed_origins() -> List[str]:
    raw = os.getenv("KENZO_ALLOWED_ORIGINS", "")
    values = [part.strip() for part in raw.split(",") if part.strip()]
    if not values:
        return ["http://127.0.0.1:8501", "http://localhost:8501"]
    return values
