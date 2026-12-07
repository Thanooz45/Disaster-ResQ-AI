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


@router.get("/providers/status")
def get_provider_status(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    """Return bounded provider health and configuration, never implying live availability."""
    weather = (settings.weather_provider or "none").strip().lower()
    routing = (settings.routing_provider or "none").strip().lower()
    imagery = (settings.imagery_provider or "none").strip().lower()
    alerts = (settings.alert_provider or "mock").strip().lower()
    return {
        "items": [
            {
                "name": "weather",
                "provider": weather,
                "status": "configured" if weather in {"open_meteo", "demo"} else "unavailable",
                "freshness_policy": "periodic request; source timestamp required",
            },
            {
                "name": "routing",
                "provider": routing,
                "status": "configured" if routing not in {"none", "disabled", ""} else "unavailable",
                "freshness_policy": "candidate route only; closure observations control exclusions",
            },
            {
                "name": "imagery",
                "provider": imagery,
                "status": "configured" if imagery not in {"none", "disabled", ""} else "unavailable",
                "freshness_policy": "provider acquisition time and license required",
            },
            {
                "name": "alerts",
                "provider": alerts,
                "status": "mock_only" if alerts == "mock" else ("configured" if alerts not in {"none", "disabled", ""} else "unavailable"),
                "freshness_policy": "delivery requires explicit approval and confirmation",
            },
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
