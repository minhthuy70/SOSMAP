# -*- coding: utf-8 -*-
"""
Secure Multimodal Document & Text Extractor for SOSMAP AI Backend.
Supports .pdf, .txt, .md, .csv, .json, .xml, .yaml, .yml, .log, .docx.
Enforces size bounds, anti-path-traversal, and dangerous executable blocking.
"""
import os
import re
import io
import hashlib
import logging
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("SOSMAPFileExtractor")

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_DOC_EXTENSIONS: Dict[str, str] = {
    ".pdf": "pdf",
    ".txt": "text",
    ".md": "markdown",
    ".csv": "csv",
    ".json": "json",
    ".xml": "xml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".log": "log",
    ".docx": "docx",
}

DISALLOWED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".bin", ".sh", ".bat", ".cmd", ".vbs",
    ".ps1", ".msi", ".jar", ".class", ".pyc", ".zip", ".tar", ".gz",
    ".7z", ".rar", ".iso",
}

EXECUTABLE_MAGIC_HEADERS = [
    b"MZ",
    b"\x7fELF",
    b"\xca\xfe\xba\xbe",
    b"\x1f\x8b\x08",
    b"Rar!\x1a\x07",
    b"7z\xbc\xaf\x27\x1c",
]


class FileSecurityError(Exception):
    """Raised when uploaded file fails security validation."""


class FileExtractor:
    def __init__(self, max_size_bytes: int = MAX_FILE_SIZE_BYTES):
        self.max_size_bytes = max_size_bytes

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        if not filename:
            return "unnamed_document.txt"
        cleaned = os.path.basename(filename.replace("\x00", "").strip())
        cleaned = re.sub(r"\.\.+[/\\?]", "", cleaned)
        cleaned = re.sub(r"[^a-zA-Z0-9_\.\- ]", "_", cleaned)
        if not cleaned or cleaned.startswith("."):
            ext = os.path.splitext(filename)[1].lower()
            return f"upload{ext}" if ext in ALLOWED_DOC_EXTENSIONS else "upload.txt"
        return cleaned

    @staticmethod
    def is_executable_binary(content_bytes: bytes, ext: str) -> bool:
        if not content_bytes:
            return False
        for magic in EXECUTABLE_MAGIC_HEADERS:
            if content_bytes.startswith(magic):
                return True
        # Reject ZIP unless it's .docx (OOXML is zip-based)
        if content_bytes.startswith(b"PK\x03\x04") and ext != ".docx":
            return True
        if ext not in (".pdf", ".docx"):
            sample = content_bytes[:4096]
            if b"\x00" in sample:
                return True
            non_printable = sum(1 for b in sample if (b < 32 and b not in (9, 10, 13)) or b == 127)
            if sample and (non_printable / len(sample)) > 0.05:
                return True
        return False

    def validate_file(self, content_bytes: bytes, filename: str) -> Tuple[bool, Optional[str]]:
        if not content_bytes:
            return False, "Tệp rỗng (0 bytes)."
        if len(content_bytes) > self.max_size_bytes:
            return False, f"Tệp vượt quá giới hạn {self.max_size_bytes / (1024*1024):.0f} MB."
        ext = os.path.splitext(filename or "")[1].lower()
        if ext in DISALLOWED_EXTENSIONS:
            return False, f"Định dạng '{ext}' bị từ chối vì lý do bảo mật."
        if ext not in ALLOWED_DOC_EXTENSIONS:
            return False, f"Định dạng '{ext}' chưa được hỗ trợ."
        if self.is_executable_binary(content_bytes, ext):
            return False, "Phát hiện nội dung nhị phân không hợp lệ hoặc tệp thực thi giả mạo."
        return True, None

    def extract_file(self, content_bytes: bytes, filename: str) -> Dict[str, Any]:
        safe_name = self.sanitize_filename(filename)
        ok, err = self.validate_file(content_bytes, safe_name)
        if not ok:
            raise FileSecurityError(err)

        ext = os.path.splitext(safe_name)[1].lower()
        file_type = ALLOWED_DOC_EXTENSIONS.get(ext, "text")
        sha256 = hashlib.sha256(content_bytes).hexdigest()

        raw_text = ""
        if ext == ".pdf":
            try:
                import pymupdf
                doc = pymupdf.open(stream=content_bytes, filetype="pdf")
                raw_text = "\n\n".join(page.get_text("text") or "" for page in doc).strip()
                doc.close()
            except Exception:
                import pypdf
                reader = pypdf.PdfReader(io.BytesIO(content_bytes))
                raw_text = "\n\n".join((p.extract_text() or "") for p in reader.pages).strip()
        elif ext == ".docx":
            try:
                import docx
                doc = docx.Document(io.BytesIO(content_bytes))
                raw_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
            except Exception:
                raw_text = ""
        else:
            try:
                raw_text = content_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raw_text = content_bytes.decode("latin-1", errors="replace")

        lines = raw_text.splitlines()
        return {
            "filename": safe_name,
            "file_type": file_type,
            "size_bytes": len(content_bytes),
            "sha256": sha256,
            "line_count": len(lines),
            "raw_content": raw_text[:25000],
            "formatted_markdown": f"### Tệp đính kèm: `{safe_name}` ({file_type})\n```text\n{raw_text[:6000]}\n```",
        }


file_extractor = FileExtractor()
