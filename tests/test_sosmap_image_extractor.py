"""Unit tests for SOSMAP ImageExtractor validation & offline scene fallback."""

import io
import sys
from pathlib import Path
import pytest
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.image_extractor import ImageExtractor


def _make_png_bytes(width: int = 32, height: int = 32) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(220, 40, 40)).save(buf, format="PNG")
    return buf.getvalue()


def test_detects_png_magic_and_rejects_fake_image():
    ext = ImageExtractor()
    png = _make_png_bytes()
    ok, err, mime = ext.validate_image(png, "fire_scene.png")
    assert ok is True
    assert err is None
    assert mime == "image/png"

    ok_bad, err_bad, _ = ext.validate_image(b"not_an_image_payload_1234", "fake.png")
    assert ok_bad is False
    assert err_bad is not None


def test_offline_extract_image_returns_structured_metadata(monkeypatch):
    import asyncio

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("app.services.image_extractor.settings.GEMINI_API_KEY", "")
    ext = ImageExtractor()
    ext.api_key = ""
    res = asyncio.run(ext.extract_image(_make_png_bytes(), "../scene_flood.png", "image/png"))
    assert res["filename"] == "scene_flood.png"
    assert res["mime_type"] == "image/png"
    assert res["size_bytes"] > 0
    assert "scene_flood.png" in res["extracted_text"]
