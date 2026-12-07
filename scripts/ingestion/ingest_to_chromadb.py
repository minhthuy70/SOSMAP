"""
Script nạp vector `qwen3_text` và `e5_protocols` từ JSONL (Kaggle GPU Output) vào ChromaDB.
Chế độ 100% Offline: không tải model hay chạy inference trên CPU local.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.vector_store.config import VectorStoreConfig
from src.vector_store.ingestion import ChromaIngestionPipeline
from src.vector_store.validator import VectorStoreValidator


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Kaggle GPU vector JSONL files into SOSMAP ChromaDB")
    parser.add_argument("--reset", action="store_true", help="Xóa collection cũ và nạp lại từ đầu")
    parser.add_argument("--no-validate", action="store_true", help="Bỏ qua bước kiểm định sau khi ingest")
    args = parser.parse_args()

    cfg = VectorStoreConfig()
    pipeline = ChromaIngestionPipeline(cfg)
    report = pipeline.run_all(resume=not args.reset, reset=args.reset)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if not args.no_validate:
        val_report = VectorStoreValidator(pipeline.manager, cfg).validate_all()
        print(json.dumps(val_report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
