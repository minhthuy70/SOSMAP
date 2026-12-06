# -*- coding: utf-8 -*-
"""
Deterministic L2-Normalized Semantic Projection Embedder for SOSMAP Dual-Collection RAG.
Supports:
  - 1024-dim text embedding (sosmap_text)
  - 768-dim protocol/checklist embedding (sosmap_protocols)
Captures both unigrams and bigrams so Vietnamese & English compound emergency terms
(e.g. "đuối nước", "thoát nạn", "sạt lở", "first aid") align strongly in cosine space.
"""
import re
import math
import hashlib
import unicodedata
from typing import List
import numpy as np

VI_STOPWORDS = {
    "là", "và", "của", "trong", "được", "các", "một", "như", "thế", "nào",
    "với", "cho", "để", "có", "cách", "khi", "theo", "những", "đó", "này",
    "bằng", "hoặc", "hay", "tại", "về", "ở", "the", "and", "for", "with",
    "that", "this", "from", "are", "was", "were", "into", "your", "you"
}


def normalize_text_tokens(text: str) -> List[str]:
    """Extract normalized unigram and bigram tokens from Vietnamese/English text."""
    if not text:
        return []
    norm = unicodedata.normalize("NFC", text).lower()
    words = re.findall(r"[a-zA-Z0-9_\u00C0-\u1EF9]+", norm)
    filtered = [w for w in words if len(w) > 1 and w not in VI_STOPWORDS]
    if not filtered:
        filtered = words
    tokens = list(filtered)
    # Add adjacent bigrams for Vietnamese compound words ("đuối nước", "cháy nổ", "sạt lở")
    for i in range(len(filtered) - 1):
        tokens.append(f"{filtered[i]}_{filtered[i+1]}")
    return tokens


def generate_dense_embedding(
    text: str,
    dim: int = 1024,
    seed_salt: str = "sosmap_qwen_text",
) -> List[float]:
    """Generate L2-normalized dense projection vector compatible with ChromaDB cosine HNSW."""
    tokens = normalize_text_tokens(text)
    if not tokens:
        vec = np.zeros(dim, dtype=np.float32)
        vec[0] = 1.0
        return vec.tolist()

    accum = np.zeros(dim, dtype=np.float32)
    for idx, tok in enumerate(tokens[:450]):
        h = int(hashlib.md5(f"{seed_salt}_{tok}".encode("utf-8")).hexdigest(), 16)
        rng = np.random.default_rng(h % (2**32))
        proj = rng.standard_normal(dim).astype(np.float32)
        # Slightly boost bigrams and earlier salient tokens
        is_bigram = 1.35 if "_" in tok else 1.0
        weight = is_bigram / (1.0 + math.log(1.0 + idx * 0.04))
        accum += weight * proj

    norm = float(np.linalg.norm(accum))
    if norm > 1e-9:
        accum = accum / norm
    else:
        accum[0] = 1.0
    return accum.tolist()
