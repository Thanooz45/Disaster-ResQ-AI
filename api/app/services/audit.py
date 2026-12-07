"""Immutable audit logging service with automatic credential/PII redaction."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.core.security import redact_sensitive_dict
from app.db.models import AuditLog, User


def record_audit(
    db: Session,
    *,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: str,
    before_state: Optional[Dict[str, Any]] = None,
    after_state: Optional[Dict[str, Any]] = None,
    reason: Optional[str] = None,
) -> AuditLog:
    """Append an immutable audit log entry."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        request_id=request_id_ctx.get("-"),
        before_state=redact_sensitive_dict(before_state),
        after_state=redact_sensitive_dict(after_state),
        reason=reason,
    )
    db.add(entry)
    db.flush()
    return entry
