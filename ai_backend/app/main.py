# -*- coding: utf-8 -*-
"""SOSMAP Emergency AI & Multimodal RAG FastAPI Application."""
import sys
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

AI_BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = AI_BACKEND_DIR.parent
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import settings
from app.routers import health_router, tutor_router, knowledge_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="Multimodal RAG Emergency AI Service for SOSMAP",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

origins = settings.BACKEND_CORS_ORIGINS if isinstance(settings.BACKEND_CORS_ORIGINS, list) else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if "*" not in origins else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(tutor_router, prefix="/api")
app.include_router(knowledge_router, prefix="/api")
app.include_router(health_router, prefix="/api/v1")
app.include_router(tutor_router, prefix="/api/v1")
app.include_router(knowledge_router, prefix="/api/v1")

mineru_static_path = (ROOT_DIR / settings.MINERU_STATIC_DIR).resolve()
if mineru_static_path.exists():
    app.mount("/static/mineru", StaticFiles(directory=str(mineru_static_path)), name="mineru_static")


@app.get("/")
async def root():
    return {
        "name": settings.PROJECT_NAME,
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "health": "/api/health",
    }
