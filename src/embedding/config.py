"""
Cấu hình Dual-Model Embedding Pipeline cho SOSMAP (Kaggle GPU & Local Mock).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ModelConfig:
    """Thông số cấu hình cho một model embedding cụ thể."""

    model_name: str
    model_id: str
    dimension: int
    context_length: int
    batch_size: int
    torch_dtype: str = "float16"
    device: str = "cuda"
    normalize_embeddings: bool = True
    query_instruction: Optional[str] = None
    doc_prefix: Optional[str] = None
    extra_kwargs: dict = field(default_factory=dict)


@dataclass
class EmbeddingPipelineConfig:
    """Cấu hình toàn cục cho SOSMAP Embedding Pipeline."""

    kaggle_input_dir: Path = Path("/kaggle/input/sosmap-rag-chunks")
    local_data_path: Path = Path("data/06_rag_dataset/chunks/all_chunks.json")
    kaggle_working_dir: Path = Path("/kaggle/working")
    local_working_dir: Path = Path("data/08_rag_dataset")

    checkpoint_dir_name: str = "checkpoints"
    embeddings_dir_name: str = "embeddings"
    reports_dir_name: str = "reports"
    checkpoint_every_batches: int = 5
    dataset_fingerprint: str = "sosmap_v1"

    qwen3_text: ModelConfig = field(
        default_factory=lambda: ModelConfig(
            model_name="qwen3_text",
            model_id="Qwen/Qwen3-Embedding-0.6B",
            dimension=1024,
            context_length=8192,
            batch_size=32,
            torch_dtype="float16",
            query_instruction=(
                "Instruct: Given an emergency, first aid, disaster response, or safety question, "
                "retrieve official medical guidelines, rescue manuals, or safety instructions.\nQuery: "
            ),
        )
    )

    e5_protocols: ModelConfig = field(
        default_factory=lambda: ModelConfig(
            model_name="e5_protocols",
            model_id="intfloat/multilingual-e5-base",
            dimension=768,
            context_length=512,
            batch_size=64,
            torch_dtype="float16",
            query_instruction="query: ",
            doc_prefix="passage: ",
        )
    )

    def resolve_input_file(self) -> Path:
        kaggle_file = self.kaggle_input_dir / "all_chunks.json"
        if kaggle_file.exists():
            return kaggle_file
        alt = Path("/kaggle/input/all_chunks.json")
        if alt.exists():
            return alt
        if self.local_data_path.exists():
            return self.local_data_path
        raise FileNotFoundError(f"Không tìm thấy all_chunks.json tại {kaggle_file} hoặc {self.local_data_path}")
