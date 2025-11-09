"""Compatibility helpers for NumPy 2.x removals (np.float, np.int, ...)."""
from __future__ import annotations

import numpy as _np

_PATCHED = False


def _get(name: str, fallback):
    return getattr(_np, name, fallback)


def ensure_numpy_aliases() -> None:
    global _PATCHED
    if _PATCHED:
        return

    aliases = {
        "float": _np.float64,
        "float_": _np.float64,
        "int": _get("int_", _np.int64),
        "int_": _get("int_", _np.int64),
        "complex": _np.complex128,
        "complex_": _np.complex128,
        "bool": _get("bool_", bool),
        "bool_": _get("bool_", bool),
        "object": _get("object_", object),
        "object_": _get("object_", object),
    }

    for name, target in aliases.items():
        if not hasattr(_np, name):
            setattr(_np, name, target)

    _PATCHED = True
