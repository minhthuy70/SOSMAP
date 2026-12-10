# -*- coding: utf-8 -*-
"""
Multimodal Dual-Collection Hybrid RAG Service cho SOSMAP Emergency AI
Kiến trúc đồng bộ với ai-coding-tutor:
  - Collections ChromaDB: `qwen3_text` (1024-dim), `e5_protocols` (768-dim), `book_images` (1024-dim)
  - Dense Cosine Search + Lexical TF-IDF Index -> Weighted RRF Fusion
  - Hỗ trợ inject query embedders hoặc bật `ENABLE_LOCAL_QUERY_MODELS` trong .env
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from src.vector_store.chroma_manager import ChromaManager
from src.vector_store.config import VectorStoreConfig
from src.vector_store.retriever import ChromaRetriever, LexicalTfidfIndex, RetrievalResult, blend_rerank_and_rrf, weighted_rrf_fuse

logger = logging.getLogger("SOSMAPRAGService")

EMERGENCY_EXPANSIONS = {
    "cháy": "cháy nổ thoát nạn cầu thang bộ khói độc PCCC 114 bình chữa cháy",
    "khói": "khói độc thoát nạn khăn ẩm cúi thấp PCCC 114",
    "pccc": "phòng cháy chữa cháy cứu nạn cứu hộ luật 55/2024 114",
    "đuối nước": "đuối nước ngạt nước ép tim ngoài lồng ngực CPR hô hấp nhân tạo 115 không dốc ngược",
    "sơ cứu": "sơ cấp cứu ban đầu DRABC 115 cầm máu gãy xương bỏng",
    "bỏng": "sơ cứu bỏng nước mát 15-20 phút gạc vô khuẩn không bôi kem đánh răng",
    "ngộ độc": "ngộ độc xử trí cấp cứu chống độc than hoạt rửa dạ dày 115",
    "điện giật": "điện giật ngắt nguồn điện cầu dao tách nạn nhân cách điện cấp cứu",
    "gãy xương": "gãy xương cố định nẹp bất động không nắn bóp cột sống",
    "chảy máu": "vết thương chảy máu băng ép trực tiếp cầm máu garo",
    "bão": "ứng phó bão chằng chống nhà cửa sơ tán ngắt điện 112",
    "lũ": "lũ lụt ngập nước lũ quét dòng nước chảy xiết sơ tán 112",
    "ngập": "ngập lụt ngắt cầu dao điện không lội nước chảy xiết",
    "sạt lở": "sạt lở đất lũ quét vết nứt đất nước đục sơ tán khẩn cấp",
    "động đất": "earthquake drop cover hold on động đất trú ẩn an toàn",
    "tai nạn": "tai nạn giao thông bảo vệ hiện trường 113 115 chấn thương cột sống",
    "fire": "home fire escape smoke alarm evacuation wildfire USFA",
    "flood": "flood safety evacuation turn around don't drown Ready.gov",
    "drowning": "drowning prevention resuscitation water safety CPR WHO",
    "first aid": "first aid resuscitation bleeding burns fractures IFRC",
}


class RAGService:
    def __init__(
        self,
        chroma_dir: Optional[str] = None,
        qwen3_query_fn: Optional[Callable[[str], List[float]]] = None,
        e5_query_fn: Optional[Callable[[str], List[float]]] = None,
        all_chunks_path: Optional[str] = None,
    ):
        self.base_dir = ROOT_DIR
        dir_setting = chroma_dir or settings.CHROMA_DB_DIR
        path_obj = Path(dir_setting)
        self.chroma_dir = path_obj.resolve() if path_obj.is_absolute() else (self.base_dir / path_obj).resolve()

        default_chunks = (self.base_dir / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json").resolve()
        if all_chunks_path:
            eff_chunks_path = Path(all_chunks_path).resolve()
        elif chroma_dir is not None:
            # Isolated Chroma directory (e.g. tests): index its own collections unless overridden
            eff_chunks_path = (self.chroma_dir / "all_chunks.json").resolve()
        else:
            eff_chunks_path = default_chunks

        self.vs_config = VectorStoreConfig(
            chroma_db_dir=self.chroma_dir,
            all_chunks_path=eff_chunks_path,
            image_chunks_path=(self.base_dir / "data" / "06_rag_dataset" / "chunks" / "image_chunks.json").resolve(),
        )
        self.manager = ChromaManager(self.vs_config, db_dir=self.chroma_dir)
        self.retriever = ChromaRetriever(self.manager, self.vs_config)

        self.text_collection_name = self.vs_config.qwen3.name
        self.proto_collection_name = self.vs_config.e5_protocols.name
        self.images_collection_name = self.vs_config.book_images.name

        self._qwen3_query_fn = qwen3_query_fn
        self._e5_query_fn = e5_query_fn
        self._qwen_embedder = None
        self._e5_embedder = None
        self._reranker = None
        self._db_lexical_index: Optional[LexicalTfidfIndex] = None
        self._image_lexical_index: Optional[LexicalTfidfIndex] = None

    def reload_collections(self):
        self._db_lexical_index = None
        self._image_lexical_index = None
        self.retriever._lexical_index = None

    def get_stats(self) -> Dict[str, Any]:
        qwen_count = self.manager.count(self.text_collection_name)
        e5_count = self.manager.count(self.proto_collection_name)
        img_count = self.manager.count(self.images_collection_name)
        total = qwen_count + e5_count
        return {
            "status": "ready" if total > 0 else "empty",
            "db_path": str(self.chroma_dir),
            "total_records": total,
            "total_images": img_count,
            "collections": {
                "qwen3_text": qwen_count,
                "e5_protocols": e5_count,
                "book_images": img_count,
                # Compatibility aliases cho frontend widget hiện tại
                "jina_code": e5_count,
            },
        }

    @staticmethod
    def expand_query(query: str) -> str:
        if not query:
            return ""
        ql = query.lower()
        extras = [exp for k, exp in EMERGENCY_EXPANSIONS.items() if k in ql]
        return f"{query} {' '.join(extras)}" if extras else query

    @staticmethod
    def detect_domain_categories(query: str) -> Optional[List[str]]:
        ql = (query or "").lower()
        if any(k in ql for k in ["cháy", "khói", "pccc", "bình chữa cháy", "fire", "smoke", "wildfire"]):
            return ["02_pccc_cuu_nan_cuu_ho", "05_luat_quy_chuan_vietnam"]
        if any(k in ql for k in ["sơ cứu", "cấp cứu", "đuối nước", "bỏng", "ngộ độc", "điện giật", "gãy xương", "chảy máu", "cpr", "first aid", "drowning"]):
            return ["01_y_te_so_cuu", "03_so_cap_cuu_y_te"]
        if any(k in ql for k in ["tai nạn giao thông", "đường bộ", "đường sắt", "đường thủy", "traffic", "hóa chất"]):
            return ["04_tai_nan_giao_thong_hoa_chat", "04_an_toan_giao_thong"]
        if any(k in ql for k in ["luật ", "nghị định", "thông tư", "phòng thủ dân sự", "tcvn", "qcvn"]):
            return ["05_luat_quy_chuan_vietnam"]
        if any(k in ql for k in ["bão", "lũ", "ngập", "sạt lở", "động đất", "thiên tai", "flood", "hurricane", "earthquake", "landslide"]):
            return ["03_thien_tai_mua_lu", "01_phong_chong_thien_tai", "05_luat_quy_chuan_vietnam"]
        return None

    def _encode_queries(self, expanded_query: str) -> tuple[Optional[List[float]], Optional[List[float]]]:
        qwen_vec = self._qwen3_query_fn(expanded_query) if self._qwen3_query_fn else None
        e5_vec = self._e5_query_fn(expanded_query) if self._e5_query_fn else None

        if settings.ENABLE_LOCAL_QUERY_MODELS:
            if qwen_vec is None:
                try:
                    if self._qwen_embedder is None:
                        from src.embedding.text_embedder import Qwen3TextEmbedder

                        self._qwen_embedder = Qwen3TextEmbedder()
                    qwen_vec = self._qwen_embedder.embed_query(expanded_query)
                except Exception as exc:
                    logger.warning("Local Qwen3 query encoder unavailable: %s", exc)
            if e5_vec is None:
                try:
                    if self._e5_embedder is None:
                        from src.embedding.protocol_embedder import E5ProtocolEmbedder

                        self._e5_embedder = E5ProtocolEmbedder()
                    e5_vec = self._e5_embedder.embed_query(expanded_query)
                except Exception as exc:
                    logger.warning("Local E5 query encoder unavailable: %s", exc)
        return qwen_vec, e5_vec

    def _get_live_lexical_index(self) -> LexicalTfidfIndex:
        """Tạo Lexical index từ `all_chunks.json` hoặc trực tiếp từ các collection đang có trong ChromaDB."""
        if self._db_lexical_index is not None:
            return self._db_lexical_index
        if self.vs_config.all_chunks_path.exists():
            self._db_lexical_index = LexicalTfidfIndex(chunks_path=self.vs_config.all_chunks_path)
            return self._db_lexical_index

        docs_for_index: List[Dict[str, Any]] = []
        for cname in (self.text_collection_name, self.proto_collection_name):
            if self.manager.collection_exists(cname) and self.manager.count(cname) > 0:
                dump = self.manager.get_collection(cname).get(include=["documents", "metadatas"])
                for cid, doc, meta in zip(dump.get("ids", []), dump.get("documents", []), dump.get("metadatas", [])):
                    docs_for_index.append({"id": cid, "text": doc or "", "metadata": meta or {}})
        self._db_lexical_index = LexicalTfidfIndex(chunks=docs_for_index)
        return self._db_lexical_index

    def _query_lexical_and_contains(self, query: str, expanded_query: str, eff_cats: Optional[List[str]], language: Optional[str], top_k: int) -> List[RetrievalResult]:
        lex_idx = self._get_live_lexical_index()
        allowed_langs = [language] if language in ("vi", "en") else None
        lex_hits = lex_idx.search(expanded_query, top_k=max(20, top_k * 5), allowed_languages=allowed_langs)
        if not lex_hits and allowed_langs:
            lex_hits = lex_idx.search(expanded_query, top_k=max(20, top_k * 5))
        if eff_cats:
            prioritized = [h for h in lex_hits if h.metadata.get("category") in eff_cats]
            others = [h for h in lex_hits if h.metadata.get("category") not in eff_cats]
            return prioritized + others
        return lex_hits

    @staticmethod
    def _to_frontend_chunk(rank: int, item: RetrievalResult) -> Dict[str, Any]:
        meta = dict(item.metadata or {})
        rel_img = meta.get("image_rel_path", "")
        return {
            "rank": rank,
            "chunk_id": item.chunk_id,
            "content": item.document,
            "source": meta.get("source_file") or meta.get("source") or meta.get("title") or "Tài liệu chính thống",
            "institution": meta.get("institution", ""),
            "section": meta.get("section_path") or meta.get("section_title") or f"Trang {meta.get('page_idx', meta.get('page_start', 1))}",
            "page_start": meta.get("page_start", meta.get("page_idx", 1)),
            "page_end": meta.get("page_end", meta.get("page_idx", 1)),
            "language": meta.get("language", "vi"),
            "category": meta.get("category", ""),
            "source_url": meta.get("source_url", ""),
            "image_url": f"/static/mineru/{rel_img}" if rel_img else "",
            "caption": meta.get("caption", ""),
            "similarity_score": round(max(0.0, min(1.0, item.similarity)), 4),
            "rrf_score": round(item.rrf_score or item.final_score, 5),
            "collection": item.collection_name,
        }

    def search(
        self,
        query: str,
        domain_category: Optional[str] = None,
        language: Optional[str] = None,
        top_k: int = 4,
        k0: int = 40,
    ) -> List[Dict[str, Any]]:
        if not query or not query.strip():
            return []

        expanded = self.expand_query(query)
        qwen_vec, e5_vec = self._encode_queries(expanded)
        eff_cats = [domain_category] if domain_category else self.detect_domain_categories(query)

        where_filter = None
        if eff_cats and language in ("vi", "en"):
            where_filter = {"$and": [{"category": {"$in": eff_cats}}, {"language": language}]}
        elif eff_cats:
            where_filter = {"category": {"$in": eff_cats}}
        elif language in ("vi", "en"):
            where_filter = {"language": language}

        cand_k = max(20, top_k * 5)
        qwen_hits = self.retriever._safe_query(self.text_collection_name, qwen_vec, cand_k, where=where_filter)
        e5_hits = self.retriever._safe_query(self.proto_collection_name, e5_vec, cand_k, where=where_filter)
        lex_hits = self._query_lexical_and_contains(query, expanded, eff_cats, language, top_k=top_k)

        fused = weighted_rrf_fuse(
            channels=[
                (self.text_collection_name, qwen_hits, self.vs_config.dense_weight),
                (self.proto_collection_name, e5_hits, self.vs_config.dense_weight),
                ("lexical_tfidf", lex_hits, self.vs_config.lexical_weight),
            ],
            k0=k0,
            top_k=max(top_k, 16) if settings.ENABLE_RERANKER else top_k,
        )
        if settings.ENABLE_RERANKER and fused:
            try:
                if self._reranker is None:
                    from sentence_transformers import CrossEncoder

                    self._reranker = CrossEncoder(settings.RERANKER_MODEL, max_length=384)
                fused = blend_rerank_and_rrf(query, fused, self._reranker, top_k_rerank=len(fused), final_top_k=top_k)
            except Exception as exc:
                logger.warning("Cross-Encoder reranker unavailable (%s), keeping RRF ranking.", exc)
                fused = fused[:top_k]
        return [self._to_frontend_chunk(idx, item) for idx, item in enumerate(fused, start=1)]

    def search_images(self, query: str, top_k: int = 2) -> List[Dict[str, Any]]:
        if not query or not query.strip():
            return []
        expanded = self.expand_query(query)
        qwen_vec, _ = self._encode_queries(expanded)
        hits = self.retriever.query_images(qwen_vec, top_k=top_k) if qwen_vec else []
        if not hits and self.vs_config.image_chunks_path.exists():
            if self._image_lexical_index is None:
                import json

                img_records = json.loads(self.vs_config.image_chunks_path.read_text(encoding="utf-8"))
                self._image_lexical_index = LexicalTfidfIndex(chunks=img_records)
            hits = self._image_lexical_index.search(expanded, top_k=top_k)
        return [self._to_frontend_chunk(i, h) for i, h in enumerate(hits, start=1)]

    @staticmethod
    def format_rag_context_for_prompt(retrieved_chunks: List[Dict[str, Any]]) -> str:
        if not retrieved_chunks:
            return ""
        lines = [
            "### TÀI LIỆU CHÍNH THỐNG THAM CHIẾU (RAG GROUNDING CONTEXT):",
            "Mọi hướng dẫn quy trình, con số, tổng đài và căn cứ pháp lý PHẢI dựa trên các trích đoạn sau:",
        ]
        for ch in retrieved_chunks:
            inst = f" ({ch['institution']})" if ch.get("institution") else ""
            header = f"[{ch['source']}{inst} | {ch['section']} | Tr.{ch.get('page_start', 1)}-{ch.get('page_end', 1)}]"
            lines.append(f"\n{header}\n```text\n{ch['content']}\n```")
        lines.append("\n---\n")
        return "\n".join(lines)


rag_service = RAGService()
