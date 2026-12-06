# -*- coding: utf-8 -*-
"""Knowledge Management & Official Document Ingestion Router."""
import sys
import json
import re
import uuid
import logging
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.embedding.embedder import generate_dense_embedding
from src.vector_store.chroma_manager import get_chroma_client, sanitize_metadata
from app.core.config import settings
from app.services.file_extractor import file_extractor
from app.services.rag_service import rag_service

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
    docs = json.loads(cat_path.read_text(encoding="utf-8"))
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
    extracted = file_extractor.extract_file(raw, file.filename)
    text = extracted.get("raw_content", "")
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không trích xuất được nội dung văn bản từ tệp.")

    chunks = _split_chunks(text)
    if not chunks:
        chunks = [text[:1200]]

    chroma_path = Path(settings.CHROMA_DB_DIR)
    if not chroma_path.is_absolute():
        chroma_path = (ROOT_DIR / chroma_path).resolve()

    client = get_chroma_client(chroma_path)
    coll_text = client.get_or_create_collection("sosmap_text", metadata={"hnsw:space": "cosine"})
    coll_proto = client.get_or_create_collection("sosmap_protocols", metadata={"hnsw:space": "cosine"})

    doc_uid = uuid.uuid4().hex[:8]
    ids_t, vecs_t, docs_t, metas_t = [], [], [], []
    for idx, ch in enumerate(chunks, start=1):
        cid = f"UPLOAD_{doc_uid}_{idx:04d}"
        ids_t.append(cid)
        vecs_t.append(generate_dense_embedding(f"{topic} {ch}", dim=1024, seed_salt="sosmap_qwen_text"))
        docs_t.append(ch)
        metas_t.append(sanitize_metadata({
            "doc_id": f"UPLOAD_{doc_uid}",
            "category": "uploaded_official",
            "language": language,
            "institution": topic or "Người quản trị SOSMAP",
            "source_file": extracted["filename"],
            "title": extracted["filename"],
            "section_title": topic or "Tài liệu bổ sung",
            "page_start": 1,
            "page_end": 1,
            "content_type": "guideline",
        }))
    coll_text.upsert(ids=ids_t, embeddings=vecs_t, documents=docs_t, metadatas=metas_t)

    if target_collection in ("auto", "protocols", "sosmap_protocols"):
        vecs_p = [generate_dense_embedding(f"{topic} {ch}", dim=768, seed_salt="sosmap_jina_proto") for ch in chunks]
        coll_proto.upsert(ids=ids_t, embeddings=vecs_p, documents=docs_t, metadatas=metas_t)

    rag_service.reload_collections()
    stats = rag_service.get_stats()
    return {
        "status": "success",
        "message": f"Đã bóc tách và nạp thành công {len(chunks)} chunks từ '{extracted['filename']}'.",
        "filename": extracted["filename"],
        "chunks_created": len(chunks),
        "total_records": stats["total_records"],
    }
