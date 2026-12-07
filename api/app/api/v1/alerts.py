"""Phase 2 human-approved alerts, mock outbox deliveries, and live observations."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.weather import fetch_weather_summary
from app.api.v1.schemas import (
    AlertApproveRequest,
    AlertCancelRequest,
    AlertCreateRequest,
    AlertSendRequest,
    ObservationCreateRequest,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import compute_freshness, utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import Alert, AlertDelivery, Event, Observation, User
from app.db.session import get_db
from app.services.alerts import approve_alert, cancel_alert, send_alert
from app.services.audit import record_audit
from app.services.geospatial import geometry_centroid_lonlat, validate_geojson_geometry

router = APIRouter(tags=["alerts_and_monitoring"])


def _serialize_alert(alert: Alert, deliveries: List[AlertDelivery], settings: Settings) -> Dict[str, Any]:
    return {
        "id": alert.id,
        "event_id": alert.event_id,
        "audience": alert.audience,
        "channel": alert.channel,
        "language": alert.language,
        "title": alert.title,
        "body": alert.body,
        "source_facts": alert.source_facts,
        "data_mode": alert.data_mode,
        "expires_at": alert.expires_at.isoformat(),
        "status": alert.status,
        "message_hash": alert.message_hash,
        "approver_id": alert.approver_id,
        "approved_at": alert.approved_at.isoformat() if alert.approved_at else None,
        "provider_mode": "mock_only" if settings.alert_provider == "mock" else settings.alert_provider,
        "deliveries": [
            {
                "id": d.id,
                "provider": d.provider,
                "idempotency_key": d.idempotency_key,
                "result": d.result,
                "sent_at": d.sent_at.isoformat(),
                "external_id": d.external_id,
            }
            for d in deliveries
        ],
        "created_at": alert.created_at.isoformat(),
    }


@router.get("/events/{event_id}/alerts")
def list_alerts(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    alerts = db.execute(select(Alert).where(Alert.event_id == event_id).order_by(Alert.created_at.desc())).scalars().all()
    items = []
    for a in alerts:
        deliveries = db.execute(select(AlertDelivery).where(AlertDelivery.alert_id == a.id)).scalars().all()
        items.append(_serialize_alert(a, deliveries, settings))
    return {"items": items, "next_cursor": None}


@router.post("/events/{event_id}/alerts", status_code=201)
def create_alert_draft(
    event_id: str,
    payload: AlertCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    alert = Alert(
        event_id=event_id,
        audience=payload.audience.strip(),
        channel=payload.channel.strip(),
        language=payload.language.strip(),
        title=payload.title.strip(),
        body=payload.body.strip(),
        source_facts=payload.source_facts,
        data_mode=payload.data_mode,
        expires_at=payload.expires_at,
        status="draft",
        created_by=current_user.id,
    )
    db.add(alert)
    db.flush()
    record_audit(db, actor=current_user, action="ALERT_DRAFT_CREATED", entity_type="alert", entity_id=alert.id, after_state={"title": alert.title, "status": "draft"})
    db.commit()
    db.refresh(alert)
    return _serialize_alert(alert, [], settings)


@router.get("/alerts/{alert_id}")
def get_alert(
    alert_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    alert = db.execute(select(Alert).where(Alert.id == alert_id)).scalar_one_or_none()
    if not alert:
        raise AppError("ALERT_NOT_FOUND", f"Alert '{alert_id}' not found.", status_code=404)
    deliveries = db.execute(select(AlertDelivery).where(AlertDelivery.alert_id == alert.id)).scalars().all()
    return _serialize_alert(alert, deliveries, settings)


@router.post("/alerts/{alert_id}/approve")
def approve_alert_endpoint(
    alert_id: str,
    payload: AlertApproveRequest,
    approver: User = Depends(require_roles("approver")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    alert = db.execute(select(Alert).where(Alert.id == alert_id)).scalar_one_or_none()
    if not alert:
        raise AppError("ALERT_NOT_FOUND", f"Alert '{alert_id}' not found.", status_code=404)
    approve_alert(db, alert=alert, approver=approver, reason=payload.reason)
    db.commit()
    db.refresh(alert)
    deliveries = db.execute(select(AlertDelivery).where(AlertDelivery.alert_id == alert.id)).scalars().all()
    return _serialize_alert(alert, deliveries, settings)


@router.post("/alerts/{alert_id}/send")
def send_alert_endpoint(
    alert_id: str,
    payload: AlertSendRequest,
    approver: User = Depends(require_roles("approver")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    alert = db.execute(select(Alert).where(Alert.id == alert_id)).scalar_one_or_none()
    if not alert:
        raise AppError("ALERT_NOT_FOUND", f"Alert '{alert_id}' not found.", status_code=404)
    send_alert(
        db,
        alert=alert,
        approver=approver,
        provider_name=settings.alert_provider,
        idempotency_key=payload.idempotency_key,
        confirm_send=payload.confirm_send,
        confirmation_phrase=payload.confirmation_phrase,
    )
    db.commit()
    db.refresh(alert)
    deliveries = db.execute(select(AlertDelivery).where(AlertDelivery.alert_id == alert.id)).scalars().all()
    return _serialize_alert(alert, deliveries, settings)


@router.post("/alerts/{alert_id}/cancel")
def cancel_alert_endpoint(
    alert_id: str,
    payload: AlertCancelRequest,
    actor: User = Depends(require_roles("coordinator", "approver")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    alert = db.execute(select(Alert).where(Alert.id == alert_id)).scalar_one_or_none()
    if not alert:
        raise AppError("ALERT_NOT_FOUND", f"Alert '{alert_id}' not found.", status_code=404)
    cancel_alert(db, alert=alert, actor=actor, reason=payload.reason)
    db.commit()
    db.refresh(alert)
    deliveries = db.execute(select(AlertDelivery).where(AlertDelivery.alert_id == alert.id)).scalars().all()
    return _serialize_alert(alert, deliveries, settings)


@router.get("/events/{event_id}/observations")
def list_observations(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    rows = db.execute(select(Observation).where(Observation.event_id == event_id).order_by(Observation.observed_at.desc())).scalars().all()
    return {
        "items": [
            {
                "id": o.id,
                "event_id": o.event_id,
                "observation_type": o.observation_type,
                "geometry": o.geometry,
                "value": o.value,
                "unit": o.unit,
                "notes": o.notes,
                "observed_at": o.observed_at.isoformat(),
                "received_at": o.received_at.isoformat(),
                "source_name": o.source_name,
                "data_mode": o.data_mode,
                "freshness": compute_freshness(o.observed_at, settings.stale_threshold_minutes),
                "review_status": o.review_status,
            }
            for o in rows
        ],
        "last_updated_at": utc_now().isoformat(),
        "next_cursor": None,
    }


@router.post("/events/{event_id}/observations", status_code=201)
def create_observation(
    event_id: str,
    payload: ObservationCreateRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    geom = validate_geojson_geometry(payload.geometry)
    obs_at = payload.observed_at or utc_now()
    freshness = compute_freshness(obs_at, settings.stale_threshold_minutes)
    obs = Observation(
        event_id=event_id,
        observation_type=payload.observation_type.strip(),
        geometry=geom,
        value=payload.value,
        unit=payload.unit,
        notes=payload.notes,
        observed_at=obs_at,
        source_name=payload.source_name,
        data_mode=payload.data_mode,
        freshness=freshness,
        entered_by=current_user.id,
        review_status="reviewed",
    )
    db.add(obs)
    db.flush()
    record_audit(db, actor=current_user, action="OBSERVATION_RECORDED", entity_type="observation", entity_id=obs.id, after_state={"type": obs.observation_type})
    db.commit()
    return {
        "id": obs.id,
        "event_id": obs.event_id,
        "observation_type": obs.observation_type,
        "geometry": obs.geometry,
        "value": obs.value,
        "unit": obs.unit,
        "notes": obs.notes,
        "observed_at": obs.observed_at.isoformat(),
        "freshness": obs.freshness,
        "data_mode": obs.data_mode,
        "source_name": obs.source_name,
    }


@router.get("/events/{event_id}/weather")
def get_event_weather(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    lon, lat = geometry_centroid_lonlat(ev.area_of_interest)
    result = fetch_weather_summary(settings.weather_provider, latitude=lat, longitude=lon)
    return {
        "status": result.status,
        "provider": result.provider,
        "weather": result.payload,
        "error": result.error,
    }
