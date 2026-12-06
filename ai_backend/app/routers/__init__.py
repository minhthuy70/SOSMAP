# -*- coding: utf-8 -*-
"""Routers export."""
from app.routers.health import router as health_router
from app.routers.tutor import router as tutor_router
from app.routers.knowledge import router as knowledge_router

__all__ = ["health_router", "tutor_router", "knowledge_router"]
