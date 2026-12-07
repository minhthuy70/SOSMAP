"""Unit tests for SOSMAP FileExtractor security & text extraction."""

import sys
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.file_extractor import FileExtractor, FileSecurityError


def test_sanitize_filename_blocks_traversal():
    ext = FileExtractor()
    assert ext.sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert "/" not in ext.sanitize_filename("dir/sub\\report.md")


def test_rejects_disallowed_and_binary_executables():
    ext = FileExtractor()
    with pytest.raises(FileSecurityError):
        ext.extract_file(b"MZ\x90\x00binary", "payload.exe")
    with pytest.raises(FileSecurityError):
        ext.extract_file(b"MZ\x90\x00fake_text", "report.txt")
    with pytest.raises(FileSecurityError):
        ext.extract_file(b"PK\x03\x04zipdata", "archive.txt")


def test_extracts_valid_markdown_and_json():
    ext = FileExtractor()
    md = ext.extract_file("# Hướng dẫn PCCC 114\n\nDi chuyển theo thang bộ.".encode("utf-8"), "pccc.md")
    assert md["file_type"] == "markdown"
    assert "thang bộ" in md["raw_content"]
    assert md["line_count"] >= 2

    js = ext.extract_file('{"hotline": 115}'.encode("utf-8"), "sos.json")
    assert js["file_type"] == "json"
    assert "115" in js["raw_content"]
