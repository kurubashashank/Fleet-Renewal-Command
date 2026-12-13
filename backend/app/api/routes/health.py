"""Health and configuration endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from ...config import settings
from ...services.llm_service import llm_service

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "ai": llm_service.get_status(),
    }


@router.get("/settings")
def get_settings() -> dict:
    return settings.sanitized_summary()
