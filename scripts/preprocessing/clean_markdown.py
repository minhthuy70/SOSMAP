"""
Script làm sạch sâu tài liệu Markdown trích xuất từ MinerU cho SOSMAP Emergency AI.
Chuẩn hóa NFC, loại bỏ ký tự ẩn, thẻ <!-- page: X -->, số trang rời rạc, mục lục (TOC),
HTML layout noise, link ảnh local chết, bảng rỗng, và cân bằng KaTeX `$` / code fence.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Dict, Tuple

BASE_DIR = Path(__file__).resolve().parents[2]
INPUT_DIR = BASE_DIR / "data" / "03_parser_outputs" / "mineru"
OUTPUT_DIR = BASE_DIR / "data" / "06_rag_dataset" / "cleaned"
CATALOG_PATH = BASE_DIR / "data" / "01_original_documents" / "catalog_authentic_documents.json"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sosmap.clean_markdown")


def _balance_prose_dollars(text: str) -> str:
    """Cân bằng ký tự `$` ngoài code block để không vỡ bộ render KaTeX."""
    safe = text.replace(r"\$", "__ESC_DOLLAR__")
    if safe.count("$$") % 2 != 0:
        safe = safe.replace("$$", r"__ESC_DOLLAR__ __ESC_DOLLAR__")
    single_dollars = len(re.findall(r"(?<!\$)\$(?!\$)", safe))
    if single_dollars % 2 != 0:
        safe = re.sub(r"(?<!\$)\$(?=\s|[a-zA-Z0-9_\-\"'\(\)])", r"\$", safe)
        if len(re.findall(r"(?<!\$)\$(?!\$)", safe)) % 2 != 0:
            safe = re.sub(r"(?<!\\)(?<!\$)\$(?!\$)", r"\$", safe)
    return safe.replace("__ESC_DOLLAR__", r"\$")


def _clean_empty_tables(raw_str: str) -> Tuple[str, int]:
    """Loại bỏ các bảng Markdown rỗng không có ký tự chữ/số."""
    lines = raw_str.splitlines()
    filtered_lines = []
    removed = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("|") and line.strip().endswith("|"):
            table_block = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_block.append(lines[i])
                i += 1
            block_content = "\n".join(table_block)
            if re.search(r"[a-zA-Z0-9\u00C0-\u1EF9]", block_content):
                filtered_lines.extend(table_block)
            else:
                removed += 1
        else:
            filtered_lines.append(line)
            i += 1
    return "\n".join(filtered_lines), removed


def _strip_prose_noise(segment: str, stats: Dict[str, int]) -> str:
    """Lọc bỏ mục lục dot-leaders, HTML layout MinerU/Docvortex và cân bằng LaTeX."""
    toc_pat = r"^\s*[-*•]?\s*[a-zA-Zà-ỹÀ-Ỹ0-9][^\n]*?\s*\.{4,}\s*\d+\s*$"
    toc_matches = re.findall(toc_pat, segment, flags=re.MULTILINE)
    stats["removed_toc_lines"] += len(toc_matches)
    segment = re.sub(toc_pat, "", segment, flags=re.MULTILINE)

    fn_pat = r"<small><span class=['\"]docvortex-page-footnote[\s\S]*?</span></small>\n?"
    fn_matches = re.findall(fn_pat, segment, flags=re.I)
    stats["removed_html_noise"] += len(fn_matches)
    segment = re.sub(fn_pat, "", segment, flags=re.I)
    segment = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", "", segment, flags=re.I)

    layout_pat = r"</?(?:span|div|small|font|center|noscript|section|article)[^>]*>"
    layout_matches = re.findall(layout_pat, segment, flags=re.I)
    stats["removed_html_noise"] += len(layout_matches)
    segment = re.sub(layout_pat, "", segment, flags=re.I)

    math_spaces = re.findall(r"(?<!\$)\$\s+([^\$\n]+?)\s+\$(?!\$)", segment)
    stats["normalized_math_spaces"] += len(math_spaces)
    segment = re.sub(r"(?<!\$)\$\s+([^\$\n]+?)\s+\$(?!\$)", r"$\1$", segment)

    return _balance_prose_dollars(segment)


def clean_markdown_text(raw_text: str) -> Tuple[str, Dict[str, float]]:
    """Thực hiện chuẩn hóa và làm sạch toàn diện nội dung Markdown từ MinerU."""
    stats: Dict[str, float] = {
        "raw_chars": len(raw_text),
        "raw_lines": len(raw_text.splitlines()),
        "removed_page_comments": 0,
        "removed_page_numbers": 0,
        "removed_toc_lines": 0,
        "removed_html_noise": 0,
        "removed_image_links": 0,
        "removed_empty_tables": 0,
        "normalized_math_spaces": 0,
        "zero_width_removed": 0,
        "null_bytes_removed": 0,
    }

    text = unicodedata.normalize("NFC", raw_text).replace("\r\n", "\n").replace("\r", "\n")

    stats["null_bytes_removed"] = text.count("\x00")
    text = text.replace("\x00", "")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)

    zw_matches = re.findall(r"[\u200b-\u200d\ufeff\xad]", text)
    stats["zero_width_removed"] = len(zw_matches)
    text = re.sub(r"[\u200b-\u200d\ufeff\xad]", "", text)

    page_comments = re.findall(r"<!--\s*page:\s*\d+\s*-->", text)
    stats["removed_page_comments"] = len(page_comments)
    text = re.sub(r"<!--\s*page:\s*\d+\s*-->\n?", "", text)

    standalone_page_pat = r"^\s*(?:Trang|Page|P\.|pg\.)\s*\d+\s*$|^\s*\d+\s*$"
    standalone_pages = re.findall(standalone_page_pat, text, flags=re.MULTILINE | re.IGNORECASE)
    stats["removed_page_numbers"] = len(standalone_pages)
    text = re.sub(standalone_page_pat, "", text, flags=re.MULTILINE | re.IGNORECASE)

    text = re.sub(r"^\s*\.{3,}\s*$\n?", "", text, flags=re.MULTILINE)
    text = re.sub(
        r"^\s*(?:DRAFT|CONFIDENTIAL|INTERNAL USE ONLY|BẢN THẢO)\s*$",
        "",
        text,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    img_matches = re.findall(r"!\[.*?\]\((?!https?://).*?\)", text)
    stats["removed_image_links"] = len(img_matches)
    text = re.sub(r"!\[.*?\]\((?!https?://).*?\)\n?", "", text)
    text = re.sub(r"<a\s+(?:name|id|class|style)=['\"][^'\"]*['\"][^>]*>\s*</a>", "", text, flags=re.I)

    text, removed_tables = _clean_empty_tables(text)
    stats["removed_empty_tables"] = removed_tables

    # Giữ nguyên code blocks nếu tài liệu có fence ``` ... ```
    parts = []
    code_block_pattern = re.compile(r"(```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```)", re.MULTILINE)
    last_end = 0
    for match in code_block_pattern.finditer(text):
        start, end = match.span()
        parts.append(_strip_prose_noise(text[last_end:start], stats))
        parts.append(f"\n\n{match.group(1).strip()}\n\n")
        last_end = end
    parts.append(_strip_prose_noise(text[last_end:], stats))
    text = "".join(parts)

    cleaned_lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(cleaned_lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    if len(re.findall(r"^```", text, flags=re.MULTILINE)) % 2 != 0:
        text = text.rstrip() + "\n```\n"

    cleaned_text = text.strip()
    stats["cleaned_chars"] = len(cleaned_text)
    stats["cleaned_lines"] = len(cleaned_text.splitlines())
    stats["reduction_percent"] = ((stats["raw_chars"] - stats["cleaned_chars"]) / max(stats["raw_chars"], 1)) * 100
    return cleaned_text, stats


def _load_catalog_categories() -> Dict[str, str]:
    """Đọc bảng ánh xạ stem/filename -> category từ catalog_authentic_documents.json."""
    mapping: Dict[str, str] = {}
    if not CATALOG_PATH.exists():
        return mapping
    try:
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        docs = raw.get("documents", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        for doc in docs:
            cat = doc.get("category") or ""
            fname = doc.get("file_name") or doc.get("filename") or ""
            if cat and fname:
                mapping[Path(fname).stem] = cat
                mapping[fname] = cat
    except Exception as exc:
        logger.warning("Không đọc được catalog để ánh xạ category: %s", exc)
    return mapping


def _resolve_category(md_path: Path, input_root: Path, catalog_map: Dict[str, str]) -> str:
    if md_path.stem in catalog_map:
        return catalog_map[md_path.stem]
    try:
        rel = md_path.relative_to(input_root)
        for part in rel.parts:
            if re.match(r"^\d{2}_[a-z0-9_]+$", part):
                return part
    except ValueError:
        pass
    return "00_general_emergency"


def process_all_files(input_dir: Path = INPUT_DIR, output_dir: Path = OUTPUT_DIR) -> int:
    """Làm sạch toàn bộ file Markdown MinerU và lưu theo cấu trúc `cleaned/<category>/<stem>.md`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    md_files = [
        p
        for p in sorted(input_dir.rglob("*.md"))
        if p.name.lower() != "readme.md" and "mineru_original" not in p.name.lower()
    ]
    if not md_files:
        logger.warning("Không tìm thấy file markdown nào trong %s.", input_dir)
        return 0

    catalog_map = _load_catalog_categories()
    processed = 0
    for file_path in md_files:
        try:
            raw_content = file_path.read_text(encoding="utf-8", errors="ignore")
            cleaned_content, stats = clean_markdown_text(raw_content)
            category = _resolve_category(file_path, input_dir, catalog_map)
            target_dir = output_dir / category
            target_dir.mkdir(parents=True, exist_ok=True)
            out_file = target_dir / file_path.name
            out_file.write_text(cleaned_content, encoding="utf-8")
            logger.info(
                "✅ [%s] %s (Giảm %.1f%% rác) -> %s",
                category,
                file_path.name,
                stats["reduction_percent"],
                out_file.relative_to(output_dir),
            )
            processed += 1
        except Exception as exc:
            logger.error("❌ Lỗi khi làm sạch %s: %s", file_path.name, exc)

    logger.info("=== HOÀN TẤT LÀM SẠCH %d FILES VÀO %s ===", processed, output_dir)
    return processed


def main() -> int:
    parser = argparse.ArgumentParser(description="Làm sạch Markdown MinerU cho SOSMAP")
    parser.add_argument("--execute", action="store_true", help="Thực thi làm sạch toàn bộ file trong mineru/")
    parser.add_argument("--test", type=str, default="", help="Đường dẫn đến 1 file .md để dry-run")
    args = parser.parse_args()

    if args.test:
        sample = Path(args.test)
        cleaned, stats = clean_markdown_text(sample.read_text(encoding="utf-8", errors="ignore"))
        print(json.dumps({**stats, "preview": cleaned[:300]}, ensure_ascii=False, indent=2))
        return 0

    if args.execute:
        process_all_files()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
