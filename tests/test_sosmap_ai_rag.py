# -*- coding: utf-8 -*-
"""
Comprehensive Automated Tests for SOSMAP AI Multimodal RAG System.
Run: py -3.11 -m pytest tests/test_sosmap_ai_rag.py -v
"""
import io
import sys
from pathlib import Path
from PIL import Image
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.main import app
from app.services.file_extractor import file_extractor, FileSecurityError
from app.services.image_extractor import image_extractor, ImageExtractorError
from app.services.query_synthesizer import query_synthesizer
from app.services.rag_service import rag_service


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(220, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_file_extractor_security_and_text():
    res = file_extractor.extract_file("Báo cáo sự cố ngập nước đường Nguyễn Huệ".encode("utf-8"), "../../evil/../report.txt")
    assert res["filename"] == "report.txt"
    assert "ngập nước" in res["raw_content"]

    for bad_bytes, bad_name in [
        (b"", "empty.txt"),
        (b"MZ\x90\x00evil", "payload.txt"),
        (b"hello", "malware.exe"),
    ]:
        try:
            file_extractor.extract_file(bad_bytes, bad_name)
            assert False, f"Expected FileSecurityError for {bad_name}"
        except FileSecurityError:
            pass


def test_image_extractor_validation():
    png_bytes = _make_png_bytes()
    ok, err, mime = image_extractor.validate_image(png_bytes, "scene.png")
    assert ok is True and err is None and mime == "image/png"

    ok_bad, _, _ = image_extractor.validate_image(b"not an image at all", "fake.png")
    assert ok_bad is False


def test_query_synthesizer_adaptive_gate():
    assert query_synthesizer.is_chitchat("Xin chào") is True
    assert query_synthesizer.is_chitchat("Cảm ơn bạn") is True
    assert query_synthesizer.is_chitchat("Sơ cứu người bị đuối nước thế nào?") is False
    assert query_synthesizer.is_chitchat("xin chào", files_data=[{"filename": "a.txt"}]) is False

    q = "Cháy chung cư xử lý sao?\n\n[Ngữ cảnh Bản đồ SOSMAP hiện tại]\nTọa độ tâm bản đồ: 10.77, 106.70"
    core = query_synthesizer.extract_core_search_query(q)
    assert "Ngữ cảnh Bản đồ" not in core
    assert "Cháy chung cư" in core


def test_rag_service_real_chromadb_retrieval():
    stats = rag_service.get_stats()
    assert stats["status"] == "ready"
    assert stats["collections"]["sosmap_text"] >= 4000
    assert stats["collections"]["sosmap_protocols"] >= 1500

    res_drown = rag_service.search("Sơ cứu người bị đuối nước", language="vi", top_k=3)
    assert len(res_drown) >= 1
    assert any(r["category"] == "03_so_cap_cuu_y_te" for r in res_drown)

    res_flood = rag_service.search("Flood evacuation safety", language="en", top_k=3)
    assert len(res_flood) >= 1
    assert any(r["category"] == "01_phong_chong_thien_tai" for r in res_flood)


def test_fastapi_endpoints_e2e():
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["rag_status"] == "ready"

    r_stats = client.get("/api/knowledge/stats")
    assert r_stats.status_code == 200
    assert r_stats.json()["total_records"] >= 6000

    r_cat = client.get("/api/knowledge/catalog")
    assert r_cat.status_code == 200
    assert r_cat.json()["total"] == 72

    r_chat = client.post("/api/tutor/chat", json={"prompt": "Sơ cứu người bị đuối nước đúng chuẩn y tế"})
    assert r_chat.status_code == 200
    body = r_chat.json()
    assert body["status"] == "success"
    assert len(body["sources"]) >= 1
    assert "115" in body["reply"] or "112" in body["reply"]

    r_mm = client.post(
        "/api/tutor/multimodal-chat",
        data={"prompt": "Kiểm tra tình huống cháy nổ từ hiện trường", "language": "fire_rescue"},
        files=[
            ("code_files", ("incident.txt", "Khói bốc lên ở tầng 4 chung cư".encode("utf-8"), "text/plain")),
            ("image_files", ("scene.png", _make_png_bytes(), "image/png")),
        ],
    )
    assert r_mm.status_code == 200
    mm_body = r_mm.json()
    assert mm_body["filesCount"] == 1
    assert mm_body["imagesCount"] == 1
    assert len(mm_body["sources"]) >= 1
