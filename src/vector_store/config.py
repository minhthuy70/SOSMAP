"""
Cấu hình ChromaDB Vector Store cho SOSMAP (`qwen3_text`, `e5_protocols`, `book_images`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Tuple


@dataclass
class CollectionConfig:
    """Thông số cấu hình cho một ChromaDB collection."""

    name: str
    dimension: int
    distance_metric: str = "cosine"
    description: str = ""
    metadata: Dict[str, Any] = field(default_factory=lambda: {"hnsw:space": "cosine"})


@dataclass
class VectorStoreConfig:
    """Cấu hình lưu trữ, nạp vector offline và hybrid retrieval cho SOSMAP."""

    chroma_db_dir: Path = Path("data/09_chromadb")

    qwen3_vectors_path: Path = Path("data/08_rag_dataset/embeddings/qwen3_text/qwen3_text_vectors.jsonl")
    e5_vectors_path: Path = Path("data/08_rag_dataset/embeddings/e5_protocols/e5_protocols_vectors.jsonl")
    book_images_vectors_path: Path = Path("data/08_rag_dataset/embeddings/book_images/book_images_vectors.jsonl")
    all_chunks_path: Path = Path("data/06_rag_dataset/chunks/all_chunks.json")
    image_chunks_path: Path = Path("data/06_rag_dataset/chunks/image_chunks.json")

    reports_dir: Path = Path("reports")
    ingestion_report_path: Path = Path("reports/chromadb_ingestion_report.json")

    batch_size: int = 250
    distance_metric: str = "cosine"

    # Hybrid RRF parameters
    dense_top_k: int = 60
    lexical_top_k: int = 60
    rrf_k0: int = 40
    dense_weight: float = 1.0
    lexical_weight: float = 0.8
    final_top_k: int = 5
    lexical_max_features: int = 200000
    lexical_ngram_range: Tuple[int, int] = (1, 2)

    qwen3: CollectionConfig = field(
        default_factory=lambda: CollectionConfig(
            name="qwen3_text",
            dimension=1024,
            description="Emergency medicine, first aid, and disaster guidelines (Qwen3-Embedding-0.6B, 1024-dim)",
        )
    )

    e5_protocols: CollectionConfig = field(
        default_factory=lambda: CollectionConfig(
            name="e5_protocols",
            dimension=768,
            description="Fire rescue protocols & Vietnam legal/TCVN standards (multilingual-e5-base, 768-dim)",
        )
    )

    book_images: CollectionConfig = field(
        default_factory=lambda: CollectionConfig(
            name="book_images",
            dimension=1024,
            description="Extracted MinerU rescue/first-aid diagrams indexed by caption (Qwen3 1024-dim)",
        )
    )
