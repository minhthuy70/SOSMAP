"""
Orchestrator Pipeline thực thi Dual-Model Embedding + Checkpoint + QA Validation cho SOSMAP.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseEmbedder, Modality, VectorRecord
from .checkpoint import CheckpointManager
from .config import EmbeddingPipelineConfig, ModelConfig
from .protocol_embedder import E5ProtocolEmbedder
from .router import ModalityRouter
from .text_embedder import Qwen3TextEmbedder
from .validator import VectorValidator

logger = logging.getLogger("sosmap.embedding_pipeline")


class EmbeddingPipeline:
    """Điều phối phân luồng TEXT (Qwen3) & PROTOCOL (E5), chạy batch và kiểm định L2."""

    def __init__(
        self,
        config: Optional[EmbeddingPipelineConfig] = None,
        text_embedder: Optional[BaseEmbedder] = None,
        protocol_embedder: Optional[BaseEmbedder] = None,
        working_dir: Optional[Path] = None,
    ):
        self.config = config or EmbeddingPipelineConfig()
        self.router = ModalityRouter()
        self.validator = VectorValidator(
            expected_dimensions={
                "qwen3_text": self.config.qwen3_text.dimension,
                "e5_protocols": self.config.e5_protocols.dimension,
            }
        )
        self.text_embedder = text_embedder or Qwen3TextEmbedder(self.config.qwen3_text)
        self.protocol_embedder = protocol_embedder or E5ProtocolEmbedder(self.config.e5_protocols)

        base_work = working_dir or (
            self.config.kaggle_working_dir if self.config.kaggle_working_dir.exists() else self.config.local_working_dir
        )
        self.working_dir = Path(base_work)
        self.embeddings_dir = self.working_dir / self.config.embeddings_dir_name
        self.reports_dir = self.working_dir / self.config.reports_dir_name
        self.ckpt_mgr = CheckpointManager(
            checkpoint_dir=self.working_dir / self.config.checkpoint_dir_name,
            dataset_fingerprint=self.config.dataset_fingerprint,
        )

    def _run_model_chunks(
        self,
        chunks: List[Dict[str, Any]],
        embedder: BaseEmbedder,
        model_cfg: ModelConfig,
        modality_label: str,
    ) -> Tuple[int, List[Dict[str, Any]]]:
        completed = self.ckpt_mgr.load_completed_chunk_ids(
            model_cfg.model_name,
            expected_dimension=model_cfg.dimension,
            expected_model_id=model_cfg.model_id,
        )
        pending = [c for c in chunks if c["id"] not in completed]
        failures: List[Dict[str, Any]] = []
        seen_ids = set(completed)

        if pending:
            embedder.load_model()
            bs = model_cfg.batch_size
            for b_idx, start in enumerate(range(0, len(pending), bs)):
                batch = pending[start : start + bs]
                texts = [c.get("text", "") for c in batch]
                vectors = embedder.embed_documents(texts, batch_size=bs)
                valid_records: List[VectorRecord] = []
                for chunk, vec in zip(batch, vectors):
                    meta = chunk.get("metadata", {})
                    rec = VectorRecord(
                        chunk_id=chunk["id"],
                        source_file=meta.get("source_file", chunk.get("source", "")),
                        section_path=meta.get("section_path", ""),
                        modality=modality_label,
                        model_name=model_cfg.model_id,
                        model_version="1.0",
                        embedding_dimension=len(vec),
                        vector=vec,
                        token_count=meta.get("token_count", chunk.get("token_count", 0)),
                        content_preview=chunk.get("text", "")[:120].replace("\n", " "),
                        metadata=meta,
                    )
                    ok, errs = self.validator.validate_record(rec, model_cfg.model_name, seen_ids)
                    if ok:
                        seen_ids.add(rec.chunk_id)
                        valid_records.append(rec)
                    else:
                        failures.append({"id": chunk["id"], "errors": errs})
                if valid_records:
                    self.ckpt_mgr.save_batch_checkpoint(
                        model_cfg.model_name,
                        batch_idx=b_idx,
                        records=valid_records,
                        dimension=model_cfg.dimension,
                        model_id=model_cfg.model_id,
                    )
            embedder.unload_model()

        out_path = self.embeddings_dir / model_cfg.model_name / f"{model_cfg.model_name}_vectors.jsonl"
        total = self.ckpt_mgr.consolidate_jsonl(model_cfg.model_name, out_path)
        return total, failures

    def run(self, chunks: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        if chunks is None:
            input_path = self.config.resolve_input_file()
            chunks = json.loads(input_path.read_text(encoding="utf-8"))

        routed = self.router.route(chunks)
        qwen_count, qwen_err = self._run_model_chunks(
            routed[Modality.TEXT], self.text_embedder, self.config.qwen3_text, "text"
        )
        e5_count, e5_err = self._run_model_chunks(
            routed[Modality.PROTOCOL], self.protocol_embedder, self.config.e5_protocols, "protocol"
        )

        self.reports_dir.mkdir(parents=True, exist_ok=True)
        summary = {
            "total_input": len(chunks),
            "qwen3_text": {"expected": len(routed[Modality.TEXT]), "completed": qwen_count, "failures": qwen_err},
            "e5_protocols": {"expected": len(routed[Modality.PROTOCOL]), "completed": e5_count, "failures": e5_err},
        }
        (self.reports_dir / "embedding_pipeline_report.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return summary
