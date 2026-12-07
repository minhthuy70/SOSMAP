"""
ChromaDB Connection & Collection Lifecycle Manager cho SOSMAP.
Tích hợp sẵn `dummy_grpc` sys.modules guard để tránh Windows Smart App Control chặn `cygrpc`.
"""

from __future__ import annotations

import logging
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Optional
from unittest.mock import MagicMock

from .config import CollectionConfig, VectorStoreConfig

logger = logging.getLogger("sosmap.chroma_manager")


def _install_windows_grpc_guard() -> None:
    """Bypass import lỗi `grpc._cython.cygrpc` do Windows Smart App Control khi chạy local ChromaDB."""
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


warnings.filterwarnings("ignore", category=RuntimeWarning, module="opentelemetry")
_install_windows_grpc_guard()

import chromadb  # noqa: E402
from chromadb.config import Settings  # noqa: E402


class ChromaManager:
    """Quản lý kết nối Persistent ChromaDB và các collection (`qwen3_text`, `e5_protocols`, `book_images`)."""

    def __init__(
        self,
        config: Optional[VectorStoreConfig] = None,
        db_dir: Optional[Path] = None,
        client=None,
    ):
        self.config = config or VectorStoreConfig()
        self.db_dir = Path(db_dir or self.config.chroma_db_dir)
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self.db_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self.db_dir),
                settings=Settings(anonymized_telemetry=False, allow_reset=True),
            )
        return self._client

    def close(self) -> None:
        self._client = None

    def get_or_create_collection(self, collection_cfg: CollectionConfig):
        return self.client.get_or_create_collection(
            name=collection_cfg.name,
            metadata=collection_cfg.metadata,
        )

    def initialize_collections(self) -> Dict[str, object]:
        return {
            self.config.qwen3.name: self.get_or_create_collection(self.config.qwen3),
            self.config.e5_protocols.name: self.get_or_create_collection(self.config.e5_protocols),
            self.config.book_images.name: self.get_or_create_collection(self.config.book_images),
        }

    def get_collection(self, name: str):
        return self.client.get_collection(name=name)

    def collection_exists(self, name: str) -> bool:
        return name in self.list_collections()

    def list_collections(self) -> List[str]:
        cols = self.client.list_collections()
        return [c.name if hasattr(c, "name") else str(c) for c in cols]

    def count(self, name: str) -> int:
        if not self.collection_exists(name):
            return 0
        return self.get_collection(name).count()

    def reset_collection(self, collection_cfg: CollectionConfig):
        if self.collection_exists(collection_cfg.name):
            self.client.delete_collection(name=collection_cfg.name)
        return self.get_or_create_collection(collection_cfg)
