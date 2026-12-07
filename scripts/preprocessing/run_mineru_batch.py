"""
Script thực thi (hoặc fallback cục bộ) bước parse PDF bằng MinerU cho SOSMAP.

- Trên cloud GPU (khuyến nghị): chạy `notebooks/MinerU_Kaggle_2GPU_SOSMAP.ipynb`
  và giải nén `mineru_rag_output.zip` vào `data/03_parser_outputs/mineru/`.
- Trên máy local: dùng `magic-pdf` nếu đã cài, hoặc fallback an toàn bằng PyMuPDF
  để kiểm thử pipeline Markdown -> Cleaning -> Chunking -> ChromaDB.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

BASE_DIR = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = BASE_DIR / "data" / "01_original_documents"
MINERU_OUTPUT_DIR = BASE_DIR / "data" / "03_parser_outputs" / "mineru"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sosmap.mineru_batch")


def check_mineru_installed() -> bool:
    """Kiểm tra `magic-pdf` CLI đã được cài đặt trên máy local hay chưa."""
    return shutil.which("magic-pdf") is not None


def _extract_with_pymupdf(pdf_path: Path, out_doc_dir: Path) -> Path:
    """Fallback trích xuất văn bản từng trang PDF bằng PyMuPDF theo định dạng MinerU."""
    import fitz

    out_doc_dir.mkdir(parents=True, exist_ok=True)
    (out_doc_dir / "images").mkdir(parents=True, exist_ok=True)
    md_path = out_doc_dir / f"{pdf_path.stem}.md"

    parts: List[str] = [f"# {pdf_path.stem.replace('_', ' ')}\n"]
    with fitz.open(str(pdf_path)) as doc:
        page_count = len(doc)
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            parts.append(f"<!-- page: {idx} -->\n\n{text}\n")

    md_path.write_text("\n".join(parts), encoding="utf-8")
    success_meta = {
        "source_pdf": pdf_path.name,
        "stem": pdf_path.stem,
        "engine": "pymupdf_local_fallback",
        "pages": page_count,
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }
    (out_doc_dir / "_SUCCESS.json").write_text(
        json.dumps(success_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return md_path


def run_single_pdf(pdf_path: Path, output_root: Path, use_magic_pdf: bool) -> Optional[Path]:
    """Chạy MinerU hoặc PyMuPDF fallback cho 1 file PDF, bỏ qua nếu đã có _SUCCESS.json."""
    rel = pdf_path.relative_to(RAW_DATA_DIR) if pdf_path.is_relative_to(RAW_DATA_DIR) else Path(pdf_path.name)
    out_doc_dir = output_root / rel.parent / pdf_path.stem
    if (out_doc_dir / "_SUCCESS.json").exists() and (out_doc_dir / f"{pdf_path.stem}.md").exists():
        logger.info("⏭️ Đã hoàn tất trước đó, bỏ qua: %s", pdf_path.name)
        return out_doc_dir / f"{pdf_path.stem}.md"

    out_doc_dir.mkdir(parents=True, exist_ok=True)
    if use_magic_pdf:
        cmd = ["magic-pdf", "-p", str(pdf_path), "-o", str(out_doc_dir.parent), "-m", "auto"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            md_candidates = list(out_doc_dir.rglob("*.md"))
            if md_candidates:
                (out_doc_dir / "_SUCCESS.json").write_text(
                    json.dumps(
                        {
                            "source_pdf": pdf_path.name,
                            "stem": pdf_path.stem,
                            "engine": "magic-pdf",
                            "processed_at": datetime.now(timezone.utc).isoformat(),
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
                return md_candidates[0]
        logger.warning("magic-pdf lỗi (%s), chuyển sang PyMuPDF fallback cho %s", res.returncode, pdf_path.name)

    return _extract_with_pymupdf(pdf_path, out_doc_dir)


def run_batch(
    input_dir: Path = RAW_DATA_DIR,
    output_dir: Path = MINERU_OUTPUT_DIR,
    limit: Optional[int] = None,
    prefer_mineru: bool = True,
) -> int:
    """Chạy hàng loạt trên toàn bộ thư mục PDF nguồn."""
    pdfs = sorted(input_dir.rglob("*.pdf"))
    if limit is not None and limit > 0:
        pdfs = pdfs[:limit]
    if not pdfs:
        logger.warning("Không tìm thấy file PDF nào trong %s", input_dir)
        return 0

    has_mineru = prefer_mineru and check_mineru_installed()
    logger.info(
        "Bắt đầu trích xuất %d PDF bằng %s",
        len(pdfs),
        "magic-pdf (MinerU)" if has_mineru else "PyMuPDF local fallback",
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    ok = 0
    for idx, pdf in enumerate(pdfs, start=1):
        try:
            md = run_single_pdf(pdf, output_dir, use_magic_pdf=has_mineru)
            if md and md.exists():
                ok += 1
            logger.info("[%d/%d] %s -> %s", idx, len(pdfs), pdf.name, md.name if md else "FAILED")
        except Exception as exc:
            logger.error("❌ Lỗi xử lý %s: %s", pdf.name, exc)

    logger.info("Hoàn tất %d/%d PDF trong %.1fs -> %s", ok, len(pdfs), time.time() - t0, output_dir)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Chạy MinerU (hoặc fallback cục bộ) trên tài liệu SOSMAP")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số lượng PDF (dùng để chạy thử)")
    parser.add_argument("--no-mineru", action="store_true", help="Bắt buộc dùng PyMuPDF local fallback")
    args = parser.parse_args()
    ok = run_batch(limit=args.limit, prefer_mineru=not args.no_mineru)
    return 0 if ok >= 0 else 1


if __name__ == "__main__":
    sys.exit(main())
