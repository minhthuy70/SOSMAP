"""
Vector Validator cho hệ thống embedding SOSMAP.
Kiểm tra: chunk_id không rỗng & không trùng, kích thước vector, không chứa NaN/Inf,
và chuẩn hóa L2 (~ 1.0 ± tolerance).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

from .base import VectorRecord


class VectorValidator:
    """Thẩm định chất lượng vector trước khi ghi checkpoint hoặc nạp vào ChromaDB."""

    def __init__(
        self,
        expected_dimensions: Optional[Dict[str, int]] = None,
        check_l2_norm: bool = True,
        l2_tolerance: float = 1e-3,
    ):
        self.expected_dimensions = expected_dimensions or {
            "qwen3_text": 1024,
            "e5_protocols": 768,
            "book_images": 1024,
        }
        self.check_l2_norm = check_l2_norm
        self.l2_tolerance = l2_tolerance

    def validate_record(
        self,
        record: VectorRecord,
        model_name: str,
        seen_ids: Set[str],
    ) -> Tuple[bool, List[str]]:
        errors: List[str] = []

        if not record.chunk_id or not isinstance(record.chunk_id, str):
            errors.append("Missing or invalid chunk_id")
        elif record.chunk_id in seen_ids:
            errors.append(f"Duplicate chunk_id detected: {record.chunk_id}")

        if not record.vector:
            errors.append("Embedding vector is empty")
            return False, errors

        expected_dim = self.expected_dimensions.get(model_name)
        if expected_dim is not None and len(record.vector) != expected_dim:
            errors.append(f"Dimension mismatch: expected {expected_dim}, got {len(record.vector)}")

        if any(math.isnan(v) or math.isinf(v) for v in record.vector):
            errors.append("Vector contains NaN or Inf values")

        if self.check_l2_norm:
            norm = math.sqrt(sum(v * v for v in record.vector))
            if abs(norm - 1.0) > self.l2_tolerance:
                errors.append(f"Vector not L2-normalized: norm={norm:.6f}")

        if not record.source_file:
            errors.append("Missing required metadata: source_file")

        return len(errors) == 0, errors
