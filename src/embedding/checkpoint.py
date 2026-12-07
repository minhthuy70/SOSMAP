"""
Checkpoint Manager bền vững theo batch cho Kaggle Cloud GPU & Local Pipeline.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
from pathlib import Path
from typing import List, Optional, Set

from .base import VectorRecord

logger = logging.getLogger("sosmap.checkpoint")


class CheckpointCompatibilityError(ValueError):
    """Ngoại lệ khi checkpoint hiện có không khớp model_id hoặc embedding dimension."""


class CheckpointManager:
    """Quản lý lưu batch atomic, kiểm tra tương thích manifest và hợp nhất JSONL."""

    def __init__(
        self,
        checkpoint_dir: Path,
        input_checkpoint_dirs: Optional[List[Path]] = None,
        dataset_fingerprint: Optional[str] = None,
    ):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.input_checkpoint_dirs = [Path(p) for p in (input_checkpoint_dirs or []) if Path(p).exists()]
        self.dataset_fingerprint = dataset_fingerprint

    def _get_working_model_dir(self, model_name: str) -> Path:
        model_dir = self.checkpoint_dir / model_name
        model_dir.mkdir(parents=True, exist_ok=True)
        return model_dir

    def load_completed_chunk_ids(
        self,
        model_name: str,
        expected_dimension: Optional[int] = None,
        expected_model_id: Optional[str] = None,
    ) -> Set[str]:
        completed: Set[str] = set()
        scanned_dirs: List[Path] = []
        for root in self.input_checkpoint_dirs:
            cand = root / model_name if (root / model_name).exists() else root
            if cand.exists() and cand.is_dir():
                scanned_dirs.append(cand)
        scanned_dirs.append(self._get_working_model_dir(model_name))

        for sdir in scanned_dirs:
            manifest = sdir / "checkpoint_manifest.json"
            if manifest.exists():
                mdata = json.loads(manifest.read_text(encoding="utf-8"))
                if expected_model_id and mdata.get("model_id") and mdata["model_id"] != expected_model_id:
                    raise CheckpointCompatibilityError(
                        f"Expected model_id '{expected_model_id}', got '{mdata['model_id']}'"
                    )
                if expected_dimension and mdata.get("dimension") and mdata["dimension"] != expected_dimension:
                    raise CheckpointCompatibilityError(
                        f"Expected dimension {expected_dimension}, got {mdata['dimension']}"
                    )

            for batch_file in sorted(sdir.glob("batch_*.jsonl")):
                with batch_file.open("r", encoding="utf-8") as fh:
                    for line in fh:
                        if not line.strip():
                            continue
                        try:
                            rec = json.loads(line)
                            if expected_dimension and len(rec.get("vector", [])) != expected_dimension:
                                continue
                            completed.add(rec["chunk_id"])
                        except Exception:
                            logger.warning("Bỏ qua dòng hỏng trong checkpoint %s", batch_file)
        return completed

    def save_batch_checkpoint(
        self,
        model_name: str,
        batch_idx: int,
        records: List[VectorRecord],
        dimension: int,
        model_id: str,
    ) -> Path:
        m_dir = self._get_working_model_dir(model_name)
        manifest = m_dir / "checkpoint_manifest.json"
        if not manifest.exists():
            manifest.write_text(
                json.dumps(
                    {
                        "model_name": model_name,
                        "model_id": model_id,
                        "dimension": dimension,
                        "dataset_fingerprint": self.dataset_fingerprint,
                        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

        tmp_path = m_dir / f"batch_{batch_idx:05d}.jsonl.tmp"
        final_path = m_dir / f"batch_{batch_idx:05d}.jsonl"
        with tmp_path.open("w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
        os.replace(tmp_path, final_path)
        return final_path

    def consolidate_jsonl(self, model_name: str, output_file: Path) -> int:
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = output_file.with_suffix(".jsonl.tmp")
        seen: Set[str] = set()
        count = 0
        with tmp_out.open("w", encoding="utf-8") as out_f:
            for batch_file in sorted(self._get_working_model_dir(model_name).glob("batch_*.jsonl")):
                with batch_file.open("r", encoding="utf-8") as in_f:
                    for line in in_f:
                        if not line.strip():
                            continue
                        rec = json.loads(line)
                        cid = rec["chunk_id"]
                        if cid not in seen:
                            seen.add(cid)
                            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                            count += 1
        os.replace(tmp_out, output_file)
        return count
