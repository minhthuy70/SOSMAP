"""
Chunking Engine chuẩn hóa (v3.0) cho hệ thống RAG Cứu hộ & Sơ cứu SOSMAP.
Hỗ trợ:
1. Giới hạn Token chặt chẽ bằng `tiktoken` (cl100k_base), MAX_TOKENS=750, EFFECTIVE_BODY_TOKENS=640.
2. Chia bảng Markdown & HTML thông minh (giữ nguyên Header Row trên mỗi slice).
3. Heading Hierarchy Stack (`section_path`, `section_depth`) + Contextual Header (`> [Ngữ cảnh: ...]`).
4. Phân loại tài liệu SOSMAP theo category, ngôn ngữ (vi/en), và content_type
   (`protocol`, `regulation`, `checklist`, `guideline`).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List

try:
    import tiktoken
    ENCODING = tiktoken.get_encoding("cl100k_base")
except ImportError:
    ENCODING = None

BASE_DIR = Path(__file__).resolve().parents[2]
INPUT_DIR = BASE_DIR / "data" / "06_rag_dataset" / "cleaned"
OUTPUT_DIR = BASE_DIR / "data" / "06_rag_dataset" / "chunks"
CATALOG_PATH = BASE_DIR / "data" / "01_original_documents" / "catalog_authentic_documents.json"

MAX_TOKENS = 750
CONTEXT_HEADER_RESERVE = 110
EFFECTIVE_BODY_TOKENS = MAX_TOKENS - CONTEXT_HEADER_RESERVE
MIN_CHUNK_CHARS = 40

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sosmap.chunking_engine")

PROTOCOL_CATEGORIES = {
    "02_pccc_cuu_nan_cuu_ho",
    "05_luat_quy_chuan_vietnam",
}


def count_tokens(text: str) -> int:
    """Đếm chính xác số lượng tokens theo chuẩn OpenAI `cl100k_base`."""
    if not text:
        return 0
    if ENCODING:
        return len(ENCODING.encode(text, disallowed_special=()))
    return max(1, int(len(text) / 3.5))


def detect_language_from_filename(filename: str) -> str:
    """Nhận diện ngôn ngữ tài liệu từ tiền tố tên file hoặc dấu tiếng Việt."""
    upper = filename.upper()
    if upper.startswith(("EN_", "US_", "WHO_", "IFRC_", "FEMA_", "OSHA_")):
        return "en"
    return "vi"


def detect_content_type(chunk_text: str, section_path: str, category: str, filename: str) -> str:
    """Gắn nhãn loại nội dung khẩn cấp để định tuyến Dual-Model (Qwen3 vs Multilingual E5)."""
    lower_all = f"{section_path} {filename} {chunk_text[:300]}".lower()

    if category == "05_luat_quy_chuan_vietnam" or any(
        kw in lower_all for kw in ["nghị định", "thông tư", "tcvn", "qcvn", "luật ", "điều ", "khoản ", "regulation"]
    ):
        return "regulation"

    if any(kw in lower_all for kw in ["checklist", "kiểm tra", "danh mục vật tư", "bảng kiểm", "túi sơ cứu"]):
        return "checklist"

    if category == "02_pccc_cuu_nan_cuu_ho" or any(
        kw in lower_all
        for kw in [
            "quy trình",
            "bước 1",
            "cpr",
            "ép ngực",
            "thổi ngạt",
            "garô",
            "heimlich",
            "triage",
            "thoát nạn",
            "chữa cháy",
            "sơ tán",
            "cấp cứu",
            "protocol",
            "algorithm",
            "procedure",
        ]
    ):
        return "protocol"

    return "guideline"


def is_markdown_table(block: str) -> bool:
    lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
    return len(lines) >= 2 and all(l.startswith("|") or "|" in l for l in lines)


def is_html_table(block: str) -> bool:
    s = block.strip().lower()
    return s.startswith("<table") and s.endswith("</table>")


def split_by_words_fallback(text: str, max_tokens: int) -> List[str]:
    """Fallback chia theo từ với 5% overlap khi một câu/đơn vị vượt quá max_tokens."""
    words = text.split(" ")
    slices: List[str] = []
    current_words: List[str] = []
    for w in words:
        candidate = " ".join(current_words + [w])
        if count_tokens(candidate) <= max_tokens:
            current_words.append(w)
        else:
            if current_words:
                slices.append(" ".join(current_words))
                overlap = max(1, int(len(current_words) * 0.05))
                current_words = current_words[-overlap:] + [w]
            else:
                slices.append(w[: max_tokens * 3])
                current_words = []
    if current_words:
        slices.append(" ".join(current_words))
    return slices


def split_large_html_table(html_text: str, max_tokens: int) -> List[str]:
    """Chia nhỏ bảng HTML dài theo thẻ `<tr>...</tr>`."""
    rows = re.findall(r"<tr[^>]*>[\s\S]*?</tr>", html_text, flags=re.IGNORECASE)
    if not rows:
        return split_by_words_fallback(html_text, max_tokens)

    sub_tables: List[str] = []
    curr_rows: List[str] = []
    for row in rows:
        cand = "<table>\n" + "\n".join(curr_rows + [row]) + "\n</table>"
        if count_tokens(cand) <= max_tokens:
            curr_rows.append(row)
        else:
            if curr_rows:
                sub_tables.append("<table>\n" + "\n".join(curr_rows) + "\n</table>")
                curr_rows = []
            if count_tokens(row) > max_tokens:
                sub_tables.extend(split_by_words_fallback(row, max_tokens))
            else:
                curr_rows = [row]
    if curr_rows:
        sub_tables.append("<table>\n" + "\n".join(curr_rows) + "\n</table>")
    return sub_tables if sub_tables else [html_text]


def split_large_markdown_table(table_text: str, max_tokens: int) -> List[str]:
    """Chia nhỏ bảng Markdown dài nhưng giữ nguyên Header và Separator trên từng phần."""
    lines = [l.strip() for l in table_text.strip().splitlines() if l.strip()]
    if len(lines) < 3:
        return split_by_words_fallback(table_text, max_tokens)

    header_line = lines[0]
    separator_line = lines[1] if re.match(r"^\|?[\s:-|]+\|?$", lines[1]) else "|---|---|"
    data_rows = lines[2:] if separator_line == lines[1] else lines[1:]

    sub_tables: List[str] = []
    current_rows: List[str] = []
    for row in data_rows:
        candidate_text = "\n".join([header_line, separator_line] + current_rows + [row])
        if count_tokens(candidate_text) <= max_tokens:
            current_rows.append(row)
        else:
            if current_rows:
                sub_tables.append("\n".join([header_line, separator_line] + current_rows))
                current_rows = []
            if count_tokens(row) > max_tokens:
                sub_tables.extend(split_by_words_fallback(row, max_tokens))
            else:
                current_rows = [row]
    if current_rows:
        sub_tables.append("\n".join([header_line, separator_line] + current_rows))
    return sub_tables if sub_tables else [table_text]


def split_by_headings_with_path(content: str) -> List[Dict[str, Any]]:
    """Tách tài liệu dựa trên cây tiêu đề Markdown (#..####) với breadcrumb section_path."""
    code_spans = [m.span() for m in re.finditer(r"```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```", content, re.MULTILINE)]

    def is_inside_code(pos: int) -> bool:
        return any(start <= pos < end for start, end in code_spans)

    heading_pattern = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)
    matches = [m for m in heading_pattern.finditer(content) if not is_inside_code(m.start())]

    if not matches:
        return [{"title": "Chung", "section_path": "Chung", "section_depth": 1, "content": content.strip()}]

    sections: List[Dict[str, Any]] = []
    if matches[0].start() > 0:
        intro = content[: matches[0].start()].strip()
        if intro:
            sections.append({"title": "Mở đầu", "section_path": "Mở đầu", "section_depth": 1, "content": intro})

    heading_stack: List[Dict[str, Any]] = []
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        level = len(match.group(1))
        title = match.group(2).strip()
        sec_content = content[start:end].strip()

        while heading_stack and heading_stack[-1]["level"] >= level:
            heading_stack.pop()
        heading_stack.append({"level": level, "title": title})

        path_titles = [h["title"] for h in heading_stack]
        sections.append(
            {
                "title": title,
                "section_path": " > ".join(path_titles),
                "section_depth": len(path_titles),
                "content": sec_content,
            }
        )
    return sections


def extract_atomic_blocks(text: str) -> List[str]:
    """Tách section thành các khối nguyên tử: HTML Table, Markdown Table, hoặc đoạn văn."""
    pattern = re.compile(
        r"(<table[^>]*>[\s\S]*?</table>|```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```|(?:\n|^)\|.+\|\n\|[\s:-|]+\|(?:\n\|.+\|)*)",
        re.MULTILINE | re.IGNORECASE,
    )
    blocks: List[str] = []
    last_end = 0
    for match in pattern.finditer(text):
        start, end = match.span()
        pre = text[last_end:start].strip()
        if pre:
            blocks.extend([p.strip() for p in re.split(r"\n{2,}", pre) if p.strip()])
        special = match.group(1).strip()
        if special:
            blocks.append(special)
        last_end = end

    post = text[last_end:].strip()
    if post:
        blocks.extend([p.strip() for p in re.split(r"\n{2,}", post) if p.strip()])
    return blocks


def recursive_token_aware_split(text: str, max_tokens: int = EFFECTIVE_BODY_TOKENS) -> List[str]:
    """Tách section thành các body chunks đảm bảo <= max_tokens."""
    if count_tokens(text) <= max_tokens:
        return [text.strip()]

    units = extract_atomic_blocks(text)
    processed_units: List[str] = []
    for unit in units:
        if count_tokens(unit) <= max_tokens:
            processed_units.append(unit)
        elif is_html_table(unit):
            processed_units.extend(split_large_html_table(unit, max_tokens))
        elif is_markdown_table(unit):
            processed_units.extend(split_large_markdown_table(unit, max_tokens))
        else:
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỹ0-9])", unit)
            curr = ""
            for s in sentences:
                cand = (curr + " " + s).strip() if curr else s
                if count_tokens(cand) <= max_tokens:
                    curr = cand
                else:
                    if curr:
                        processed_units.append(curr)
                    curr = s
            if curr:
                processed_units.append(curr)

    guaranteed: List[str] = []
    for u in processed_units:
        if count_tokens(u) <= max_tokens:
            guaranteed.append(u)
        else:
            guaranteed.extend(split_by_words_fallback(u, max_tokens))

    final_chunks: List[str] = []
    current_parts: List[str] = []
    for u in guaranteed:
        cand = "\n\n".join(current_parts + [u]).strip()
        if count_tokens(cand) <= max_tokens:
            current_parts.append(u)
        else:
            if current_parts:
                final_chunks.append("\n\n".join(current_parts).strip())
            current_parts = [u]
    if current_parts:
        final_chunks.append("\n\n".join(current_parts).strip())
    return final_chunks if final_chunks else [text.strip()]


def build_contextual_chunk(body_text: str, section_path: str, filename: str, category: str = "") -> str:
    """Áp dụng kỹ thuật Contextual Retrieval: chèn breadcrumb ngữ cảnh vào đầu chunk."""
    clean_body = body_text.strip()
    if clean_body.startswith("> [Ngữ cảnh:"):
        return clean_body
    doc_label = Path(filename).stem.replace("_", " ")
    cat_label = f"{category} | " if category else ""
    if section_path and section_path not in ("Chung", "Mở đầu"):
        header = f"> [Ngữ cảnh: {cat_label}{doc_label} > {section_path}]"
    else:
        header = f"> [Ngữ cảnh: {cat_label}{doc_label}]"
    return f"{header}\n\n{clean_body}"


def chunk_markdown_document(
    content: str,
    filename: str,
    category: str = "00_general_emergency",
    language: str | None = None,
    extra_meta: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """Tách 1 tài liệu Markdown đã làm sạch thành danh sách chunk chuẩn RAG."""
    lang = language or detect_language_from_filename(filename)
    sections = split_by_headings_with_path(content)
    doc_chunks: List[Dict[str, Any]] = []
    chunk_counter = 0
    extra = extra_meta or {}

    for sec in sections:
        chunks = recursive_token_aware_split(sec["content"], max_tokens=EFFECTIVE_BODY_TOKENS)
        for body in chunks:
            clean_body = body.strip()
            if len(clean_body) < MIN_CHUNK_CHARS:
                continue
            chunk_counter += 1
            full_text = build_contextual_chunk(clean_body, sec["section_path"], filename, category=category)
            token_count = count_tokens(full_text)
            ctype = detect_content_type(clean_body, sec["section_path"], category, filename)
            has_table = is_markdown_table(clean_body) or is_html_table(clean_body)
            has_equation = bool(re.search(r"\$[^\$\n]+\$|\$\$[\s\S]+?\$\$", clean_body))
            chunk_id = f"{Path(filename).stem}_c{chunk_counter:04d}"

            meta = {
                "chunk_id": chunk_id,
                "source": filename,
                "source_file": filename,
                "category": category,
                "topic": sec["section_path"],
                "section_title": sec["title"],
                "section_path": sec["section_path"],
                "section_depth": sec["section_depth"],
                "content_type": ctype,
                "language": lang,
                "token_count": token_count,
                "length_chars": len(full_text),
                "has_table": has_table,
                "has_equation": has_equation,
            }
            if extra.get("institution"):
                meta["institution"] = extra["institution"]
            if extra.get("source_url"):
                meta["source_url"] = extra["source_url"]
            if extra.get("title"):
                meta["title"] = extra["title"]

            doc_chunks.append(
                {
                    "id": chunk_id,
                    "chunk_id": chunk_id,
                    "text": full_text,
                    "source": filename,
                    "category": category,
                    "language": lang,
                    "topic": sec["section_path"],
                    "section_title": sec["title"],
                    "token_count": token_count,
                    "metadata": meta,
                }
            )
    return doc_chunks


def _load_catalog_categories() -> Dict[str, Dict[str, Any]]:
    info: Dict[str, Dict[str, Any]] = {}
    if not CATALOG_PATH.exists():
        return info
    try:
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        docs = raw.get("documents", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        for doc in docs:
            fname = doc.get("file_name") or doc.get("filename") or ""
            if fname:
                info[Path(fname).stem] = {
                    "category": doc.get("category", "00_general_emergency"),
                    "language": doc.get("language", detect_language_from_filename(fname)),
                    "institution": doc.get("institution", ""),
                    "source_url": doc.get("source_url", ""),
                    "title": doc.get("title", ""),
                }
    except Exception:
        pass
    return info


def process_chunking(input_dir: Path = INPUT_DIR, output_dir: Path = OUTPUT_DIR) -> List[Dict[str, Any]]:
    """Chạy chunking toàn bộ `data/06_rag_dataset/cleaned/` -> `all_chunks.json`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    md_files = sorted(input_dir.rglob("*.md"))
    if not md_files:
        logger.warning("Chưa có file markdown nào trong %s. Hãy chạy clean_markdown.py trước!", input_dir)
        return []

    catalog_info = _load_catalog_categories()
    all_chunks: List[Dict[str, Any]] = []
    for file_path in md_files:
        stem = file_path.stem
        rel_cat = file_path.parent.name if file_path.parent != input_dir else "00_general_emergency"
        cmeta = catalog_info.get(stem, {})
        cat = cmeta.get("category", rel_cat)
        lang = cmeta.get("language", detect_language_from_filename(file_path.name))
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        doc_chunks = chunk_markdown_document(content, file_path.name, category=cat, language=lang, extra_meta=cmeta)
        all_chunks.extend(doc_chunks)
        logger.info("📄 %s [%s/%s] -> %d chunks", file_path.name, cat, lang, len(doc_chunks))

    out_file = output_dir / "all_chunks.json"
    out_file.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("✅ Hoàn tất chunking: %d chunks -> %s", len(all_chunks), out_file)
    return all_chunks


if __name__ == "__main__":
    process_chunking()
