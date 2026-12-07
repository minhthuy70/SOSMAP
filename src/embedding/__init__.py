"""
RAG Embedding Framework cho hệ thống SOSMAP Emergency AI.
Cung cấp ModalityRouter, CheckpointManager, VectorValidator và các Embedder chuẩn hóa
cho Kaggle Cloud GPU (`Qwen/Qwen3-Embedding-0.6B` & `intfloat/multilingual-e5-base`).
"""

from .base import BaseEmbedder, Modality, VectorRecord
from .checkpoint import CheckpointCompatibilityError, CheckpointManager
from .config import EmbeddingPipelineConfig, ModelConfig
from .pipeline import EmbeddingPipeline
from .protocol_embedder import E5ProtocolEmbedder
from .router import ModalityRouter
from .text_embedder import Qwen3TextEmbedder
from .validator import VectorValidator

__all__ = [
    "BaseEmbedder",
    "Modality",
    "VectorRecord",
    "CheckpointManager",
    "CheckpointCompatibilityError",
    "ModelConfig",
    "EmbeddingPipelineConfig",
    "ModalityRouter",
    "VectorValidator",
    "Qwen3TextEmbedder",
    "E5ProtocolEmbedder",
    "EmbeddingPipeline",
]
