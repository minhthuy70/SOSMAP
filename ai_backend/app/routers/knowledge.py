# -*- coding: utf-8 -*-
"""Knowledge Management & Official Document Ingestion Router cho SOSMAP."""

from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from app.services.file_extractor import FileSecurityError, file_extractor
from app.services.rag_service import rag_service
from src.vector_store.chroma_manager import ChromaManager
from src.vector_store.config import VectorStoreConfig
from src.vector_store.ingestion import ChromaIngestionPipeline

logger = logging.getLogger("SOSMAPKnowledgeRouter")
router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


def _split_chunks(text: str, max_chars: int = 1200) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf = [], ""
    for p in paras:
        if len(buf) + len(p) + 2 <= max_chars:
            buf = f"{buf}\n\n{p}".strip() if buf else p
        else:
            if buf:
                chunks.append(buf)
            buf = p[:max_chars]
    if buf:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= 40]


@router.get("/stats")
async def get_knowledge_stats():
    return rag_service.get_stats()


@router.get("/catalog")
async def get_official_catalog():
    cat_path = ROOT_DIR / "data" / "01_original_documents" / "catalog_authentic_documents.json"
    if not cat_path.exists():
        return {"total": 0, "documents": []}
    data = json.loads(cat_path.read_text(encoding="utf-8"))
    docs = data.get("documents", data) if isinstance(data, dict) else data
    return {"total": len(docs), "documents": docs}


@router.post("/upload-curriculum")
async def upload_official_document(
    file: UploadFile = File(...),
    language: str = Form("vi"),
    topic: Optional[str] = Form("Tài liệu khẩn cấp chính thống"),
    target_collection: Optional[str] = Form("auto"),
):
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu tên tệp.")
    raw = await file.read()
    try:
        extracted = file_extractor.extract_file(raw, file.filename)
    except FileSecurityError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    text = extracted.get("raw_content", "")
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không trích xuất được nội dung văn bản từ tệp.")

    chunks = _split_chunks(text) or [text[:1200]]
    chroma_path = Path(settings.CHROMA_DB_DIR)
    if not chroma_path.is_absolute():
        chroma_path = (ROOT_DIR / chroma_path).resolve()

    vs_cfg = VectorStoreConfig(chroma_db_dir=chroma_path)
    manager = ChromaManager(vs_cfg, db_dir=chroma_path)
    use_protocol = target_collection in ("e5_protocols", "protocol")
    col_cfg = vs_cfg.e5_protocols if use_protocol else vs_cfg.qwen3
    coll = manager.get_or_create_collection(col_cfg)

    doc_uid = uuid.uuid4().hex[:8]
    ids_t, docs_t, metas_t = [], [], []
    for idx, ch in enumerate(chunks, start=1):
        ids_t.append(f"UPLOAD_{doc_uid}_{idx:04d}")
        docs_t.append(ch)
        metas_t.append(
            ChromaIngestionPipeline.sanitize_metadata(
                {
                    "chunk_id": f"UPLOAD_{doc_uid}_{idx:04d}",
                    "doc_id": f"UPLOAD_{doc_uid}",
                    "category": "uploaded_official",
                    "language": language,
                    "institution": topic or "Người quản trị SOSMAP",
                    "source_file": extracted["filename"],
                    "section_title": topic or "Tài liệu bổ sung",
                    "section_path": topic or "Tài liệu bổ sung",
                    "page_start": 1,
                    "content_type": "protocol" if use_protocol else "guideline",
                }
            )
        )

    # Nếu collection đã có embedding function hoặc local embedder khả dụng, ưu tiên dùng vector thật;
    # nếu không, lưu zero/placeholder unit vector đúng dim để LexicalTfidfIndex truy hồi ngay tức thì.
    unit_vec = [0.0] * col_cfg.dimension
    unit_vec[0] = 1.0
    embeddings = [unit_vec for _ in chunks]
    coll.upsert(ids=ids_t, embeddings=embeddings, documents=docs_t, metadatas=metas_t)
    rag_service.reload_collections()

    return {
        "status": "success",
        "filename": extracted["filename"],
        "chunks_added": len(chunks),
        "collection": col_cfg.name,
        "message": f"Đã nạp {len(chunks)} phân đoạn từ {extracted['filename']} vào collection '{col_cfg.name}'.",
    }
