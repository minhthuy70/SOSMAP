"""
ChromaDB Ingestion Pipeline Module (Offline JSONL -> Persistent ChromaDB).
Không tải model/tokenizer khi ingest để đảm bảo tốc độ và độ ổn định.
"""

from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .chroma_manager import ChromaManager
from .config import CollectionConfig, VectorStoreConfig

logger = logging.getLogger("sosmap.ingestion")


class IngestionError(Exception):
    """Lỗi không thể phục hồi trong quá trình nạp dữ liệu vào ChromaDB."""


class ChromaIngestionPipeline:
    """Nạp các file JSONL pre-computed vectors vào ChromaDB với sanitize metadata & resume idempotent."""

    def __init__(
        self,
        config: Optional[VectorStoreConfig] = None,
        chroma_manager: Optional[ChromaManager] = None,
    ):
        self.config = config or VectorStoreConfig()
        self.manager = chroma_manager or ChromaManager(self.config)
        self._chunks_map: Optional[Dict[str, Dict[str, Any]]] = None

    def load_chunks_map(self) -> Dict[str, Dict[str, Any]]:
        if self._chunks_map is None:
            chunks_path = Path(self.config.all_chunks_path)
            if not chunks_path.exists():
                self._chunks_map = {}
                return self._chunks_map
            data = json.loads(chunks_path.read_text(encoding="utf-8"))
            self._chunks_map = {c["id"]: c for c in data}
        return self._chunks_map

    @staticmethod
    def sanitize_metadata(raw_meta: Dict[str, Any]) -> Dict[str, Any]:
        """ChromaDB chỉ chấp nhận str, int, float, bool; list/dict được serialize JSON."""
        clean: Dict[str, Any] = {}
        for k, v in raw_meta.items():
            if v is None:
                continue
            if isinstance(v, (str, int, float, bool)):
                clean[k] = v
            elif isinstance(v, (list, dict)):
                clean[k] = json.dumps(v, ensure_ascii=False)
            else:
                clean[k] = str(v)
        return clean

    @staticmethod
    def validate_record(rec: Dict[str, Any], expected_dim: int) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        cid = rec.get("chunk_id")
        if not cid:
            errors.append("Missing chunk_id")
        vec = rec.get("vector")
        if not vec or not isinstance(vec, list):
            errors.append("Vector is missing or not a list")
            return False, errors
        if len(vec) != expected_dim:
            errors.append(f"Dimension mismatch: {len(vec)} != {expected_dim}")
        if any(math.isnan(x) or math.isinf(x) for x in vec):
            errors.append("Vector contains NaN or Inf values")
        return len(errors) == 0, errors

    def get_existing_ids(self, collection_name: str) -> Set[str]:
        try:
            coll = self.manager.get_collection(collection_name)
            existing = coll.get(include=[])
            return set(existing.get("ids", []))
        except Exception:
            return set()

    @staticmethod
    def resolve_vector_files(jsonl_path: Path) -> List[Path]:
        """Resolve monolithic vector JSONL or sharded `<stem>_part*.jsonl` files."""
        jsonl_path = Path(jsonl_path)
        shards = sorted(jsonl_path.parent.glob(f"{jsonl_path.stem}_part*.jsonl")) if jsonl_path.parent.exists() else []
        if shards:
            return shards
        if jsonl_path.exists():
            return [jsonl_path]
        return []

    def ingest_jsonl(
        self,
        jsonl_path: Path,
        collection_cfg: CollectionConfig,
        resume: bool = True,
        reset: bool = False,
    ) -> Dict[str, Any]:
        jsonl_path = Path(jsonl_path)
        vector_files = self.resolve_vector_files(jsonl_path)
        if not vector_files:
            raise FileNotFoundError(f"Không tìm thấy file vector JSONL: {jsonl_path}")

        coll = (
            self.manager.reset_collection(collection_cfg)
            if reset
            else self.manager.get_or_create_collection(collection_cfg)
        )
        existing_ids = self.get_existing_ids(collection_cfg.name) if (resume and not reset) else set()
        chunks_map = self.load_chunks_map()

        t0 = time.time()
        ids_buf: List[str] = []
        embs_buf: List[List[float]] = []
        docs_buf: List[str] = []
        metas_buf: List[Dict[str, Any]] = []
        ingested = 0
        skipped = 0
        failed = 0

        def flush():
            nonlocal ingested
            if not ids_buf:
                return
            coll.upsert(ids=ids_buf, embeddings=embs_buf, documents=docs_buf, metadatas=metas_buf)
            ingested += len(ids_buf)
            ids_buf.clear()
            embs_buf.clear()
            docs_buf.clear()
            metas_buf.clear()

        for vf in vector_files:
            with vf.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    cid = rec.get("chunk_id")
                    if resume and cid in existing_ids:
                        skipped += 1
                        continue
                    ok, _ = self.validate_record(rec, collection_cfg.dimension)
                    if not ok:
                        failed += 1
                        continue
                    chunk_obj = chunks_map.get(cid, {})
                    doc_text = chunk_obj.get("text") or rec.get("text") or rec.get("content_preview") or ""
                    merged_meta = dict(chunk_obj.get("metadata", {}))
                    merged_meta.update(rec.get("metadata") or {})
                    merged_meta.setdefault("chunk_id", cid)
                    merged_meta.setdefault("source_file", rec.get("source_file", ""))
                    merged_meta.setdefault("section_path", rec.get("section_path", ""))
                    merged_meta.setdefault("modality", rec.get("modality", "text"))

                    ids_buf.append(cid)
                    embs_buf.append(rec["vector"])
                    docs_buf.append(doc_text)
                    metas_buf.append(self.sanitize_metadata(merged_meta))
                    if len(ids_buf) >= self.config.batch_size:
                        flush()
        flush()

        return {
            "collection": collection_cfg.name,
            "ingested_new": ingested,
            "skipped_existing": skipped,
            "failed": failed,
            "total_in_collection": coll.count(),
            "elapsed_sec": round(time.time() - t0, 2),
        }

    def run_all(self, resume: bool = True, reset: bool = False) -> Dict[str, Any]:
        report: Dict[str, Any] = {"collections": {}}
        for path, cfg in (
            (self.config.qwen3_vectors_path, self.config.qwen3),
            (self.config.e5_vectors_path, self.config.e5_protocols),
            (self.config.book_images_vectors_path, self.config.book_images),
        ):
            if self.resolve_vector_files(Path(path)):
                report["collections"][cfg.name] = self.ingest_jsonl(path, cfg, resume=resume, reset=reset)
        self.config.reports_dir.mkdir(parents=True, exist_ok=True)
        Path(self.config.ingestion_report_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return report
