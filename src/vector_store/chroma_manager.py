# -*- coding: utf-8 -*-
"""
ChromaDB PersistentClient Manager with Windows Smart App Control gRPC fallback.
"""
import sys
import json
from pathlib import Path
from unittest.mock import MagicMock

if "grpc" not in sys.modules:
    try:
        import grpc  # noqa: F401
    except (ImportError, OSError):
        dummy_grpc = MagicMock()
        dummy_grpc.__version__ = "1.85.3"
        sys.modules["grpc"] = dummy_grpc
        sys.modules["grpc._compression"] = dummy_grpc
        sys.modules["grpc._cython"] = dummy_grpc
        sys.modules["grpc._cython.cygrpc"] = dummy_grpc

import chromadb


def get_chroma_client(db_dir: str | Path):
    """Return PersistentClient pointing to db_dir."""
    path = Path(db_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path))


def sanitize_metadata(raw_meta: dict) -> dict:
    """Ensure all metadata values are ChromaDB-safe primitives (str, int, float, bool)."""
    clean = {}
    for k, v in raw_meta.items():
        if v is None:
            clean[k] = ""
        elif isinstance(v, (str, int, float, bool)):
            clean[k] = v
        elif isinstance(v, (list, dict)):
            clean[k] = json.dumps(v, ensure_ascii=False)
        else:
            clean[k] = str(v)
    return clean
