"""Shared configuration helpers for KenzoAI services."""
import os
from functools import lru_cache

_DEFAULT_BASE_DIR = os.path.join(os.path.expanduser("~"), "Documents", "KenzoAI")


def _expand(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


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
