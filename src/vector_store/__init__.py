"""
Vector Store Package (ChromaDB) cho hệ thống SOSMAP Emergency AI.
Quản lý kết nối Persistent ChromaDB (kèm Smart App Control gRPC guard trên Windows),
ingestion offline từ JSONL Kaggle GPU, Hybrid RRF Retrieval và kiểm định dữ liệu.
"""

from .chroma_manager import ChromaManager
from .config import CollectionConfig, VectorStoreConfig
from .ingestion import ChromaIngestionPipeline, IngestionError
from .retriever import ChromaRetriever, LexicalTfidfIndex, RetrievalResult, weighted_rrf_fuse
from .validator import VectorStoreValidator

__all__ = [
    "CollectionConfig",
    "VectorStoreConfig",
    "ChromaManager",
    "ChromaIngestionPipeline",
    "IngestionError",
    "ChromaRetriever",
    "LexicalTfidfIndex",
    "RetrievalResult",
    "weighted_rrf_fuse",
    "VectorStoreValidator",
]
