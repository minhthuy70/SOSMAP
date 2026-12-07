"""
Multilingual E5 Protocol Embedder wrapper (`intfloat/multilingual-e5-base`, 768-dim).
"""

from __future__ import annotations

import logging
from typing import List, Optional

from .base import BaseEmbedder
from .config import ModelConfig

logger = logging.getLogger("sosmap.e5_embedder")


class E5ProtocolEmbedder(BaseEmbedder):
    """Embedder cho quy trình PCCC, cứu nạn, luật/TCVN dùng `intfloat/multilingual-e5-base`."""

    def __init__(self, config: Optional[ModelConfig] = None):
        if config is None:
            from .config import EmbeddingPipelineConfig

            config = EmbeddingPipelineConfig().e5_protocols
        super().__init__(config)
        self.model = None

    def load_model(self) -> None:
        if self._is_loaded:
            return
        import torch
        from sentence_transformers import SentenceTransformer

        device = self.config.device if torch.cuda.is_available() else "cpu"
        self.model = SentenceTransformer(self.config.model_id, device=device)
        self.model.max_seq_length = self.config.context_length
        self._is_loaded = True
        logger.info("Loaded %s on %s", self.config.model_id, device)

    def embed_documents(self, texts: List[str], batch_size: Optional[int] = None) -> List[List[float]]:
        if not texts:
            return []
        if not self._is_loaded:
            self.load_model()

        prefix = self.config.doc_prefix or "passage: "
        formatted = [t if t.startswith(prefix) else f"{prefix}{t}" for t in texts]
        bs = batch_size or self.config.batch_size
        vectors = self.model.encode(
            formatted,
            batch_size=bs,
            normalize_embeddings=self.config.normalize_embeddings,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_query(self, query: str) -> List[float]:
        if not self._is_loaded:
            self.load_model()
        prefix = self.config.query_instruction or "query: "
        formatted = query if query.startswith(prefix) else f"{prefix}{query}"
        vec = self.model.encode(
            [formatted],
            batch_size=1,
            normalize_embeddings=self.config.normalize_embeddings,
            show_progress_bar=False,
        )
        return vec.tolist()[0]

    def unload_model(self) -> None:
        self.model = None
        super().unload_model()
