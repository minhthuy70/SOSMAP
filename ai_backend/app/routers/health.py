# -*- coding: utf-8 -*-
"""Health Router for SOSMAP AI Backend."""
from fastapi import APIRouter
from app.core.config import settings
from app.services.rag_service import rag_service

router = APIRouter(tags=["Health"])


@router.get("/health")
async def check_health():
    stats = rag_service.get_stats()
    return {
        "status": "ok",
        "service": settings.PROJECT_NAME,
        "environment": settings.ENVIRONMENT,
        "rag_status": stats.get("status"),
        "total_vectors": stats.get("total_records", 0),
        "collections": stats.get("collections", {}),
    }
