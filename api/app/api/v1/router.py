"""Top-level API v1 router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.analysis import router as analysis_router
from app.api.v1.auth import router as auth_router
from app.api.v1.coordination import router as coordination_router
from app.api.v1.events import router as events_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.health import router as health_router
from app.api.v1.impact_priority import router as impact_priority_router
from app.api.v1.planning import router as planning_router
from app.api.v1.system import router as system_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(evidence_router)
api_v1_router.include_router(analysis_router)
api_v1_router.include_router(impact_priority_router)
api_v1_router.include_router(planning_router)
api_v1_router.include_router(coordination_router)
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(system_router)
