# -*- coding: utf-8 -*-
"""Tutor / Emergency AI Chat Router (Text + Multimodal)."""
import logging
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status
from pydantic import BaseModel

from app.services.file_extractor import FileSecurityError
from app.services.image_extractor import ImageExtractorError
from app.services.multimodal_service import multimodal_service
from app.services.tutor_service import tutor_service

logger = logging.getLogger("SOSMAPTutorRouter")
router = APIRouter(prefix="/tutor", tags=["SOSMAP Emergency AI"])


class TextChatRequest(BaseModel):
    prompt: str
    language: Optional[str] = "emergency_rag"


@router.post("/chat")
async def chat_text_only(req: TextChatRequest):
    try:
        result = await tutor_service.generate_response(
            prompt=req.prompt,
            persona=req.language or "emergency_rag",
        )
        return {
            "status": "success",
            "reply": result["reply"],
            "sources": result["sources"],
            "suggestedFollowUps": result["follow_ups"],
        }
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/multimodal-chat")
async def chat_multimodal(
    prompt: str = Form(""),
    language: Optional[str] = Form("emergency_rag"),
    code_files: List[UploadFile] = File(default=[]),
    image_files: List[UploadFile] = File(default=[]),
):
    try:
        processed_files = []
        for f in code_files:
            if f.filename:
                raw = await f.read()
                processed_files.append(multimodal_service.process_document_file(raw, f.filename))

        processed_images = []
        for img in image_files:
            if img.filename:
                raw = await img.read()
                mime = img.content_type or "image/png"
                processed_images.append(await multimodal_service.process_image_vision(raw, img.filename, mime))

        result = await tutor_service.generate_response(
            prompt=prompt,
            persona=language or "emergency_rag",
            files_data=processed_files,
            images_data=processed_images,
        )
        return {
            "status": "success",
            "reply": result["reply"],
            "sources": result["sources"],
            "suggestedFollowUps": result["follow_ups"],
            "filesCount": len(processed_files),
            "imagesCount": len(processed_images),
        }
    except (FileSecurityError, ImageExtractorError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Multimodal chat error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
