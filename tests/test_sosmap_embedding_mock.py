"""Mock unit tests for SOSMAP Dual-Model Embedding Framework (Zero GPU/Downloads)."""

import json
import math
import sys
from pathlib import Path
from typing import List, Optional
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.embedding import (
    BaseEmbedder,
    CheckpointCompatibilityError,
    CheckpointManager,
    EmbeddingPipeline,
    EmbeddingPipelineConfig,
    Modality,
    ModalityRouter,
    ModelConfig,
    VectorRecord,
    VectorValidator,
)


class _DeterministicMockEmbedder(BaseEmbedder):
    def load_model(self) -> None:
        self._is_loaded = True

    def embed_documents(self, texts: List[str], batch_size: Optional[int] = None) -> List[List[float]]:
        dim = self.config.dimension
        out = []
        for idx, _ in enumerate(texts):
            raw = [float((idx + j) % 7 + 1) for j in range(dim)]
            norm = math.sqrt(sum(v * v for v in raw))
            out.append([v / norm for v in raw])
        return out

    def embed_query(self, query: str) -> List[float]:
        return self.embed_documents([query])[0]


def test_modality_router_partitions_text_and_protocol():
    router = ModalityRouter()
    chunks = [
        {"id": "c1", "text": "Sơ cứu bỏng", "metadata": {"category": "01_y_te_so_cuu", "content_type": "guideline"}},
        {"id": "c2", "text": "Quy trình 114", "metadata": {"category": "02_pccc_cuu_nan_cuu_ho", "content_type": "protocol"}},
        {"id": "c3", "text": "Luật PCCC 2024", "metadata": {"category": "05_luat_quy_chuan_vietnam", "content_type": "regulation"}},
    ]
    routed = router.route(chunks)
    assert [c["id"] for c in routed[Modality.TEXT]] == ["c1"]
    assert [c["id"] for c in routed[Modality.PROTOCOL]] == ["c2", "c3"]


def test_vector_validator_catches_bad_norm_nan_and_dimension():
    validator = VectorValidator({"qwen3_text": 4, "e5_protocols": 4})
    good = VectorRecord("c1", "doc.md", "S1", "text", "qwen3", "1.0", 4, [0.5, 0.5, 0.5, 0.5], 10, "hi")
    ok, errs = validator.validate_record(good, "qwen3_text", set())
    assert ok is True and errs == []

    bad_dim = VectorRecord("c2", "doc.md", "S1", "text", "qwen3", "1.0", 2, [1.0, 0.0], 10, "hi")
    ok_dim, _ = validator.validate_record(bad_dim, "qwen3_text", set())
    assert ok_dim is False

    bad_nan = VectorRecord("c3", "doc.md", "S1", "text", "qwen3", "1.0", 4, [float("nan"), 0.0, 1.0, 0.0], 10, "hi")
    ok_nan, _ = validator.validate_record(bad_nan, "qwen3_text", set())
    assert ok_nan is False


def test_checkpoint_manager_resume_and_compatibility(tmp_path: Path):
    ckpt = CheckpointManager(tmp_path / "ckpt", dataset_fingerprint="fp1")
    rec = VectorRecord("c1", "doc.md", "S1", "text", "Qwen/Qwen3-Embedding-0.6B", "1.0", 4, [0.5, 0.5, 0.5, 0.5], 10, "hi")
    ckpt.save_batch_checkpoint("qwen3_text", 0, [rec], dimension=4, model_id="Qwen/Qwen3-Embedding-0.6B")

    done = ckpt.load_completed_chunk_ids("qwen3_text", expected_dimension=4, expected_model_id="Qwen/Qwen3-Embedding-0.6B")
    assert done == {"c1"}

    with pytest.raises(CheckpointCompatibilityError):
        ckpt.load_completed_chunk_ids("qwen3_text", expected_dimension=1024, expected_model_id="Qwen/Qwen3-Embedding-0.6B")

    out_jsonl = tmp_path / "merged.jsonl"
    assert ckpt.consolidate_jsonl("qwen3_text", out_jsonl) == 1
    assert json.loads(out_jsonl.read_text(encoding="utf-8").strip())["chunk_id"] == "c1"


def test_embedding_pipeline_runs_end_to_end_with_mocks(tmp_path: Path):
    cfg = EmbeddingPipelineConfig(
        qwen3_text=ModelConfig("qwen3_text", "Qwen/Qwen3-Embedding-0.6B", 1024, 8192, 2),
        e5_protocols=ModelConfig("e5_protocols", "intfloat/multilingual-e5-base", 768, 512, 2),
    )
    pipe = EmbeddingPipeline(
        config=cfg,
        text_embedder=_DeterministicMockEmbedder(cfg.qwen3_text),
        protocol_embedder=_DeterministicMockEmbedder(cfg.e5_protocols),
        working_dir=tmp_path,
    )
    chunks = [
        {"id": "t1", "text": "Sơ cứu ban đầu", "metadata": {"source_file": "a.md", "category": "01_y_te_so_cuu", "content_type": "guideline"}},
        {"id": "p1", "text": "Tiêu chuẩn PCCC", "metadata": {"source_file": "b.md", "category": "02_pccc_cuu_nan_cuu_ho", "content_type": "protocol"}},
    ]
    summary = pipe.run(chunks=chunks)
    assert summary["qwen3_text"]["completed"] == 1
    assert summary["e5_protocols"]["completed"] == 1
    assert (tmp_path / "embeddings" / "qwen3_text" / "qwen3_text_vectors.jsonl").exists()
    assert (tmp_path / "embeddings" / "e5_protocols" / "e5_protocols_vectors.jsonl").exists()
