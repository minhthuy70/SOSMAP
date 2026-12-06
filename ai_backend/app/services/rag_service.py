# -*- coding: utf-8 -*-
"""
Dual-Collection Hybrid RAG Service for SOSMAP Emergency AI
Combines:
  - Dense cosine similarity search across sosmap_text (1024-dim) & sosmap_protocols (768-dim)
  - Lexical keyword match boost (where_document $contains) for exact Vietnamese/English legal & medical terms
  - Reciprocal Rank Fusion (RRF) + optional category/language filtering with relaxed fallback
"""
import sys
import re
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.vector_store.chroma_manager import get_chroma_client
from src.embedding.embedder import generate_dense_embedding, normalize_text_tokens
from app.core.config import settings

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
    "giao thông": "trật tự an toàn giao thông đường bộ đường sắt đường thủy cứu nạn",
    "fire": "home fire escape smoke alarm evacuation wildfire USFA",
    "flood": "flood safety evacuation turn around don't drown Ready.gov",
    "drowning": "drowning prevention resuscitation water safety CPR WHO",
    "first aid": "first aid resuscitation bleeding burns fractures IFRC",
}


def extract_keywords(query: str) -> tuple[List[str], List[str]]:
    """Return (compound_phrases, unigram_keywords) prioritizing domain-salient terms."""
    tokens = normalize_text_tokens(query)
    stop_extra = {"người", "đúng", "chuẩn", "cách", "làm", "sao", "nào", "nên", "cần", "phải", "hướng", "dẫn", "quy", "trình", "bị"}
    phrases: List[str] = []
    unigrams: List[str] = []
    seen_p, seen_u = set(), set()
    for t in tokens:
        if "_" in t:
            phrase = t.replace("_", " ")
            parts = phrase.split()
            if all(p not in stop_extra and len(p) >= 2 for p in parts) and phrase not in seen_p:
                seen_p.add(phrase)
                phrases.append(phrase)
        elif len(t) >= 3 and t not in stop_extra and t not in seen_u:
            seen_u.add(t)
            unigrams.append(t)
    return phrases[:5], unigrams[:6]


class RAGService:
    def __init__(self, chroma_dir: Optional[str] = None):
        self.base_dir = ROOT_DIR
        dir_setting = chroma_dir or settings.CHROMA_DB_DIR
        path_obj = Path(dir_setting)
        self.chroma_dir = path_obj.resolve() if path_obj.is_absolute() else (self.base_dir / path_obj).resolve()

        self.text_collection_name = "sosmap_text"
        self.proto_collection_name = "sosmap_protocols"
        self._client = None
        self._coll_text = None
        self._coll_proto = None

    def _get_client(self):
        if self._client is None:
            self._client = get_chroma_client(self.chroma_dir)
        return self._client

    def _get_collections(self):
        if self._coll_text is not None or self._coll_proto is not None:
            return self._coll_text, self._coll_proto
        client = self._get_client()
        try:
            self._coll_text = client.get_collection(self.text_collection_name)
        except Exception as e:
            logger.warning(f"Collection '{self.text_collection_name}' not ready: {e}")
            self._coll_text = None
        try:
            self._coll_proto = client.get_collection(self.proto_collection_name)
        except Exception as e:
            logger.warning(f"Collection '{self.proto_collection_name}' not ready: {e}")
            self._coll_proto = None
        return self._coll_text, self._coll_proto

    def reload_collections(self):
        self._coll_text = None
        self._coll_proto = None
        return self._get_collections()

    def get_stats(self) -> Dict[str, Any]:
        coll_text, coll_proto = self._get_collections()
        text_count = coll_text.count() if coll_text else 0
        proto_count = coll_proto.count() if coll_proto else 0
        total = text_count + proto_count
        return {
            "status": "ready" if total > 0 else "empty",
            "db_path": str(self.chroma_dir),
            "total_records": total,
            "collections": {
                "sosmap_text": text_count,
                "sosmap_protocols": proto_count,
                # Compatibility aliases with ai-coding-tutor frontend
                "qwen3_text": text_count,
                "jina_code": proto_count,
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
            return ["03_so_cap_cuu_y_te"]
        if any(k in ql for k in ["tai nạn giao thông", "đường bộ", "đường sắt", "đường thủy", "traffic"]):
            return ["04_an_toan_giao_thong"]
        if any(k in ql for k in ["luật ", "nghị định", "thông tư", "phòng thủ dân sự"]):
            return ["05_luat_quy_chuan_vietnam", "04_an_toan_giao_thong"]
        if any(k in ql for k in ["bão", "lũ", "ngập", "sạt lở", "động đất", "thiên tai", "flood", "hurricane", "earthquake", "landslide"]):
            return ["01_phong_chong_thien_tai", "05_luat_quy_chuan_vietnam"]
        return None

    def search(
        self,
        query: str,
        domain_category: Optional[str] = None,
        language: Optional[str] = None,
        top_k: int = 4,
        k0: int = 60,
    ) -> List[Dict[str, Any]]:
        if not query or not query.strip():
            return []

        coll_text, coll_proto = self._get_collections()
        if not coll_text and not coll_proto:
            return []

        expanded = self.expand_query(query)
        vec_text = generate_dense_embedding(expanded, dim=1024, seed_salt="sosmap_qwen_text")
        vec_proto = generate_dense_embedding(expanded, dim=768, seed_salt="sosmap_jina_proto")

        eff_cats = [domain_category] if domain_category else self.detect_domain_categories(query)
        where_filter = None
        if eff_cats and language in ("vi", "en"):
            where_filter = {"$and": [{"category": {"$in": eff_cats}}, {"language": language}]}
        elif eff_cats:
            where_filter = {"category": {"$in": eff_cats}}
        elif language in ("vi", "en"):
            where_filter = {"language": language}

        cand_k = max(20, top_k * 5)
        scores: Dict[str, float] = {}
        doc_map: Dict[str, Dict[str, Any]] = {}

        def _query_coll(coll, vec, coll_name: str, use_filter):
            if not coll:
                return
            try:
                kw = {"query_embeddings": [vec], "n_results": cand_k, "include": ["documents", "metadatas", "distances"]}
                if use_filter:
                    kw["where"] = use_filter
                res = coll.query(**kw)
                if use_filter and (not res.get("ids") or not res["ids"][0]):
                    kw.pop("where", None)
                    res = coll.query(**kw)
            except Exception:
                res = coll.query(query_embeddings=[vec], n_results=cand_k, include=["documents", "metadatas", "distances"])

            for rank, (cid, doc, meta, dist) in enumerate(
                zip(
                    res.get("ids", [[]])[0],
                    res.get("documents", [[]])[0],
                    res.get("metadatas", [[]])[0],
                    res.get("distances", [[]])[0],
                ),
                start=1,
            ):
                scores[cid] = scores.get(cid, 0.0) + (1.0 / (k0 + rank))
                if cid not in doc_map:
                    doc_map[cid] = {
                        "chunk_id": cid,
                        "content": doc or "",
                        "metadata": meta or {},
                        "best_distance": float(dist),
                        "collection": coll_name,
                    }
                else:
                    doc_map[cid]["best_distance"] = min(doc_map[cid]["best_distance"], float(dist))

        _query_coll(coll_text, vec_text, self.text_collection_name, where_filter)
        _query_coll(coll_proto, vec_proto, self.proto_collection_name, where_filter)

        # Hybrid Lexical Boost: prioritize exact compound phrases & domain-filtered keyword hits
        phrases, kws = extract_keywords(query)
        contains_op = "$contains"
        if coll_text and (phrases or kws):
            lex_terms = phrases + kws[:4]
            for term in lex_terms:
                try:
                    lex_kw = {"where_document": {contains_op: term}, "limit": 12, "include": ["documents", "metadatas"]}
                    if eff_cats and language in ("vi", "en"):
                        lex_kw["where"] = {"$and": [{"category": {"$in": eff_cats}}, {"language": language}]}
                    elif eff_cats:
                        lex_kw["where"] = {"category": {"$in": eff_cats}}
                    elif language in ("vi", "en"):
                        lex_kw["where"] = {"language": language}
                    lr = coll_text.get(**lex_kw)
                    if not lr.get("ids") and "where" in lex_kw:
                        lex_kw.pop("where")
                        lr = coll_text.get(**lex_kw)
                    for cid, cdoc, cm in zip(lr.get("ids", []), lr.get("documents", []), lr.get("metadatas", [])):
                        doc_l = (cdoc or "").lower()
                        phrase_hits = sum(1 for p in phrases if p in doc_l)
                        uni_hits = sum(1 for k in kws if k in doc_l)
                        cat_bonus = 0.015 if (eff_cats and (cm or {}).get("category") in eff_cats) else 0.0
                        lex_boost = (0.025 * phrase_hits) + (0.008 * uni_hits) + cat_bonus
                        scores[cid] = scores.get(cid, 0.0) + lex_boost
                        if cid not in doc_map:
                            doc_map[cid] = {
                                "chunk_id": cid,
                                "content": cdoc or "",
                                "metadata": cm or {},
                                "best_distance": max(0.12, 0.42 - 0.06 * phrase_hits - 0.03 * uni_hits),
                                "collection": self.text_collection_name,
                            }
                except Exception:
                    pass

        sorted_cids = sorted(scores.keys(), key=lambda c: (-scores[c], doc_map[c]["best_distance"], c))
        results: List[Dict[str, Any]] = []
        for rank, cid in enumerate(sorted_cids[:top_k], start=1):
            item = doc_map[cid]
            meta = item["metadata"]
            cos_dist = item["best_distance"]
            sim = max(0.0, min(1.0, 1.0 - (cos_dist / 2.0)))
            results.append({
                "rank": rank,
                "chunk_id": cid,
                "content": item["content"],
                "source": meta.get("source_file") or meta.get("title") or "Tài liệu chính thống",
                "institution": meta.get("institution", ""),
                "section": meta.get("section_title") or f"Trang {meta.get('page_start', 1)}",
                "page_start": meta.get("page_start", 1),
                "page_end": meta.get("page_end", 1),
                "language": meta.get("language", "vi"),
                "category": meta.get("category", ""),
                "source_url": meta.get("source_url", ""),
                "similarity_score": round(sim, 4),
                "rrf_score": round(scores[cid], 5),
                "collection": item["collection"],
            })
        return results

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
