"""
Base Interfaces và Data Structures cho framework Embedding của SOSMAP.
"""

from __future__ import annotations

import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional


class Modality(str, Enum):
    """Các phân loại tài liệu hỗ trợ trong Dual-Model RAG SOSMAP."""

    TEXT = "text"
    PROTOCOL = "protocol"
    IMAGE = "image"


@dataclass
class VectorRecord:
    """Bản ghi vector chuẩn hóa lưu trữ trong JSONL & Checkpoint."""

    chunk_id: str
    source_file: str
    section_path: str
    modality: str
    model_name: str
    model_version: str
    embedding_dimension: int
    vector: List[float]
    token_count: int
    content_preview: str
    metadata: dict = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "source_file": self.source_file,
            "section_path": self.section_path,
            "modality": self.modality,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "embedding_dimension": self.embedding_dimension,
            "vector": self.vector,
            "token_count": self.token_count,
            "content_preview": self.content_preview,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


class BaseEmbedder(ABC):
    """Lớp trừu tượng cho mọi model embedding."""

    def __init__(self, config: Any):
        self.config = config
        self._is_loaded: bool = False

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    @abstractmethod
    def load_model(self) -> None:
        """Nạp trọng số mô hình lên GPU/CPU."""

    @abstractmethod
    def embed_documents(self, texts: List[str], batch_size: Optional[int] = None) -> List[List[float]]:
        """Nhúng danh sách văn bản tài liệu."""

    @abstractmethod
    def embed_query(self, query: str) -> List[float]:
        """Nhúng một câu truy vấn tìm kiếm."""

    def unload_model(self) -> None:
        """Giải phóng bộ nhớ mô hình."""
        self._is_loaded = False
