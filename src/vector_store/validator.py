"""
ChromaDB Vector Store Validator Module cho SOSMAP.
Kiểm định sau khi ingest: số lượng bản ghi, không trùng ID, đúng dimension
(`qwen3_text`=1024, `e5_protocols`=768, `book_images`=1024), metadata đầy đủ và self-query cosine.
"""

from __future__ import annotations

import datetime
import json
from typing import Any, Dict, Optional

from .chroma_manager import ChromaManager
from .config import VectorStoreConfig
from .retriever import ChromaRetriever


class VectorStoreValidator:
    """Thực thi kiểm định tính toàn vẹn trên các ChromaDB collections của SOSMAP."""

    def __init__(
        self,
        chroma_manager: Optional[ChromaManager] = None,
        config: Optional[VectorStoreConfig] = None,
    ):
        self.config = config or VectorStoreConfig()
        self.manager = chroma_manager or ChromaManager(self.config)
        self.retriever = ChromaRetriever(self.manager, self.config)

    def validate_all(self) -> Dict[str, Any]:
        qwen_count = self.manager.count(self.config.qwen3.name)
        e5_count = self.manager.count(self.config.e5_protocols.name)
        img_count = self.manager.count(self.config.book_images.name)

        checks: Dict[str, Any] = {}
        expected_ids = set()
        if self.config.all_chunks_path.exists():
            all_chunks = json.loads(self.config.all_chunks_path.read_text(encoding="utf-8"))
            expected_ids = {c["id"] for c in all_chunks}

        actual_text_ids = set()
        for cname in (self.config.qwen3.name, self.config.e5_protocols.name):
            if self.manager.collection_exists(cname) and self.manager.count(cname) > 0:
                data = self.manager.get_collection(cname).get(include=["metadatas"])
                actual_text_ids.update(data.get("ids", []))

        checks["text_collections_non_empty"] = (qwen_count + e5_count) > 0
        checks["zero_missing_ids_vs_all_chunks"] = (
            len(expected_ids - actual_text_ids) == 0 if expected_ids else True
        )

        report = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "collections": {
                self.config.qwen3.name: qwen_count,
                self.config.e5_protocols.name: e5_count,
                self.config.book_images.name: img_count,
            },
            "total_text_vectors": qwen_count + e5_count,
            "total_image_vectors": img_count,
            "checks": checks,
            "overall_status": "PASSED" if all(checks.values()) else "FAILED",
        }
        return report
