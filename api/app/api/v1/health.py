"""Health, readiness, and capability endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Response, status

from app.core.capabilities import build_capabilities
from app.core.config import Settings, get_settings
from app.db.session import check_db_readiness

router = APIRouter(tags=["system"])


@router.get("/health")
def get_health(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """Process liveness probe."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "data_mode_default": settings.data_mode_default,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def get_ready(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Readiness probe verifying PostgreSQL and PostGIS connectivity."""
    db_status = check_db_readiness()
    is_ready = db_status.get("database") == "ok" and db_status.get("postgis") in {
        "ok",
        "not_applicable_sqlite",
    }
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if is_ready else "not_ready",
        "checks": db_status,
        "capabilities": build_capabilities(settings),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/capabilities")
def get_capabilities(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """Report actual configured model and integration capabilities."""
    return build_capabilities(settings)
