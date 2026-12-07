"""
Script kiểm định chất lượng (QA Scorecard) cho dữ liệu Markdown đã làm sạch của SOSMAP.
Kiểm tra: NFC, ký tự điều khiển, zero-width, thẻ <!-- page: X -->, mục lục TOC,
HTML noise, link ảnh local chết, cân bằng fence code block và KaTeX `$`.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parents[2]
CLEANED_DIR = BASE_DIR / "data" / "06_rag_dataset" / "cleaned"
REPORTS_DIR = BASE_DIR / "reports"


def validate_cleaned_markdown(text: str) -> Dict[str, Any]:
    """Đánh giá một nội dung Markdown theo 9 tiêu chí QA chuẩn RAG."""
    n_nfc_diff = 0 if text == unicodedata.normalize("NFC", text) else 1
    ctrl_chars = len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", text))
    zw_chars = len(re.findall(r"[\u200b-\u200d\ufeff\xad]", text))
    page_comments = len(re.findall(r"<!--\s*page:\s*\d+\s*-->", text))
    toc_dots = len(re.findall(r"^\s*[-*•]?\s*[a-zA-Zà-ỹÀ-Ỹ0-9][^\n]*?\s*\.{4,}\s*\d+\s*$", text, flags=re.MULTILINE))
    html_noise = len(re.findall(r"<small><span class=['\"]docvortex-page-footnote", text, flags=re.I))
    local_img_links = len(re.findall(r"!\[.*?\]\((?!https?://).*?\)", text))

    fences = len(re.findall(r"^```", text, flags=re.MULTILINE))
    fence_balanced = fences % 2 == 0

    prose = re.sub(r"```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```", "", text, flags=re.MULTILINE).replace(r"\$", "")
    single_dollars = len(re.findall(r"(?<!\$)\$(?!\$)", prose))
    double_dollars = prose.count("$$")
    katex_balanced = (single_dollars % 2 == 0) and (double_dollars % 2 == 0)

    passed = (
        n_nfc_diff == 0
        and ctrl_chars == 0
        and zw_chars == 0
        and page_comments == 0
        and toc_dots == 0
        and html_noise == 0
        and local_img_links == 0
        and fence_balanced
        and katex_balanced
        and len(text.strip()) > 0
    )

    return {
        "chars": len(text),
        "lines": len(text.splitlines()),
        "nfc_valid": n_nfc_diff == 0,
        "ctrl_chars": ctrl_chars,
        "zw_chars": zw_chars,
        "page_comments": page_comments,
        "toc_dots": toc_dots,
        "html_noise": html_noise,
        "local_img_links": local_img_links,
        "fence_balanced": fence_balanced,
        "katex_balanced": katex_balanced,
        "passed": passed,
    }


def run_validation(cleaned_dir: Path = CLEANED_DIR, reports_dir: Path = REPORTS_DIR) -> Dict[str, Any]:
    """Chạy kiểm định QA trên toàn bộ file .md trong `data/06_rag_dataset/cleaned/`."""
    md_files = sorted(cleaned_dir.rglob("*.md"))
    reports_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    passed_count = 0
    for md_path in md_files:
        metrics = validate_cleaned_markdown(md_path.read_text(encoding="utf-8", errors="ignore"))
        metrics["file"] = str(md_path.relative_to(cleaned_dir))
        if metrics["passed"]:
            passed_count += 1
        rows.append(metrics)

    csv_path = reports_dir / "data_cleaning_scorecard.csv"
    if rows:
        fieldnames = list(rows[0].keys())
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    summary = {
        "total_files": len(rows),
        "passed_files": passed_count,
        "failed_files": len(rows) - passed_count,
        "pass_rate": round((passed_count / max(len(rows), 1)) * 100, 2),
        "failed_list": [r["file"] for r in rows if not r["passed"]],
    }
    summary_path = reports_dir / "data_cleaning_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    run_validation()
