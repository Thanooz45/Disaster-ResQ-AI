"""Phase 2 human-approved alert lifecycle and idempotent mock/provider outbox."""

from __future__ import annotations

import hashlib
import json
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.notifications import get_notification_adapter
from app.core.errors import AppError
from app.core.provenance import utc_now
from app.db.models import Alert, AlertDelivery, User
from app.services.audit import record_audit

REQUIRED_SEND_CONFIRMATION_PHRASE = "CONFIRM SEND"


def compute_alert_hash(alert: Alert) -> str:
    payload = {
        "event_id": alert.event_id,
        "audience": alert.audience,
        "channel": alert.channel,
        "language": alert.language,
        "title": alert.title,
        "body": alert.body,
        "source_facts": alert.source_facts,
        "expires_at": alert.expires_at.isoformat(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def approve_alert(db: Session, *, alert: Alert, approver: User, reason: Optional[str]) -> Alert:
    if alert.status != "draft":
        raise AppError(
            "INVALID_ALERT_STATE",
            f"Only draft alerts can be approved (current status: '{alert.status}').",
            status_code=409,
        )
    before = {"status": alert.status}
    alert.status = "approved"
    alert.approver_id = approver.id
    alert.approved_at = utc_now()
    alert.message_hash = compute_alert_hash(alert)
    db.flush()
    record_audit(
        db,
        actor=approver,
        action="ALERT_APPROVED",
        entity_type="alert",
        entity_id=alert.id,
        before_state=before,
        after_state={"status": alert.status, "message_hash": alert.message_hash},
        reason=reason,
    )
    return alert


def send_alert(
    db: Session,
    *,
    alert: Alert,
    approver: User,
    provider_name: str,
    idempotency_key: str,
    confirm_send: bool,
    confirmation_phrase: str,
) -> AlertDelivery:
    if not confirm_send or confirmation_phrase.strip().upper() != REQUIRED_SEND_CONFIRMATION_PHRASE:
        raise AppError(
            "CONFIRMATION_REQUIRED",
            f"Explicit confirmation required: confirm_send=true and confirmation_phrase='{REQUIRED_SEND_CONFIRMATION_PHRASE}'.",
            status_code=422,
        )
    if alert.status not in {"approved", "sent"}:
        raise AppError(
            "ALERT_NOT_APPROVED",
            "Alert must be explicitly approved before sending.",
            status_code=409,
        )

    # Idempotency check: return existing delivery without double-sending
    existing = db.execute(
        select(AlertDelivery).where(AlertDelivery.idempotency_key == idempotency_key)
    ).scalar_one_or_none()
    if existing:
        if existing.alert_id != alert.id:
            raise AppError(
                "IDEMPOTENCY_CONFLICT",
                "Idempotency key already used for a different alert.",
                status_code=409,
            )
        return existing

    # Verify immutable message hash matches approved content
    current_hash = compute_alert_hash(alert)
    if alert.message_hash and alert.message_hash != current_hash:
        raise AppError(
            "MESSAGE_TAMPERED",
            "Alert content changed after approval; re-approval required.",
            status_code=409,
        )

    adapter = get_notification_adapter(provider_name)
    result = adapter.send(
        audience=alert.audience,
        channel=alert.channel,
        title=alert.title,
        body=alert.body,
        idempotency_key=idempotency_key,
    )

    delivery = AlertDelivery(
        alert_id=alert.id,
        provider=result.provider,
        idempotency_key=idempotency_key,
        result=result.result,
        external_id=result.external_id,
    )
    db.add(delivery)
    before = {"status": alert.status}
    alert.status = "sent"
    db.flush()

    record_audit(
        db,
        actor=approver,
        action="ALERT_SENT",
        entity_type="alert",
        entity_id=alert.id,
        before_state=before,
        after_state={"status": alert.status, "provider": result.provider, "idempotency_key": idempotency_key},
        reason=f"Explicitly confirmed send via {result.provider}",
    )
    return delivery


def cancel_alert(db: Session, *, alert: Alert, actor: User, reason: Optional[str]) -> Alert:
    if alert.status == "cancelled":
        return alert
    before = {"status": alert.status}
    alert.status = "cancelled"
    db.flush()
    record_audit(
        db,
        actor=actor,
        action="ALERT_CANCELLED",
        entity_type="alert",
        entity_id=alert.id,
        before_state=before,
        after_state={"status": alert.status},
        reason=reason,
    )
    return alert
