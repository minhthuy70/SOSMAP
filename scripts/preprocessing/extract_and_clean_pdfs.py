# -*- coding: utf-8 -*-
"""
Stage A - Step 1: Extract & Clean Text from 72 Authentic Official PDFs
Reads data/01_original_documents/catalog_authentic_documents.json,
extracts clean Unicode NFC text per page with PyMuPDF, detects section headings,
and outputs structured cleaned JSON records to data/06_rag_dataset/cleaned/.
"""
import re
import json
import unicodedata
from pathlib import Path
from typing import List, Dict, Any
import pymupdf

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ORIG_DIR = ROOT_DIR / "data" / "01_original_documents"
CATALOG_PATH = ORIG_DIR / "catalog_authentic_documents.json"
CLEANED_DIR = ROOT_DIR / "data" / "06_rag_dataset" / "cleaned"
MANIFEST_DIR = ROOT_DIR / "data" / "06_rag_dataset" / "manifests"


def clean_page_text(raw: str) -> str:
    """Normalize Vietnamese/English Unicode and remove noisy control/whitespace artifacts."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    # Join hyphenated line breaks in English PDFs
    text = re.sub(r"([a-zA-Z])-\n([a-zA-Z])", r"\1\2", text)
    # Collapse >2 consecutive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Strip trailing spaces per line
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(lines).strip()


def detect_page_heading(text: str, fallback: str) -> str:
    """Detect most likely section heading from top lines of a PDF page."""
    for ln in text.split("\n")[:8]:
        s = ln.strip()
        if 6 <= len(s) <= 120 and not s.endswith(".") and not s.isdigit():
            if re.match(r"^(Chương|Mục|Điều|Phần|Bước|Chapter|Section|\d+\.|[IVX]+\.)", s, re.IGNORECASE) or s.isupper():
                return s
    for ln in text.split("\n")[:4]:
        s = ln.strip()
        if 8 <= len(s) <= 100 and not s.isdigit():
            return s
    return fallback


def main():
    assert CATALOG_PATH.exists(), f"Missing catalog: {CATALOG_PATH}"
    catalog: List[Dict[str, Any]] = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    CLEANED_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    summary_items = []
    total_pages_extracted = 0
    total_chars = 0
    text_docs = 0
    poster_docs = 0

    for entry in catalog:
        pdf_path = ROOT_DIR / entry["relative_path"]
        if not pdf_path.exists():
            print(f"[WARN] Missing PDF: {pdf_path}")
            continue

        doc = pymupdf.open(str(pdf_path))
        pages_data = []
        doc_chars = 0

        for idx, page in enumerate(doc, start=1):
            cleaned = clean_page_text(page.get_text("text") or "")
            doc_chars += len(cleaned)
            if cleaned:
                heading = detect_page_heading(cleaned, entry["title"])
                pages_data.append({
                    "page": idx,
                    "heading": heading,
                    "text": cleaned,
                })
        doc.close()

        # For visual infographic posters (scanned/vectorized graphics with minimal selectable text),
        # preserve an authentic metadata/topic descriptor record so the poster remains discoverable.
        is_poster_only = doc_chars < 60
        if is_poster_only:
            poster_docs += 1
            pages_data = [{
                "page": 1,
                "heading": entry["title"],
                "text": (
                    f"Tài liệu/Poster chính thống: {entry['title']}. "
                    f"Cơ quan ban hành: {entry['institution']}. "
                    f"Danh mục: {entry['category']}. Tệp gốc: {entry['filename']}."
                ),
                "is_visual_poster_metadata": True,
            }]
        else:
            text_docs += 1

        total_pages_extracted += len(pages_data)
        total_chars += sum(len(p["text"]) for p in pages_data)

        out_obj = {
            "id": entry["id"],
            "category": entry["category"],
            "language": entry["language"],
            "title": entry["title"],
            "institution": entry["institution"],
            "filename": entry["filename"],
            "relative_path": entry["relative_path"],
            "source_url": entry.get("source_url", ""),
            "page_count": entry["page_count"],
            "is_visual_poster_metadata": is_poster_only,
            "pages": pages_data,
        }
        out_file = CLEANED_DIR / f"{entry['id']}.json"
        out_file.write_text(json.dumps(out_obj, ensure_ascii=False, indent=2), encoding="utf-8")

        summary_items.append({
            "id": entry["id"],
            "filename": entry["filename"],
            "pages_with_text": len(pages_data),
            "chars": sum(len(p["text"]) for p in pages_data),
            "is_visual_poster_metadata": is_poster_only,
        })

    manifest = {
        "total_documents": len(summary_items),
        "text_rich_documents": text_docs,
        "visual_poster_documents": poster_docs,
        "total_extracted_pages": total_pages_extracted,
        "total_characters": total_chars,
        "documents": summary_items,
    }
    (MANIFEST_DIR / "cleaning_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Cleaned {len(summary_items)} official PDFs "
        f"(text_rich={text_docs}, visual_posters={poster_docs}, pages={total_pages_extracted}, chars={total_chars:,})."
    )


if __name__ == "__main__":
    main()
