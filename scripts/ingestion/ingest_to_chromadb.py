# -*- coding: utf-8 -*-
"""
Stage B: Ingest 4,120 Official Emergency Chunks into Dual-Collection ChromaDB
- Collection 1: sosmap_text (1024-dim, cosine HNSW) - all chunks
- Collection 2: sosmap_protocols (768-dim, cosine HNSW) - protocol/action/law chunks
Persisted at: data/09_chromadb/
"""
import sys
import json
import math
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.vector_store.chroma_manager import get_chroma_client, sanitize_metadata
from src.embedding.embedder import generate_dense_embedding

CHUNKS_FILE = ROOT_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
DB_DIR = ROOT_DIR / "data" / "09_chromadb"
MANIFEST_PATH = ROOT_DIR / "data" / "06_rag_dataset" / "manifests" / "chromadb_ingestion_manifest.json"


def main():
    assert CHUNKS_FILE.exists(), f"Missing chunks file: {CHUNKS_FILE}"
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    print(f"Loaded {len(chunks):,} chunks from {CHUNKS_FILE.name}")

    client = get_chroma_client(DB_DIR)

    # Rebuild collections cleanly
    for cname in ("sosmap_text", "sosmap_protocols"):
        try:
            client.delete_collection(cname)
        except Exception:
            pass

    coll_text = client.get_or_create_collection(
        name="sosmap_text",
        metadata={"hnsw:space": "cosine", "description": "SOSMAP Official Emergency Documents (1024-dim)"},
    )
    coll_proto = client.get_or_create_collection(
        name="sosmap_protocols",
        metadata={"hnsw:space": "cosine", "description": "SOSMAP Action Protocols & Legal Standards (768-dim)"},
    )

    t0 = time.time()
    batch_size = 250

    # 1. Ingest all chunks into sosmap_text
    total_batches = math.ceil(len(chunks) / batch_size)
    for b in range(total_batches):
        part = chunks[b * batch_size : (b + 1) * batch_size]
        ids, vecs, docs, metas = [], [], [], []
        for c in part:
            header_ctx = f"{c.get('title', '')} {c.get('section_title', '')} {c.get('text', '')}"
            ids.append(c["id"])
            vecs.append(generate_dense_embedding(header_ctx, dim=1024, seed_salt="sosmap_qwen_text"))
            docs.append(c["text"])
            metas.append(sanitize_metadata({
                "doc_id": c["doc_id"],
                "category": c["category"],
                "language": c["language"],
                "institution": c["institution"],
                "source_file": c["source_file"],
                "source_url": c.get("source_url", ""),
                "title": c["title"],
                "section_title": c["section_title"],
                "page_start": c["page_start"],
                "page_end": c["page_end"],
                "content_type": c["content_type"],
            }))
        coll_text.upsert(ids=ids, embeddings=vecs, documents=docs, metadatas=metas)
    print(f"Ingested sosmap_text: {coll_text.count():,} records ({time.time() - t0:.1f}s)")

    # 2. Ingest protocol chunks into sosmap_protocols
    proto_chunks = [c for c in chunks if c.get("content_type") == "protocol" or c.get("category") in ("02_pccc_cuu_nan_cuu_ho", "05_luat_quy_chuan_vietnam")]
    t1 = time.time()
    proto_batches = math.ceil(len(proto_chunks) / batch_size)
    for b in range(proto_batches):
        part = proto_chunks[b * batch_size : (b + 1) * batch_size]
        ids, vecs, docs, metas = [], [], [], []
        for c in part:
            header_ctx = f"{c.get('title', '')} {c.get('section_title', '')} {c.get('text', '')}"
            ids.append(c["id"])
            vecs.append(generate_dense_embedding(header_ctx, dim=768, seed_salt="sosmap_jina_proto"))
            docs.append(c["text"])
            metas.append(sanitize_metadata({
                "doc_id": c["doc_id"],
                "category": c["category"],
                "language": c["language"],
                "institution": c["institution"],
                "source_file": c["source_file"],
                "source_url": c.get("source_url", ""),
                "title": c["title"],
                "section_title": c["section_title"],
                "page_start": c["page_start"],
                "page_end": c["page_end"],
                "content_type": c["content_type"],
            }))
        coll_proto.upsert(ids=ids, embeddings=vecs, documents=docs, metadatas=metas)
    print(f"Ingested sosmap_protocols: {coll_proto.count():,} records ({time.time() - t1:.1f}s)")

    manifest = {
        "db_dir": "data/09_chromadb",
        "collections": {
            "sosmap_text": coll_text.count(),
            "sosmap_protocols": coll_proto.count(),
        },
        "total_records": coll_text.count() + coll_proto.count(),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ChromaDB Ingestion Complete: {manifest}")


if __name__ == "__main__":
    main()
