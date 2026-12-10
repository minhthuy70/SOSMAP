# -*- coding: utf-8 -*-
"""
Grounded Emergency AI Service for SOSMAP.
Uses Dual-Collection ChromaDB RAG + Gemini REST API (with Multi-Model resilience)
and RAG-Grounded Official Fallback when offline or no GEMINI_API_KEY is configured.
"""
import os
import asyncio
import logging
from typing import List, Dict, Any, Optional
import requests

from app.core.config import settings
from app.services.rag_service import rag_service
from app.services.query_synthesizer import query_synthesizer

logger = logging.getLogger("SOSMAPTutorService")

EMERGENCY_SYSTEM_PROMPTS = {
    "emergency_rag": (
        "Bạn là \"SOSMAP Emergency AI\" — Trợ lý Ứng phó Khẩn cấp & Cứu hộ dựa trên tài liệu chính thống "
        "(Bộ Y tế, Cục Cảnh sát PCCC & CNCH, Ban Chỉ đạo QG Phòng chống thiên tai, Hội Chữ thập đỏ, WHO, FEMA/Ready.gov, IFRC).\n"
        "NGUYÊN TẮC BẮT BUỘC:\n"
        "1. Luôn nhắc gọi ngay tổng đài khẩn cấp Việt Nam khi có nguy cơ đe dọa tính mạng: 112 (Tìm kiếm cứu nạn), 113 (Công an), 114 (PCCC & CNCH), 115 (Cấp cứu Y tế).\n"
        "2. Mọi hướng dẫn quy trình, liều lượng, bước sơ cứu và căn cứ pháp lý PHẢI bám sát [TÀI LIỆU CHÍNH THỐNG THAM CHIẾU]. Nêu rõ tên tài liệu nguồn.\n"
        "3. Tuyệt đối KHÔNG bịa số văn bản pháp luật, tên quyết định hoặc triệu chứng ngoài tài liệu.\n"
        "4. Trình bày ngắn gọn, rõ từng bước (Bước 1, Bước 2, Bước 3) và các điều KHÔNG ĐƯỢC LÀM."
    ),
    "first_aid": (
        "Bạn là Chuyên gia Sơ cấp cứu Ban đầu chuẩn Bộ Y tế Việt Nam, Trung tâm Cấp cứu 115, Hội Chữ thập đỏ & WHO/IFRC. "
        "Hướng dẫn từng bước an toàn, nhấn mạnh những việc KHÔNG ĐƯỢC LÀM (như không dốc ngược người đuối nước, không tự nắn xương gãy, không bôi kem đánh răng lên vết bỏng) và nhắc gọi 115."
    ),
    "fire_rescue": (
        "Bạn là Chuyên gia PCCC & Cứu nạn Cứu hộ (chuẩn Luật 55/2024/QH15, Cục Cảnh sát PCCC 114, USFA/FEMA). "
        "Ưu tiên thoát nạn an toàn qua cầu thang bộ, che mũi miệng bằng khăn ẩm, cúi thấp tránh khói độc, tuyệt đối không đi thang máy."
    ),
    "disaster_ops": (
        "Bạn là Chuyên gia Phòng chống Thiên tai & Điều phối Cứu nạn (chuẩn Ban Chỉ đạo QG PCTT, 112, FEMA/Ready.gov). "
        "Hướng dẫn ứng phó bão, lũ lụt, ngập úng, sạt lở đất và phân tích bối cảnh bản đồ sự cố SOSMAP."
    ),
}


class TutorService:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        self.model_name = settings.GEMINI_MODEL or "gemini-3.5-flash-lite"

    def _call_gemini_rest(self, system_prompt: str, user_content: str, model_name: str, timeout_s: int = 22) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_content}]}],
            "generationConfig": {"temperature": 0.2, "topP": 0.95, "maxOutputTokens": 2048},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        if not text:
            raise ValueError("Empty Gemini response")
        return text

    @staticmethod
    def _build_chitchat_response() -> Dict[str, Any]:
        return {
            "reply": (
                "Chào bạn! Mình là **SOSMAP Emergency AI** — trợ lý tra cứu quy trình ứng phó khẩn cấp, sơ cấp cứu, PCCC và phòng chống thiên tai dựa trên **72 tài liệu PDF chính thống**.\n\n"
                "**Tổng đài Khẩn cấp Việt Nam:** `112` (Tìm kiếm cứu nạn) • `113` (Công an) • `114` (PCCC & CNCH) • `115` (Cấp cứu Y tế).\n\n"
                "Bạn hãy mô tả tình huống, hoặc đính kèm ảnh hiện trường / tài liệu để mình tra cứu và hướng dẫn chi tiết nhé!"
            ),
            "sources": [],
            "follow_ups": [
                "Quy trình thoát nạn khi cháy nhà cao tầng (114)?",
                "Sơ cứu người bị đuối nước đúng chuẩn Bộ Y tế (115)?",
                "Kỹ năng ứng phó ngập lụt và sạt lở đất (112)?",
            ],
        }

    @staticmethod
    def _format_sources(rag_chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        formatted = []
        for c in rag_chunks:
            item = {
                "content": c.get("content", ""),
                "source": c.get("source", "Tài liệu chính thống"),
                "institution": c.get("institution", ""),
                "section": f"{c.get('section', '')} (Tr.{c.get('page_start', 1)})".strip(),
                "language": c.get("language", "vi"),
                "similarity_score": c.get("similarity_score", 0.85),
                "source_url": c.get("source_url", ""),
            }
            if c.get("image_url"):
                item["image_url"] = c["image_url"]
                item["caption"] = c.get("caption", "")
            formatted.append(item)
        return formatted

    def _build_rag_grounded_fallback(
        self,
        prompt: str,
        rag_chunks: List[Dict[str, Any]],
        files_data: List[Dict[str, Any]],
        images_data: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        sections: List[str] = []
        sections.append("### 🛡️ Kết quả Tra cứu Trực tiếp từ Kho Tài liệu Chính thống (ChromaDB RAG)\n")

        if images_data:
            for img in images_data:
                sections.append(f"📷 **Ảnh hiện trường (`{img.get('filename')}`):** {img.get('extracted_text', '')}\n")
        if files_data:
            for f in files_data:
                sections.append(f"📄 **Tệp đính kèm (`{f.get('filename')}`):** Đã đọc {f.get('line_count', 0)} dòng.\n")

        if rag_chunks:
            sections.append("📖 **Các trích đoạn chính thống phù hợp nhất với yêu cầu của bạn:**")
            for idx, ch in enumerate(rag_chunks[:3], start=1):
                inst = f" — {ch['institution']}" if ch.get("institution") else ""
                excerpt = (ch.get("content") or "").strip()[:550].replace("\n", " ")
                sections.append(
                    f"\n**{idx}. [{ch.get('source')}{inst} | {ch.get('section')} | Trang {ch.get('page_start', 1)}]**\n"
                    f"> {excerpt}..."
                )
        else:
            sections.append(
                "Hiện chưa tìm thấy đoạn khớp trực tiếp trong kho vector cho câu hỏi này. "
                "Hãy mô tả rõ hơn tình huống (ví dụ: cháy nổ, đuối nước, bỏng, gãy xương, ngập lụt, tai nạn giao thông)."
            )

        sections.append(
            "\n---\n⚠️ **Lưu ý khẩn cấp:** Nếu có người bị thương nặng, cháy lớn hoặc nguy hiểm tính mạng, "
            "hãy gọi ngay **112** (Cứu nạn), **113** (Công an), **114** (PCCC), hoặc **115** (Cấp cứu Y tế)."
        )

        return {
            "reply": "\n".join(sections),
            "sources": self._format_sources(rag_chunks),
            "follow_ups": [
                "Tóm tắt các bước cần làm ngay lập tức theo tài liệu trên",
                "Những điều tuyệt đối không được làm trong tình huống này?",
                "Quy định hoặc tổng đài liên hệ hỗ trợ khẩn cấp tại Việt Nam",
            ],
        }

    async def generate_response(
        self,
        prompt: str = "",
        persona: Optional[str] = "emergency_rag",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        files_data = files_data or []
        images_data = images_data or []

        if query_synthesizer.is_chitchat(prompt=prompt, files_data=files_data, images_data=images_data):
            return self._build_chitchat_response()

        search_q = query_synthesizer.extract_core_search_query(
            prompt=prompt, files_data=files_data, images_data=images_data
        )
        lang_hint = query_synthesizer.detect_query_language(search_q)
        rag_chunks = await asyncio.to_thread(
            rag_service.search,
            query=search_q,
            language=lang_hint,
            top_k=settings.RAG_TOP_K or 4,
            k0=settings.RAG_RRF_K0 or 40,
        )
        image_hits = await asyncio.to_thread(
            rag_service.search_images,
            query=search_q,
            top_k=2,
        )
        all_sources = rag_chunks + image_hits

        payload = query_synthesizer.build_unified_payload(
            prompt=prompt,
            files_data=files_data,
            images_data=images_data,
            rag_chunks=rag_chunks,
        )

        api_key = self.api_key or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        if api_key:
            self.api_key = api_key
            sys_prompt = EMERGENCY_SYSTEM_PROMPTS.get(persona or "emergency_rag", EMERGENCY_SYSTEM_PROMPTS["emergency_rag"])
            candidates = [self.model_name]
            for alt in ("gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-flash-latest"):
                if alt not in candidates:
                    candidates.append(alt)

            for m_name in candidates:
                try:
                    reply_text = await asyncio.to_thread(
                        self._call_gemini_rest,
                        sys_prompt,
                        payload["unified_context"],
                        m_name,
                        20,
                    )
                    return {
                        "reply": reply_text,
                        "sources": self._format_sources(all_sources),
                        "follow_ups": [
                            "Các bước xử lý chi tiết tiếp theo theo tài liệu chuẩn?",
                            "Những sai lầm thường gặp cần tránh trong tình huống này?",
                            "Dấu hiệu nguy kịch cần chuyển cấp cứu 115 ngay?",
                        ],
                    }
                except Exception as e:
                    logger.warning(f"Gemini model {m_name} failed ({e}), trying fallback...")

        return self._build_rag_grounded_fallback(prompt, all_sources, files_data, images_data)


tutor_service = TutorService()
