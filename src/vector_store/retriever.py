"""
ChromaDB Retriever Module cho SOSMAP.
Hỗ trợ tìm kiếm theo vector trên `qwen3_text`, `e5_protocols`, `book_images`,
cùng Hybrid Dense + Lexical TF-IDF (có fallback pure-Python khi không có sklearn)
kết hợp bằng Weighted Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .chroma_manager import ChromaManager
from .config import VectorStoreConfig

logger = logging.getLogger("sosmap.retriever")


@dataclass
class RetrievalResult:
    """Một kết quả chunk truy hồi từ ChromaDB hoặc Hybrid RRF."""

    chunk_id: str
    document: str
    metadata: Dict[str, Any]
    distance: float
    similarity: float
    collection_name: str
    rrf_score: float = 0.0
    rerank_score: Optional[float] = None
    final_score: float = 0.0


def blend_rerank_and_rrf(
    query: str,
    candidates: Sequence[RetrievalResult],
    reranker: Any,
    top_k_rerank: int = 20,
    reranker_weight: float = 0.85,
    rrf_blend_weight: float = 0.15,
    final_top_k: int = 4,
) -> List[RetrievalResult]:
    """Tái xếp hạng ứng viên bằng Cross-Encoder và trộn điểm với RRF đã chuẩn hóa."""
    if not candidates or reranker is None:
        return list(candidates)[:final_top_k]

    pool = list(candidates[: max(top_k_rerank, final_top_k)])
    pairs = [(query, c.document[:1500]) for c in pool]
    logits = reranker.predict(pairs)
    max_rrf = max((c.rrf_score or c.final_score or 1e-6) for c in pool)

    scored: List[RetrievalResult] = []
    for item, logit in zip(pool, logits):
        prob = 1.0 / (1.0 + math.exp(-float(logit)))
        rrf_norm = (item.rrf_score or item.final_score) / max(max_rrf, 1e-6)
        blended = (reranker_weight * prob) + (rrf_blend_weight * rrf_norm)
        scored.append(
            RetrievalResult(
                chunk_id=item.chunk_id,
                document=item.document,
                metadata=dict(item.metadata),
                distance=item.distance,
                similarity=item.similarity,
                collection_name=item.collection_name,
                rrf_score=item.rrf_score,
                rerank_score=prob,
                final_score=blended,
            )
        )
    scored.sort(key=lambda x: -x.final_score)
    return scored[:final_top_k]


def weighted_rrf_fuse(
    channels: Sequence[Tuple[str, Sequence[RetrievalResult], float]],
    k0: int = 40,
    top_k: int = 10,
) -> List[RetrievalResult]:
    """Hợp nhất kết quả đa kênh bằng Reciprocal Rank Fusion có trọng số."""
    scores: Dict[str, float] = {}
    best_item: Dict[str, RetrievalResult] = {}

    for _, hits, weight in channels:
        if weight <= 0 or not hits:
            continue
        for rank, hit in enumerate(hits, start=1):
            rrf_part = weight * (1.0 / (k0 + rank))
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + rrf_part
            prev = best_item.get(hit.chunk_id)
            if prev is None or hit.similarity > prev.similarity:
                best_item[hit.chunk_id] = hit

    ranked_ids = sorted(scores.keys(), key=lambda cid: (-scores[cid], -best_item[cid].similarity, cid))
    fused: List[RetrievalResult] = []
    for cid in ranked_ids[:top_k]:
        item = best_item[cid]
        fused.append(
            RetrievalResult(
                chunk_id=item.chunk_id,
                document=item.document,
                metadata=dict(item.metadata),
                distance=item.distance,
                similarity=item.similarity,
                collection_name=item.collection_name,
                rrf_score=scores[cid],
                final_score=scores[cid],
            )
        )
    return fused


class LexicalTfidfIndex:
    """Chỉ mục từ khóa TF-IDF (fallback pure-Python token overlap nếu thiếu scikit-learn)."""

    def __init__(
        self,
        chunks_path: Optional[Path] = None,
        chunks: Optional[Sequence[Dict[str, Any]]] = None,
        ngram_range: Tuple[int, int] = (1, 2),
        max_features: int = 200000,
    ):
        self.chunks_path = Path(chunks_path) if chunks_path else None
        self._raw_chunks = list(chunks) if chunks is not None else None
        self.ngram_range = ngram_range
        self.max_features = max_features

        self._built = False
        self._vectorizer = None
        self._matrix = None
        self._cids: List[str] = []
        self._texts: List[str] = []
        self._metas: List[Dict[str, Any]] = []
        self._meta_by_id: Dict[str, Dict[str, Any]] = {}
        self._doc_tokens: List[Counter] = []

    def _ensure_built(self) -> bool:
        if self._built:
            return bool(self._cids)

        records = self._raw_chunks
        if records is None and self.chunks_path and self.chunks_path.exists():
            records = json.loads(self.chunks_path.read_text(encoding="utf-8"))
        self._built = True
        if not records:
            return False

        for rec in records:
            cid = str(rec.get("chunk_id") or rec.get("id") or "")
            if not cid:
                continue
            txt = rec.get("text") or ""
            meta = dict(rec.get("metadata") or {})
            self._cids.append(cid)
            self._texts.append(txt)
            self._metas.append(meta)
            self._meta_by_id[cid] = meta
            self._doc_tokens.append(Counter(re.findall(r"[\w\u00C0-\u1EF9]+", txt.lower())))

        if not self._cids:
            return False

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer

            self._vectorizer = TfidfVectorizer(
                ngram_range=self.ngram_range,
                max_features=self.max_features,
                sublinear_tf=True,
            )
            self._matrix = self._vectorizer.fit_transform(self._texts)
        except ImportError:
            self._vectorizer = None
            self._matrix = None
        return True

    def get_chunk_metadata(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        self._ensure_built()
        return self._meta_by_id.get(chunk_id)

    def search(
        self,
        query: str,
        top_k: int = 20,
        allowed_languages: Optional[Sequence[str]] = None,
    ) -> List[RetrievalResult]:
        if not query.strip() or not self._ensure_built():
            return []

        lang_filter = {l.lower() for l in allowed_languages} if allowed_languages else None
        scored: List[Tuple[int, float]] = []

        if self._vectorizer is not None and self._matrix is not None:
            q_vec = self._vectorizer.transform([query])
            sims = (self._matrix @ q_vec.T).toarray().ravel()
            for idx, score in enumerate(sims):
                if score <= 0:
                    continue
                if lang_filter and str(self._metas[idx].get("language", "")).lower() not in lang_filter:
                    continue
                scored.append((idx, float(score)))
        else:
            q_terms = re.findall(r"[\w\u00C0-\u1EF9]+", query.lower())
            q_set = set(q_terms)
            for idx, doc_cnt in enumerate(self._doc_tokens):
                if lang_filter and str(self._metas[idx].get("language", "")).lower() not in lang_filter:
                    continue
                overlap = sum(math.log1p(doc_cnt[t]) for t in q_set if t in doc_cnt)
                if overlap > 0:
                    scored.append((idx, overlap / max(1.0, math.sqrt(len(q_set)))))

        scored.sort(key=lambda x: -x[1])
        return [
            RetrievalResult(
                chunk_id=self._cids[idx],
                document=self._texts[idx],
                metadata=self._metas[idx],
                distance=max(0.0, 1.0 - min(1.0, score)),
                similarity=float(score),
                collection_name="lexical_tfidf",
                final_score=float(score),
            )
            for idx, score in scored[:top_k]
        ]


class ChromaRetriever:
    """Bộ truy hồi hợp nhất cho `qwen3_text`, `e5_protocols`, `book_images` và Lexical TF-IDF."""

    def __init__(
        self,
        chroma_manager: Optional[ChromaManager] = None,
        config: Optional[VectorStoreConfig] = None,
        lexical_index: Optional[LexicalTfidfIndex] = None,
    ):
        self.config = config or VectorStoreConfig()
        self.manager = chroma_manager or ChromaManager(self.config)
        self._lexical_index = lexical_index

    def _get_lexical_index(self) -> LexicalTfidfIndex:
        if self._lexical_index is None:
            self._lexical_index = LexicalTfidfIndex(
                chunks_path=self.config.all_chunks_path,
                ngram_range=self.config.lexical_ngram_range,
                max_features=self.config.lexical_max_features,
            )
        return self._lexical_index

    def query_by_vector(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        if not self.manager.collection_exists(collection_name):
            return []
        coll = self.manager.get_collection(collection_name)
        count = coll.count()
        if count == 0:
            return []
        kwargs: Dict[str, Any] = {
            "query_embeddings": [query_vector],
            "n_results": min(top_k, count),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        res = coll.query(**kwargs)
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        results: List[RetrievalResult] = []
        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            results.append(
                RetrievalResult(
                    chunk_id=cid,
                    document=doc or "",
                    metadata=meta or {},
                    distance=float(dist),
                    similarity=max(0.0, 1.0 - float(dist)),
                    collection_name=collection_name,
                    final_score=max(0.0, 1.0 - float(dist)),
                )
            )
        return results

    def _safe_query(
        self,
        collection_name: str,
        query_vector: Optional[List[float]],
        top_k: int,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        if not query_vector:
            return []
        try:
            hits = self.query_by_vector(collection_name, query_vector, top_k=top_k, where=where)
            if where and not hits:
                hits = self.query_by_vector(collection_name, query_vector, top_k=top_k)
            return hits
        except Exception as exc:
            logger.warning("Dense query failed on '%s': %s", collection_name, exc)
            return []

    def hybrid_search(
        self,
        query_text: str,
        qwen3_vector: Optional[List[float]] = None,
        e5_vector: Optional[List[float]] = None,
        top_k: Optional[int] = None,
        where: Optional[Dict[str, Any]] = None,
        allowed_languages: Optional[Sequence[str]] = None,
    ) -> List[RetrievalResult]:
        """Hợp nhất truy hồi từ `qwen3_text`, `e5_protocols` và `lexical_tfidf` qua RRF."""
        if not query_text or not query_text.strip():
            return []

        cfg = self.config
        final_k = top_k or cfg.final_top_k
        qwen_hits = self._safe_query(cfg.qwen3.name, qwen3_vector, cfg.dense_top_k, where=where)
        e5_hits = self._safe_query(cfg.e5_protocols.name, e5_vector, cfg.dense_top_k, where=where)
        lex_hits = self._get_lexical_index().search(query_text, top_k=cfg.lexical_top_k, allowed_languages=allowed_languages)

        return weighted_rrf_fuse(
            channels=[
                (cfg.qwen3.name, qwen_hits, cfg.dense_weight),
                (cfg.e5_protocols.name, e5_hits, cfg.dense_weight),
                ("lexical_tfidf", lex_hits, cfg.lexical_weight),
            ],
            k0=cfg.rrf_k0,
            top_k=final_k,
        )

    def query_images(
        self,
        qwen3_vector: Optional[List[float]],
        top_k: int = 3,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        """Truy hồi hình minh họa sơ cứu/thoát hiểm từ collection `book_images`."""
        return self._safe_query(self.config.book_images.name, qwen3_vector, top_k=top_k, where=where)
