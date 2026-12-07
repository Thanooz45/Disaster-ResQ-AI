"""Role-gated audit log and model registry endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import get_current_user, require_roles
from app.db.models import AuditLog, Event, ModelRegistry, User
from app.db.session import get_db
from app.services.assistant import run_grounded_assistant
from app.services.audit import record_audit

router = APIRouter(tags=["system"])


@router.get("/audit-log")
def list_audit_log(
    entity_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_roles("coordinator", "approver", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    rows = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": row.id,
                "actor_id": row.actor_id,
                "actor_email": row.actor_email,
                "action": row.action,
                "entity_type": row.entity_type,
                "entity_id": row.entity_id,
                "timestamp": row.timestamp.isoformat(),
                "request_id": row.request_id,
                "before_state": row.before_state,
                "after_state": row.after_state,
                "reason": row.reason,
            }
            for row in rows
        ],
        "next_cursor": None,
    }


class AssistantQueryRequest(BaseModel):
    question: str = Field(default="What should we do next?", min_length=2, max_length=1000)


@router.post("/events/{event_id}/assistant")
def query_grounded_assistant(
    event_id: str,
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Run grounded multi-step decision assistant over saved event facts."""
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    result = run_grounded_assistant(db, event=event, question=payload.question, settings=settings)
    record_audit(
        db,
        actor=current_user,
        action="ASSISTANT_QUERY_EXECUTED",
        entity_type="event",
        entity_id=event_id,
        after_state={"mode": result["mode"], "prompt_version": result["prompt_version"]},
    )
    db.commit()
    return result


@router.get("/models")
def list_models(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(ModelRegistry).order_by(ModelRegistry.name.asc())).scalars().all()
    return {
        "items": [
            {
                "id": m.id,
                "name": m.name,
                "version": m.version,
                "task": m.task,
                "training_data_ref": m.training_data_ref,
                "preprocessing": m.preprocessing,
                "labels": m.labels,
                "status": m.status,
                "limitations": m.limitations,
            }
            for m in rows
        ],
        "next_cursor": None,
    }


class AssistantQueryRequest(BaseModel):
    question: str = Field(default="What should we do next?", min_length=2, max_length=1000)


@router.post("/events/{event_id}/assistant")
def query_grounded_assistant(
    event_id: str,
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Run grounded multi-step decision assistant over saved event facts."""
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    result = run_grounded_assistant(db, event=event, question=payload.question, settings=settings)
    record_audit(
        db,
        actor=current_user,
        action="ASSISTANT_QUERY_EXECUTED",
        entity_type="event",
        entity_id=event_id,
        after_state={"mode": result["mode"], "prompt_version": result["prompt_version"]},
    )
    db.commit()
    return result
