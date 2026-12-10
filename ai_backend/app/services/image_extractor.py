# -*- coding: utf-8 -*-
"""
Secure Multimodal Image Extractor (Vision Scene & Incident OCR) for SOSMAP AI Backend.
Validates PNG/JPG/WEBP via magic bytes + PIL, optimizes dimensions,
and uses Gemini Vision REST API (with safe offline fallback when no API key is set).
"""
import os
import re
import io
import base64
import asyncio
import hashlib
import logging
from typing import Dict, Any, Optional, Tuple
import requests

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from app.core.config import settings

logger = logging.getLogger("SOSMAPImageExtractor")

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_DIMENSION = 2048

ALLOWED_IMAGE_MIMES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}

VISION_EMERGENCY_PROMPT = """Bạn là chuyên gia phân tích hình ảnh hiện trường sự cố & tài liệu khẩn cấp của hệ thống SOSMAP.
Hãy quan sát kỹ bức ảnh này và trích xuất thông tin trung thực, khách quan:
1. Mô tả ngắn gọn tình huống/văn bản hiển thị trong ảnh (cháy nổ, ngập lụt, sạt lở, tai nạn giao thông, vết thương, biển cảnh báo, hoặc văn bản hướng dẫn).
2. Nhận diện các mối nguy hiểm hiện hữu (điện hở, khói lửa, nước chảy xiết, đổ sập, rò rỉ hóa chất, tắc đường...).
3. Trích nguyên văn chữ/biển báo/mã lỗi nếu ảnh có chứa văn bản.
Không bịa đặt thông tin không xuất hiện trong ảnh. Trả lời bằng tiếng Việt súc tích."""


class ImageExtractorError(Exception):
    """Raised when image validation fails."""


class ImageExtractor:
    def __init__(self, max_size_bytes: int = MAX_IMAGE_SIZE_BYTES):
        self.max_size_bytes = max_size_bytes
        self.api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        if not filename:
            return "scene_image.png"
        cleaned = os.path.basename(filename.replace("\x00", "").strip())
        cleaned = re.sub(r"\.\.+[/\\?]", "", cleaned)
        cleaned = re.sub(r"[^a-zA-Z0-9_\.\- ]", "_", cleaned)
        return cleaned or "scene_image.png"

    @staticmethod
    def detect_mime_type(image_bytes: bytes) -> Optional[str]:
        if not image_bytes or len(image_bytes) < 12:
            return None
        if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if image_bytes.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
            return "image/webp"
        if PIL_AVAILABLE:
            try:
                with Image.open(io.BytesIO(image_bytes)) as img:
                    fmt = (img.format or "").lower()
                    if fmt == "png":
                        return "image/png"
                    if fmt in ("jpeg", "jpg"):
                        return "image/jpeg"
                    if fmt == "webp":
                        return "image/webp"
            except Exception:
                return None
        return None

    def validate_image(self, image_bytes: bytes, filename: str) -> Tuple[bool, Optional[str], Optional[str]]:
        if not image_bytes:
            return False, "File ảnh rỗng (0 bytes).", None
        if len(image_bytes) > self.max_size_bytes:
            return False, f"Ảnh vượt quá giới hạn {self.max_size_bytes / (1024*1024):.0f} MB.", None
        mime = self.detect_mime_type(image_bytes)
        if not mime or mime not in ALLOWED_IMAGE_MIMES:
            return False, f"Định dạng ảnh '{filename}' không hợp lệ. Chỉ chấp nhận PNG, JPG, JPEG, WEBP.", None
        return True, None, mime

    @staticmethod
    def preprocess_image(image_bytes: bytes, mime_type: str) -> bytes:
        if not PIL_AVAILABLE:
            return image_bytes
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                w, h = img.size
                if max(w, h) <= MAX_IMAGE_DIMENSION:
                    return image_bytes
                ratio = MAX_IMAGE_DIMENSION / float(max(w, h))
                resized = img.resize((int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                fmt = "PNG" if mime_type == "image/png" else ("WEBP" if mime_type == "image/webp" else "JPEG")
                if fmt == "JPEG" and resized.mode in ("RGBA", "P"):
                    resized = resized.convert("RGB")
                resized.save(buf, format=fmt, quality=88)
                return buf.getvalue()
        except Exception:
            return image_bytes

    def _call_vision_rest(self, img_bytes: bytes, mime_type: str) -> str:
        api_key = self.api_key or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            return ""
        model = settings.GEMINI_MODEL or "gemini-3.5-flash-lite"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
        payload = {
            "contents": [{
                "parts": [
                    {"text": VISION_EMERGENCY_PROMPT},
                    {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(img_bytes).decode("ascii")}},
                ]
            }],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 768},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        return data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")

    async def extract_image(self, image_bytes: bytes, filename: str, mime_type: Optional[str] = None) -> Dict[str, Any]:
        safe_name = self.sanitize_filename(filename)
        ok, err, detected_mime = self.validate_image(image_bytes, safe_name)
        if not ok:
            raise ImageExtractorError(err)

        final_mime = detected_mime or mime_type or "image/png"
        processed = self.preprocess_image(image_bytes, final_mime)
        sha256 = hashlib.sha256(image_bytes).hexdigest()

        width, height = 0, 0
        if PIL_AVAILABLE:
            try:
                with Image.open(io.BytesIO(processed)) as im:
                    width, height = im.size
            except Exception:
                pass

        extracted_text = ""
        vision_used = False
        try:
            extracted_text = await asyncio.to_thread(self._call_vision_rest, processed, final_mime)
            vision_used = bool(extracted_text.strip())
        except Exception as e:
            logger.warning(f"Gemini Vision unavailable ({e}), using metadata fallback.")

        if not extracted_text.strip():
            extracted_text = f"Ảnh hiện trường đính kèm: {safe_name} ({width}x{height}px, {final_mime})."

        return {
            "filename": safe_name,
            "mime_type": final_mime,
            "size_bytes": len(image_bytes),
            "dimensions": f"{width}x{height}" if width else "unknown",
            "sha256": sha256,
            "vision_ocr_used": vision_used,
            "extracted_text": extracted_text,
            "detected_hazards": [],
        }


image_extractor = ImageExtractor()
