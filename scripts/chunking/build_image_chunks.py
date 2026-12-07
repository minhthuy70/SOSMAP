"""
Trích xuất image chunks từ thư mục MinerU (`data/03_parser_outputs/mineru/`) để
nhúng vector vào collection `book_images` (giống ai-coding-tutor).

Mỗi image chunk giữ `image_rel_path` tương đối so với `mineru/` để FastAPI backend
mount `/static/mineru` phục vụ trực tiếp minh họa sơ cứu, thoát hiểm trong UI.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parents[2]
MINERU_DIR = BASE_DIR / "data" / "03_parser_outputs" / "mineru"
OUTPUT_FILE = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "image_chunks.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sosmap.build_image_chunks")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _extract_caption_map(doc_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Tìm chú thích (caption) & số trang từ `structured_content.json` hoặc file `.md`."""
    captions: Dict[str, Dict[str, Any]] = {}

    sc_path = doc_dir / "structured_content.json"
    if sc_path.exists():
        try:
            items = json.loads(sc_path.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for item in items:
                    img_path = item.get("img_path") or ""
                    if img_path:
                        fname = Path(img_path).name
                        cap_parts = item.get("image_caption") or item.get("caption") or []
                        if isinstance(cap_parts, list):
                            cap_text = " ".join(str(x) for x in cap_parts).strip()
                        else:
                            cap_text = str(cap_parts).strip()
                        captions[fname] = {
                            "caption": cap_text,
                            "page_idx": int(item.get("page_idx", 0)) + 1,
                        }
        except Exception:
            pass

    for md_path in doc_dir.glob("*.md"):
        if "mineru_original" in md_path.name.lower():
            continue
        text = md_path.read_text(encoding="utf-8", errors="ignore")
        current_page = 1
        lines = text.splitlines()
        for i, line in enumerate(lines):
            page_m = re.match(r"<!--\s*page:\s*(\d+)\s*-->", line.strip())
            if page_m:
                current_page = int(page_m.group(1))
                continue
            for m in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", line):
                alt_text, rel_ref = m.group(1).strip(), m.group(2).strip()
                fname = Path(rel_ref).name
                nearby = " ".join(
                    l.strip() for l in lines[max(0, i - 1) : min(len(lines), i + 2)] if l.strip() and "![" not in l
                )
                cap = alt_text or nearby
                existing = captions.get(fname, {})
                if cap and len(cap) > len(existing.get("caption", "")):
                    captions[fname] = {"caption": cap[:300], "page_idx": current_page}
    return captions


def _resolve_category(doc_dir: Path, mineru_root: Path) -> str:
    try:
        rel = doc_dir.relative_to(mineru_root)
        for part in rel.parts:
            if re.match(r"^\d{2}_[a-z0-9_]+$", part):
                return part
    except ValueError:
        pass
    return "00_general_emergency"


def build_image_chunks(mineru_dir: Path = MINERU_DIR, output_file: Path = OUTPUT_FILE) -> List[Dict[str, Any]]:
    """Quét toàn bộ ảnh MinerU hợp lệ để tạo `image_chunks.json`."""
    if not mineru_dir.exists():
        logger.warning("Thư mục MinerU chưa tồn tại: %s", mineru_dir)
        return []

    records: List[Dict[str, Any]] = []
    for img_dir in sorted(mineru_dir.rglob("images")):
        if not img_dir.is_dir():
            continue
        doc_dir = img_dir.parent
        doc_name = doc_dir.name
        category = _resolve_category(doc_dir, mineru_dir)
        caption_map = _extract_caption_map(doc_dir)

        for img_path in sorted(img_dir.iterdir()):
            if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_EXTS:
                continue
            if img_path.stat().st_size < 1024:
                continue

            rel_path = img_path.relative_to(mineru_dir).as_posix()
            meta = caption_map.get(img_path.name, {})
            caption = meta.get("caption") or f"Minh họa từ tài liệu {doc_name.replace('_', ' ')}"
            page_idx = meta.get("page_idx", 1)
            chunk_id = f"img_{hashlib.sha1(rel_path.encode('utf-8')).hexdigest()[:16]}"

            records.append(
                {
                    "id": chunk_id,
                    "chunk_id": chunk_id,
                    "text": f"[Hình ảnh minh họa: {doc_name.replace('_', ' ')} | Trang {page_idx}] {caption}",
                    "source": f"{doc_name}.md",
                    "category": category,
                    "metadata": {
                        "chunk_id": chunk_id,
                        "source_file": f"{doc_name}.md",
                        "category": category,
                        "page_idx": page_idx,
                        "caption": caption,
                        "image_rel_path": rel_path,
                        "section_path": f"Hình minh họa trang {page_idx}",
                        "content_type": "image_caption",
                    },
                }
            )

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("✅ Đã tạo %d image chunks tại %s", len(records), output_file)
    return records


if __name__ == "__main__":
    build_image_chunks()
