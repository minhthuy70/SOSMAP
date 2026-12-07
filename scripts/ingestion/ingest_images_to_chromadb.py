"""
Script nạp vector hình ảnh `book_images_vectors.jsonl` từ Kaggle GPU vào ChromaDB (`book_images`).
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest book_images_vectors.jsonl into SOSMAP ChromaDB")
    parser.add_argument("--reset", action="store_true", help="Xóa collection book_images cũ và nạp lại")
    args = parser.parse_args()

    cfg = VectorStoreConfig()
    pipeline = ChromaIngestionPipeline(cfg)
    if not cfg.book_images_vectors_path.exists():
        print(f"⚠️ Chưa có file {cfg.book_images_vectors_path}. Bỏ qua ingest book_images.")
        return 0

    res = pipeline.ingest_jsonl(cfg.book_images_vectors_path, cfg.book_images, resume=not args.reset, reset=args.reset)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
