# -*- coding: utf-8 -*-
"""
Stage A - Step 2: Semantic & Paragraph-Aware Chunking for SOSMAP Official PDFs
Reads cleaned JSON documents from data/06_rag_dataset/cleaned/,
creates overlapping chunks with section/page/institution provenance,
classifies chunks into 'protocol' vs 'guideline' for Dual-Collection RAG,
and saves data/06_rag_dataset/chunks/all_chunks.json + chunk_manifest.json.
"""
import re
import json
from pathlib import Path
from typing import List, Dict, Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CLEANED_DIR = ROOT_DIR / "data" / "06_rag_dataset" / "cleaned"
CHUNKS_DIR = ROOT_DIR / "data" / "06_rag_dataset" / "chunks"
MANIFEST_DIR = ROOT_DIR / "data" / "06_rag_dataset" / "manifests"

MAX_CHUNK_CHARS = 1200
OVERLAP_CHARS = 180
MIN_CHUNK_CHARS = 60

PROTOCOL_PATTERN = re.compile(
    r"(?:bước\s*\d+|quy\s*trình|xử\s*trí|sơ\s*cứu|cấp\s*cứu|thoát\s*nạn|không\s*được|"
    r"tuyệt\s*đối|gọi\s*(?:112|113|114|115)|step\s*\d+|checklist|what\s*to\s*do|during\s*a|"
    r"do\s*not|evacuat|first\s*aid|cpr|emergency\s*kit|call\s*911)",
    re.IGNORECASE,
)


def split_paragraphs_with_overlap(text: str, max_chars: int = MAX_CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> List[str]:
    """Split text along paragraph/sentence boundaries with sliding overlap."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []

    raw_chunks: List[str] = []
    buf = ""
    for p in paragraphs:
        if len(buf) + len(p) + 2 <= max_chars:
            buf = f"{buf}\n\n{p}".strip() if buf else p
        else:
            if buf:
                raw_chunks.append(buf)
            if len(p) > max_chars:
                # Split oversized paragraph by sentence or line
                parts = re.split(r"(?<=[.!?\n])\s+", p)
                sub = ""
                for s in parts:
                    s = s.strip()
                    if not s:
                        continue
                    if len(sub) + len(s) + 1 <= max_chars:
                        sub = f"{sub} {s}".strip() if sub else s
                    else:
                        if sub:
                            raw_chunks.append(sub)
                        # Hard-slice if single sentence exceeds max_chars
                        while len(s) > max_chars:
                            raw_chunks.append(s[:max_chars])
                            s = s[max_chars - overlap :]
                        sub = s
                buf = sub
            else:
                # Seed new buffer with overlap tail from previous chunk
                tail = raw_chunks[-1][-overlap:].strip() if raw_chunks else ""
                buf = f"{tail}\n\n{p}".strip() if tail and len(tail) + len(p) + 2 <= max_chars else p

    if buf:
        raw_chunks.append(buf)

    return [c.strip() for c in raw_chunks if len(c.strip()) >= MIN_CHUNK_CHARS]


def main():
    cleaned_files = sorted(CLEANED_DIR.glob("*.json"))
    assert cleaned_files, f"No cleaned files in {CLEANED_DIR}"

    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    all_chunks: List[Dict[str, Any]] = []
    by_category: Dict[str, int] = {}
    by_language: Dict[str, int] = {}
    by_type: Dict[str, int] = {"protocol": 0, "guideline": 0}

    for cf in cleaned_files:
        doc_obj = json.loads(cf.read_text(encoding="utf-8"))
        doc_id = doc_obj["id"]
        pages = doc_obj.get("pages", [])
        chunk_idx = 0

        # Group consecutive pages up to ~3000 chars for coherent cross-page paragraph flow
        page_groups: List[Dict[str, Any]] = []
        grp_text = []
        grp_start = None
        grp_end = None
        grp_heading = ""

        for p in pages:
            p_num = p["page"]
            p_txt = p["text"]
            if grp_start is None:
                grp_start = p_num
                grp_heading = p.get("heading") or doc_obj["title"]
            if sum(len(x) for x in grp_text) + len(p_txt) > 3200 and grp_text:
                page_groups.append({
                    "page_start": grp_start,
                    "page_end": grp_end,
                    "heading": grp_heading,
                    "text": "\n\n".join(grp_text),
                })
                grp_text = [p_txt]
                grp_start = p_num
                grp_end = p_num
                grp_heading = p.get("heading") or doc_obj["title"]
            else:
                grp_text.append(p_txt)
                grp_end = p_num

        if grp_text:
            page_groups.append({
                "page_start": grp_start or 1,
                "page_end": grp_end or 1,
                "heading": grp_heading or doc_obj["title"],
                "text": "\n\n".join(grp_text),
            })

        for grp in page_groups:
            pieces = split_paragraphs_with_overlap(grp["text"])
            if not pieces and doc_obj.get("is_visual_poster_metadata"):
                pieces = [grp["text"]]
            for piece in pieces:
                chunk_idx += 1
                ctype = "protocol" if PROTOCOL_PATTERN.search(piece) else "guideline"
                cid = f"{doc_id}_C{chunk_idx:04d}"
                rec = {
                    "id": cid,
                    "doc_id": doc_id,
                    "category": doc_obj["category"],
                    "language": doc_obj["language"],
                    "institution": doc_obj["institution"],
                    "source_file": doc_obj["filename"],
                    "source_url": doc_obj.get("source_url", ""),
                    "title": doc_obj["title"],
                    "section_title": grp["heading"],
                    "page_start": grp["page_start"],
                    "page_end": grp["page_end"],
                    "content_type": ctype,
                    "char_count": len(piece),
                    "text": piece,
                }
                all_chunks.append(rec)
                by_category[doc_obj["category"]] = by_category.get(doc_obj["category"], 0) + 1
                by_language[doc_obj["language"]] = by_language.get(doc_obj["language"], 0) + 1
                by_type[ctype] = by_type.get(ctype, 0) + 1

    out_chunks = CHUNKS_DIR / "all_chunks.json"
    out_chunks.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "total_chunks": len(all_chunks),
        "total_documents": len(cleaned_files),
        "by_category": by_category,
        "by_language": by_language,
        "by_content_type": by_type,
        "avg_chars": round(sum(c["char_count"] for c in all_chunks) / max(1, len(all_chunks)), 1),
    }
    (MANIFEST_DIR / "chunk_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(all_chunks):,} chunks from {len(cleaned_files)} documents. Manifest: {manifest}")


if __name__ == "__main__":
    main()
