"""
Modality Router cho hệ thống SOSMAP Emergency AI.
Định tuyến chunk văn bản về:
- `Modality.PROTOCOL` -> `intfloat/multilingual-e5-base` (quy trình PCCC, luật/TCVN, checklist/protocol)
- `Modality.TEXT`     -> `Qwen/Qwen3-Embedding-0.6B` (tài liệu sơ cứu, y tế, thiên tai, hướng dẫn)
"""

from __future__ import annotations

from typing import Any, Dict, List

from .base import Modality

PROTOCOL_CATEGORIES = {
    "02_pccc_cuu_nan_cuu_ho",
    "05_luat_quy_chuan_vietnam",
}
PROTOCOL_CONTENT_TYPES = {"protocol", "regulation", "checklist"}


class ModalityRouter:
    """Phân loại các chunks thành TEXT (Qwen3) hoặc PROTOCOL (Multilingual E5)."""

    def classify_chunk(self, chunk: Dict[str, Any]) -> Modality:
        metadata = chunk.get("metadata", {})
        content_type = str(metadata.get("content_type", chunk.get("content_type", ""))).lower()
        category = str(metadata.get("category", chunk.get("category", ""))).lower()

        if content_type in PROTOCOL_CONTENT_TYPES or category in PROTOCOL_CATEGORIES:
            return Modality.PROTOCOL
        return Modality.TEXT

    def route(self, chunks: List[Dict[str, Any]]) -> Dict[Modality, List[Dict[str, Any]]]:
        routed: Dict[Modality, List[Dict[str, Any]]] = {
            Modality.TEXT: [],
            Modality.PROTOCOL: [],
        }
        for chunk in chunks:
            routed[self.classify_chunk(chunk)].append(chunk)
        return routed
