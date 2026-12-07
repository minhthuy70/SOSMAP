"""
Qwen3 Text Embedder wrapper (`Qwen/Qwen3-Embedding-0.6B`, 1024-dim, Last-Token Pooling).
"""

from __future__ import annotations

import logging
from typing import List, Optional

from .base import BaseEmbedder
from .config import ModelConfig

logger = logging.getLogger("sosmap.qwen3_embedder")


class Qwen3TextEmbedder(BaseEmbedder):
    """Embedder chuẩn hóa cho `Qwen/Qwen3-Embedding-0.6B` (left padding + last-token pooling)."""

    def __init__(self, config: Optional[ModelConfig] = None):
        if config is None:
            from .config import EmbeddingPipelineConfig

            config = EmbeddingPipelineConfig().qwen3_text
        super().__init__(config)
        self.tokenizer = None
        self.model = None

    def load_model(self) -> None:
        if self._is_loaded:
            return
        import torch
        from transformers import AutoModel, AutoTokenizer

        device = self.config.device if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if device == "cuda" and self.config.torch_dtype == "float16" else torch.float32
        self.tokenizer = AutoTokenizer.from_pretrained(self.config.model_id, padding_side="left")
        self.model = AutoModel.from_pretrained(self.config.model_id, torch_dtype=dtype).to(device).eval()
        self._is_loaded = True
        logger.info("Loaded %s on %s", self.config.model_id, device)

    @staticmethod
    def _last_token_pool(last_hidden_states, attention_mask):
        import torch

        left_padding = bool((attention_mask[:, -1].sum() == attention_mask.shape[0]).item())
        if left_padding:
            return last_hidden_states[:, -1]
        seq_lengths = attention_mask.sum(dim=1) - 1
        batch_size = last_hidden_states.shape[0]
        return last_hidden_states[torch.arange(batch_size, device=last_hidden_states.device), seq_lengths]

    def embed_documents(self, texts: List[str], batch_size: Optional[int] = None) -> List[List[float]]:
        if not texts:
            return []
        if not self._is_loaded:
            self.load_model()
        import torch
        import torch.nn.functional as F

        bs = batch_size or self.config.batch_size
        vectors: List[List[float]] = []
        for i in range(0, len(texts), bs):
            batch = texts[i : i + bs]
            with torch.no_grad():
                inputs = self.tokenizer(
                    batch,
                    max_length=self.config.context_length,
                    padding=True,
                    truncation=True,
                    return_tensors="pt",
                ).to(self.model.device)
                outputs = self.model(**inputs)
                pooled = self._last_token_pool(outputs.last_hidden_state, inputs["attention_mask"])
                emb = F.normalize(pooled.to(torch.float32), p=2, dim=1) if self.config.normalize_embeddings else pooled
                vectors.extend(emb.cpu().tolist())
        return vectors

    def embed_query(self, query: str) -> List[float]:
        prefixed = f"{self.config.query_instruction or ''}{query}"
        return self.embed_documents([prefixed], batch_size=1)[0]

    def unload_model(self) -> None:
        self.model = None
        self.tokenizer = None
        super().unload_model()
