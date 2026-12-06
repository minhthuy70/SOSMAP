# -*- coding: utf-8 -*-
"""
Query Synthesizer & Adaptive RAG Gate for SOSMAP Emergency AI.
"""
import re
from typing import List, Dict, Any, Optional
from app.services.rag_service import rag_service

CHITCHAT_EXACT_REGEX = re.compile(
    r"^(?:"
    r"(?:alo|alô|hi|hello|hey|yo|xin\s+chào|chào)(?:\s+(?:bạn|ad|admin|bot|trợ\s+lý|ơi|ạ|nhé|nha))*|"
    r"(?:cảm\s+ơn|cám\s+ơn|thank|thanks|thank\s+you|ok|oke|okay|rõ\s+rồi|hiểu\s+rồi)(?:\s+(?:bạn|bot|nhiều|ạ))*|"
    r"(?:bạn|hệ\s+thống)\s+(?:là\s+ai|tên\s+gì|làm\s+được\s+gì)|"
    r"(?:tạm\s+biệt|bye|goodbye|test|testing)"
    r")$",
    re.IGNORECASE,
)

EMERGENCY_SIGNAL_REGEX = re.compile(
    r"(cháy|khói|nổ|pccc|114|115|113|112|sơ\s*cứu|cấp\s*cứu|đuối\s*nước|ngạt|bỏng|"
    r"ngộ\s*độc|điện\s*giật|gãy\s*xương|chảy\s*máu|bão|lũ|ngập|sạt\s*lở|động\s*đất|"
    r"thiên\s*tai|tai\s*nạn|giao\s*thông|cứu\s*nạn|cứu\s*hộ|thoát\s*nạn|luật|nghị\s*định|"
    r"fire|smoke|flood|drowning|earthquake|landslide|first\s*aid|cpr|emergency|hurricane|wildfire)",
    re.IGNORECASE,
)


class QuerySynthesizer:
    def __init__(self):
        self.max_search_query_chars = 260

    def is_chitchat(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        if files_data or images_data:
            return False
        clean = (prompt or "").strip()
        if not clean:
            return True
        if EMERGENCY_SIGNAL_REGEX.search(clean):
            return False
        norm = re.sub(r"[^\w\sàáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]", " ", clean.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        if not norm or CHITCHAT_EXACT_REGEX.match(norm):
            return True
        return False

    def detect_query_language(self, prompt: str = "") -> Optional[str]:
        if not prompt:
            return None
        vi_chars = re.search(r"[àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]", prompt.lower())
        if vi_chars:
            return "vi"
        if re.search(r"[a-zA-Z]{3,}", prompt):
            return "en"
        return None

    def extract_core_search_query(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        parts: List[str] = []
        if prompt and prompt.strip():
            # Strip appended map context block before vector search to avoid diluting embedding
            main_q = prompt.split("[Ngữ cảnh Bản đồ SOSMAP hiện tại]")[0].strip()
            parts.append(main_q[:180])
        if images_data:
            for img in images_data[:2]:
                txt = (img.get("extracted_text") or "").strip()
                if txt:
                    parts.append(txt[:120])
        if files_data:
            for f in files_data[:2]:
                txt = (f.get("raw_content") or "").strip()
                if txt:
                    parts.append(txt[:100])
        combined = " ".join(parts).strip()
        return combined[: self.max_search_query_chars]

    @staticmethod
    def build_unified_payload(
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None,
        rag_chunks: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        sections: List[str] = []
        if prompt and prompt.strip():
            sections.append(f"### CÂU HỎI / TÌNH HUỐNG TỪ NGƯỜI DÙNG:\n{prompt.strip()}")
        if files_data:
            for f in files_data:
                sections.append(f.get("formatted_markdown", ""))
        if images_data:
            for img in images_data:
                sections.append(
                    f"### PHÂN TÍCH HÌNH ẢNH HIỆN TRƯỜNG (`{img.get('filename', 'image')}`):\n"
                    f"{img.get('extracted_text', '')}"
                )
        rag_ctx = rag_service.format_rag_context_for_prompt(rag_chunks or [])
        if rag_ctx:
            sections.append(rag_ctx)

        return {
            "unified_context": "\n\n".join(sections),
            "rag_chunks": rag_chunks or [],
        }


query_synthesizer = QuerySynthesizer()
