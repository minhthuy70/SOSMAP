"""Mock unit tests for SOSMAP ChromaDB Vector Store, Ingestion & Hybrid RRF."""

import json
import math
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.vector_store import (
    ChromaIngestionPipeline,
    ChromaManager,
    ChromaRetriever,
    CollectionConfig,
    LexicalTfidfIndex,
    VectorStoreConfig,
    VectorStoreValidator,
)


class _MockCollection:
    def __init__(self, name: str, metadata=None):
        self.name = name
        self.metadata = metadata or {"hnsw:space": "cosine"}
        self._records = {}

    def count(self):
        return len(self._records)

    def upsert(self, ids, embeddings, documents, metadatas):
        for cid, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
            self._records[cid] = {"embedding": emb, "document": doc, "metadata": meta}

    def get(self, ids=None, limit=None, include=None):
        include = include or []
        keys = ids if ids is not None else list(self._records.keys())
        if limit is not None:
            keys = keys[:limit]
        out = {"ids": []}
        for field in ("embeddings", "documents", "metadatas"):
            if field in include:
                out[field] = []
        for cid in keys:
            if cid in self._records:
                out["ids"].append(cid)
                if "embeddings" in out:
                    out["embeddings"].append(self._records[cid]["embedding"])
                if "documents" in out:
                    out["documents"].append(self._records[cid]["document"])
                if "metadatas" in out:
                    out["metadatas"].append(self._records[cid]["metadata"])
        return out

    def query(self, query_embeddings, n_results=5, where=None, include=None):
        qv = query_embeddings[0]
        scored = []
        for cid, rec in self._records.items():
            if where:
                ok = True
                for wk, wv in where.items():
                    if wk == "$and":
                        continue
                    if isinstance(wv, dict) and "$in" in wv:
                        if rec["metadata"].get(wk) not in wv["$in"]:
                            ok = False
                    elif rec["metadata"].get(wk) != wv:
                        ok = False
                if not ok:
                    continue
            rv = rec["embedding"]
            dot = sum(a * b for a, b in zip(qv, rv))
            nq = math.sqrt(sum(a * a for a in qv)) or 1.0
            nr = math.sqrt(sum(b * b for b in rv)) or 1.0
            dist = max(0.0, 1.0 - (dot / (nq * nr)))
            scored.append((dist, cid, rec))
        scored.sort(key=lambda x: x[0])
        top = scored[:n_results]
        return {
            "ids": [[x[1] for x in top]],
            "documents": [[x[2]["document"] for x in top]],
            "metadatas": [[x[2]["metadata"] for x in top]],
            "distances": [[x[0] for x in top]],
        }


class _MockChromaClient:
    def __init__(self):
        self._cols = {}

    def get_or_create_collection(self, name, metadata=None):
        if name not in self._cols:
            self._cols[name] = _MockCollection(name, metadata)
        return self._cols[name]

    def get_collection(self, name):
        return self._cols[name]

    def list_collections(self):
        return list(self._cols.values())

    def delete_collection(self, name):
        self._cols.pop(name, None)


def _unit_vec(dim: int, hot_idx: int) -> list[float]:
    v = [0.01] * dim
    v[hot_idx] = 1.0
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


def test_ingestion_resume_and_hybrid_rrf_retrieval(tmp_path: Path):
    chunks_path = tmp_path / "all_chunks.json"
    qwen_path = tmp_path / "qwen3.jsonl"
    e5_path = tmp_path / "e5.jsonl"
    img_path = tmp_path / "images.jsonl"

    chunks = [
        {"id": "c_med_01", "text": "Sơ cứu ngừng tim CPR ép ngực 30 lần thổi ngạt 2 lần.", "metadata": {"source_file": "med.md", "category": "01_y_te_so_cuu", "language": "vi"}},
        {"id": "c_fire_01", "text": "Thoát nạn cháy nhà cao tầng dùng thang bộ, không dùng thang máy.", "metadata": {"source_file": "fire.md", "category": "02_pccc_cuu_nan_cuu_ho", "language": "vi"}},
    ]
    chunks_path.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")

    qwen_path.write_text(json.dumps({"chunk_id": "c_med_01", "source_file": "med.md", "modality": "text", "vector": _unit_vec(16, 0)}) + "\n", encoding="utf-8")
    e5_path.write_text(json.dumps({"chunk_id": "c_fire_01", "source_file": "fire.md", "modality": "protocol", "vector": _unit_vec(8, 1)}) + "\n", encoding="utf-8")
    img_path.write_text(json.dumps({"chunk_id": "img_01", "source_file": "med.md", "modality": "image", "text": "Tư thế hồi sức tim phổi CPR", "vector": _unit_vec(16, 2), "metadata": {"image_rel_path": "01_y_te/med/images/cpr.png", "caption": "Sơ đồ CPR"}}) + "\n", encoding="utf-8")

    cfg = VectorStoreConfig(
        chroma_db_dir=tmp_path / "db",
        all_chunks_path=chunks_path,
        qwen3_vectors_path=qwen_path,
        e5_vectors_path=e5_path,
        book_images_vectors_path=img_path,
        reports_dir=tmp_path / "reports",
        ingestion_report_path=tmp_path / "reports" / "ingest.json",
        qwen3=CollectionConfig("qwen3_text", 16),
        e5_protocols=CollectionConfig("e5_protocols", 8),
        book_images=CollectionConfig("book_images", 16),
    )
    mgr = ChromaManager(cfg, client=_MockChromaClient())
    pipe = ChromaIngestionPipeline(cfg, chroma_manager=mgr)

    rep1 = pipe.run_all(resume=True)
    assert rep1["collections"]["qwen3_text"]["ingested_new"] == 1
    assert rep1["collections"]["e5_protocols"]["ingested_new"] == 1
    assert rep1["collections"]["book_images"]["ingested_new"] == 1

    # Second run skips already ingested IDs
    rep2 = pipe.run_all(resume=True)
    assert rep2["collections"]["qwen3_text"]["skipped_existing"] == 1

    val = VectorStoreValidator(mgr, cfg).validate_all()
    assert val["overall_status"] == "PASSED"

    retriever = ChromaRetriever(mgr, cfg, lexical_index=LexicalTfidfIndex(chunks_path=chunks_path))
    hits = retriever.hybrid_search("Thoát nạn cháy nhà cao tầng", qwen3_vector=_unit_vec(16, 3), e5_vector=_unit_vec(8, 1), top_k=2)
    assert hits[0].chunk_id == "c_fire_01"

    img_hits = retriever.query_images(_unit_vec(16, 2), top_k=1)
    assert img_hits[0].metadata["image_rel_path"] == "01_y_te/med/images/cpr.png"
