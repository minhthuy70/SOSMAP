"""Unit tests for SOSMAP QuerySynthesizer adaptive RAG gate & map telemetry stripping."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.query_synthesizer import query_synthesizer


def test_is_chitchat_vs_emergency_queries():
    assert query_synthesizer.is_chitchat("Xin chào bạn!") is True
    assert query_synthesizer.is_chitchat("cảm ơn bạn") is True
    assert query_synthesizer.is_chitchat("Cách sơ cứu người bị đuối nước đúng chuẩn?") is False
    assert query_synthesizer.is_chitchat("Cháy chung cư thì thoát nạn sao?") is False
    assert query_synthesizer.is_chitchat("Hi", images_data=[{"filename": "a.png"}]) is False


def test_detect_language_and_strip_map_context():
    assert query_synthesizer.detect_query_language("Sơ cứu bỏng nước sôi") == "vi"
    assert query_synthesizer.detect_query_language("First aid for severe burns") == "en"

    raw_prompt = (
        "Hướng dẫn thoát nạn khi cháy nhà?\n\n"
        "[Ngữ cảnh Bản đồ SOSMAP hiện tại]:\n"
        "- Điểm gần nhất: Trạm 114 Quận 1 (10.77, 106.69)"
    )
    core = query_synthesizer.extract_core_search_query(prompt=raw_prompt)
    assert "Hướng dẫn thoát nạn khi cháy nhà?" in core
    assert "10.77, 106.69" not in core


def test_build_unified_payload_formats_citations():
    payload = query_synthesizer.build_unified_payload(
        prompt="Sơ cứu ngừng tim?",
        rag_chunks=[
            {
                "source": "VI_SO_CUU_BYT.pdf",
                "institution": "Bộ Y tế",
                "section": "CPR cơ bản",
                "page_start": 12,
                "page_end": 13,
                "content": "Ép ngực 30 lần và thổi ngạt 2 lần.",
            }
        ],
    )
    assert "TÀI LIỆU CHÍNH THỐNG THAM CHIẾU" in payload["unified_context"]
    assert "VI_SO_CUU_BYT.pdf" in payload["unified_context"]
