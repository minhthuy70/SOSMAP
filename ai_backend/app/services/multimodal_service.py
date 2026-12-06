# -*- coding: utf-8 -*-
"""Multimodal Processing Facade for SOSMAP AI Backend."""
from typing import Dict, Any
from app.services.file_extractor import file_extractor
from app.services.image_extractor import image_extractor


class MultimodalService:
    @staticmethod
    def process_document_file(content_bytes: bytes, filename: str) -> Dict[str, Any]:
        return file_extractor.extract_file(content_bytes, filename)

    @staticmethod
    async def process_image_vision(image_bytes: bytes, filename: str, mime_type: str = "image/png") -> Dict[str, Any]:
        return await image_extractor.extract_image(image_bytes, filename, mime_type)


multimodal_service = MultimodalService()
