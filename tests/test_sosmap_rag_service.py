"""End-to-end tests for MinerU cleaning, QA validation, chunking, RAGService & FastAPI endpoints."""

import json
import sys
from pathlib import Path
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts.preprocessing.clean_markdown import clean_markdown_text
from scripts.preprocessing.validate_cleaning import validate_cleaned_markdown
from scripts.chunking.chunking_engine import chunk_markdown_document
from scripts.chunking.build_image_chunks import build_image_chunks
from app.main import app
from app.services.rag_service import RAGService


def test_clean_validate_and_chunk_pipeline(tmp_path: Path):
    raw_md = (
        "# Quy trình PCCC nhà cao tầng\n"
        "<!-- page: 1 -->\n"
        "Mục lục .... 12\n"
        "<small><span class='docvortex-page-footnote'>Trang 1</span></small>\n"
        "![](images/local_dead.png)\n\n"
        "## Bước 1: Báo cháy và thoát nạn\n"
        "Gọi ngay 114, dùng khăn ẩm che mũi miệng, cúi thấp người di chuyển theo cầu thang bộ thoát nạn an toàn.\n\n"
        "| Bước | Hành động bắt buộc | Tuyệt đối tránh |\n"
        "|---|---|---|\n"
        "| 1 | Báo cháy và gọi 114 | Không đi thang máy |\n"
    )
    cleaned, stats = clean_markdown_text(raw_md)
    assert stats["removed_page_comments"] == 1
    assert stats["removed_toc_lines"] >= 1
    assert stats["removed_image_links"] == 1

    qa = validate_cleaned_markdown(cleaned)
    assert qa["passed"] is True

    chunks = chunk_markdown_document(cleaned, "VI_PCCC_114.md", category="02_pccc_cuu_nan_cuu_ho")
    assert len(chunks) >= 1
    assert chunks[0]["metadata"]["content_type"] == "protocol"
    assert chunks[0]["metadata"]["language"] == "vi"
    assert chunks[0]["metadata"]["token_count"] <= 750


def test_build_image_chunks_from_mineru_folder(tmp_path: Path):
    doc_dir = tmp_path / "mineru" / "01_y_te_so_cuu" / "VI_SO_CUU"
    (doc_dir / "images").mkdir(parents=True)
    img_file = doc_dir / "images" / "cpr_step1.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 1500)
    (doc_dir / "VI_SO_CUU.md").write_text("<!-- page: 3 -->\n![Ép tim CPR](images/cpr_step1.png)\n", encoding="utf-8")

    out = tmp_path / "image_chunks.json"
    recs = build_image_chunks(mineru_dir=tmp_path / "mineru", output_file=out)
    assert len(recs) == 1
    assert recs[0]["metadata"]["image_rel_path"] == "01_y_te_so_cuu/VI_SO_CUU/images/cpr_step1.png"
    assert "Ép tim CPR" in recs[0]["metadata"]["caption"]


def test_rag_service_search_and_fastapi_routes(tmp_path: Path):
    db_dir = tmp_path / "chromadb"
    svc = RAGService(chroma_dir=str(db_dir))
    coll = svc.manager.get_or_create_collection(svc.vs_config.qwen3)
    vec = [0.0] * 1024
    vec[0] = 1.0
    coll.upsert(
        ids=["test_med_01"],
        embeddings=[vec],
        documents=["Sơ cứu đuối nước: đưa nạn nhân lên bờ, gọi 115, không dốc ngược nạn nhân, thực hiện CPR nếu ngừng thở."],
        metadatas=[{"chunk_id": "test_med_01", "source_file": "VI_BYT_DUOI_NUOC.pdf", "category": "01_y_te_so_cuu", "language": "vi", "page_start": 5}],
    )
    svc.reload_collections()

    hits = svc.search("cách sơ cứu người bị đuối nước", language="vi", top_k=2)
    assert len(hits) == 1
    assert hits[0]["source"] == "VI_BYT_DUOI_NUOC.pdf"
    assert svc.get_stats()["collections"]["qwen3_text"] == 1

    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_stats = client.get("/api/knowledge/stats")
    assert r_stats.status_code == 200
    assert "qwen3_text" in r_stats.json()["collections"]

    r_chat = client.post("/api/tutor/chat", json={"prompt": "Xin chào!"})
    assert r_chat.status_code == 200
    assert "SOSMAP Emergency AI" in r_chat.json()["reply"]

    r_bad_up = client.post(
        "/api/knowledge/upload-curriculum",
        data={"language": "vi"},
        files={"file": ("payload.exe", b"MZ\x90\x00binary", "application/octet-stream")},
    )
    assert r_bad_up.status_code == 400

    r_bad_mm = client.post(
        "/api/tutor/multimodal-chat",
        data={"prompt": "Kiem tra anh", "language": "emergency_rag"},
        files=[("image_files", ("fake.png", b"not_a_real_image", "image/png"))],
    )
    assert r_bad_mm.status_code == 400
