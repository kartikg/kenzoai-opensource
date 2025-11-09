"""Utilities for creating Chroma clients resilient to migration drift."""
from __future__ import annotations

import os
import shutil

from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from numpy_compat import ensure_numpy_aliases

ensure_numpy_aliases()

from chromadb import PersistentClient
from chromadb.db.migrations import InconsistentVersionError


def persistent_client(path: str) -> PersistentClient:
    """Return a PersistentClient, resetting the store if migrations break."""
    os.makedirs(path, exist_ok=True)

    def _connect() -> PersistentClient:
        return PersistentClient(path=path, settings=None)

    try:
        return _connect()
    except InconsistentVersionError:
        shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path, exist_ok=True)
        return _connect()
