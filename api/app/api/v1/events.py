"""Event lifecycle and reference-layer endpoints."""

from __future__ import annotations

from pathlib import Path
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.schemas import (
    EventCreateRequest,
    EventUpdateRequest,
    ReferenceLayerCreateRequest,
    ScenarioAdvanceRequest,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import compute_freshness, utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import (
    AffectedArea,
    DamageObservation,
    DataSource,
    Event,
    ReferenceLayer,
    RiskEstimate,
    User,
)
from app.db.session import get_db
from app.services.audit import record_audit
from app.services.geospatial import validate_geojson_geometry

router = APIRouter(tags=["events"])


def serialize_event(event: Event, stale_minutes: int = 120) -> Dict[str, Any]:
    freshness = compute_freshness(event.observed_at, stale_minutes) if event.observed_at else event.freshness
    return {
        "id": event.id,
        "name": event.name,
        "hazard_type": event.hazard_type,
        "status": event.status,
        "area_of_interest": event.area_of_interest,
        "started_at": event.started_at.isoformat(),
        "observed_at": event.observed_at.isoformat() if event.observed_at else None,
        "received_at": event.received_at.isoformat(),
        "freshness": freshness,
        "source_name": event.source_name,
        "data_mode": event.data_mode,
        "description": event.description,
        "limitations": event.limitations or [],
        "created_by": event.created_by,
        "version": event.version,
        "created_at": event.created_at.isoformat(),
        "updated_at": event.updated_at.isoformat(),
    }


def _get_event_or_404(db: Session, event_id: str) -> Event:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    return event


@router.get("/events")
def list_events(
    status: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    stmt = select(Event).order_by(Event.started_at.desc())
    if status:
        stmt = stmt.where(Event.status == status)
    elif not include_archived:
        stmt = stmt.where(Event.status != "archived")
    events = db.execute(stmt).scalars().all()
    return {
        "items": [serialize_event(ev, settings.stale_threshold_minutes) for ev in events],
        "next_cursor": None,
    }


@router.post("/events", status_code=201)
def create_event(
    payload: EventCreateRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    aoi = validate_geojson_geometry(payload.area_of_interest, allowed_types=["Polygon", "MultiPolygon"])
    freshness = compute_freshness(payload.observed_at, settings.stale_threshold_minutes)
    event = Event(
        name=payload.name.strip(),
        hazard_type=payload.hazard_type,
        status=payload.status,
        area_of_interest=aoi,
        started_at=payload.started_at,
        observed_at=payload.observed_at,
        received_at=utc_now(),
        freshness=freshness,
        source_name=payload.source_name,
        data_mode=payload.data_mode,
        description=payload.description,
        limitations=payload.limitations or (
            ["Synthetic/demo event data — not operational telemetry."] if payload.data_mode == "demo" else []
        ),
        created_by=current_user.id,
        version=1,
    )
    db.add(event)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="EVENT_CREATED",
        entity_type="event",
        entity_id=event.id,
        after_state={"name": event.name, "status": event.status, "data_mode": event.data_mode},
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.get("/events/{event_id}")
def get_event(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    return serialize_event(_get_event_or_404(db, event_id), settings.stale_threshold_minutes)


@router.patch("/events/{event_id}")
def update_event(
    event_id: str,
    payload: EventUpdateRequest,
    if_match: Optional[str] = Header(default=None),
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    event = _get_event_or_404(db, event_id)
    expected_version = payload.version
    if if_match is not None:
        try:
            expected_version = int(if_match.strip().strip('"'))
        except ValueError as exc:
            raise AppError("INVALID_IF_MATCH", "If-Match header must be an integer version.", status_code=400) from exc
    if event.version != expected_version:
        raise AppError(
            "VERSION_CONFLICT",
            f"Event version mismatch: expected {expected_version}, current is {event.version}.",
            status_code=409,
        )

    before = {"name": event.name, "status": event.status, "version": event.version}
    if payload.name is not None:
        event.name = payload.name.strip()
    if payload.status is not None:
        event.status = payload.status
    if payload.area_of_interest is not None:
        event.area_of_interest = validate_geojson_geometry(
            payload.area_of_interest, allowed_types=["Polygon", "MultiPolygon"]
        )
    if payload.observed_at is not None:
        event.observed_at = payload.observed_at
        event.freshness = compute_freshness(payload.observed_at, settings.stale_threshold_minutes)
    if payload.description is not None:
        event.description = payload.description

    event.version += 1
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="EVENT_UPDATED",
        entity_type="event",
        entity_id=event.id,
        before_state=before,
        after_state={"name": event.name, "status": event.status, "version": event.version},
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.post("/events/{event_id}/archive")
def archive_event(
    event_id: str,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    event = _get_event_or_404(db, event_id)
    before = {"status": event.status, "version": event.version}
    event.status = "archived"
    event.version += 1
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="EVENT_ARCHIVED",
        entity_type="event",
        entity_id=event.id,
        before_state=before,
        after_state={"status": event.status, "version": event.version},
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.post("/scenarios", status_code=201)
def create_scenario(
    payload: EventCreateRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Create a simulation/live event through the upgrade-plan scenario alias."""
    if payload.data_mode not in {"demo", "uploaded"}:
        raise AppError(
            "SCENARIO_DATA_MODE_RESTRICTED",
            "Scenarios must use demo or uploaded data; operational data requires the incident workflow.",
            status_code=422,
        )
    aoi = validate_geojson_geometry(payload.area_of_interest, allowed_types=["Polygon", "MultiPolygon"])
    event = Event(
        name=payload.name.strip(),
        hazard_type=payload.hazard_type,
        status=payload.status,
        area_of_interest=aoi,
        started_at=payload.started_at,
        observed_at=payload.observed_at,
        received_at=utc_now(),
        freshness=compute_freshness(payload.observed_at, settings.stale_threshold_minutes),
        source_name=payload.source_name,
        data_mode=payload.data_mode,
        description=payload.description,
        limitations=payload.limitations or ["Synthetic/demo scenario data — not operational telemetry."],
        created_by=current_user.id,
        version=1,
    )
    db.add(event)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="SCENARIO_CREATED",
        entity_type="scenario",
        entity_id=event.id,
        after_state={"name": event.name, "hazard_type": event.hazard_type, "data_mode": event.data_mode},
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.post("/scenarios/{scenario_id}/clone", status_code=201)
def clone_scenario(
    scenario_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    source = _get_event_or_404(db, scenario_id)
    now = utc_now()
    clone = Event(
        name=f"{source.name} (Clone)",
        hazard_type=source.hazard_type,
        status="draft",
        area_of_interest=source.area_of_interest,
        started_at=now,
        observed_at=source.observed_at,
        received_at=now,
        freshness=source.freshness,
        source_name=f"clone:{source.id}",
        data_mode="demo" if source.data_mode == "demo" else "uploaded",
        description=source.description,
        limitations=(source.limitations or []) + ["Cloned scenario; review all findings before use."],
        created_by=current_user.id,
        version=1,
    )
    db.add(clone)
    db.flush()

    source_areas = db.execute(
        select(AffectedArea).where(AffectedArea.event_id == source.id)
    ).scalars().all()
    for area in source_areas:
        db.add(
            AffectedArea(
                event_id=clone.id,
                name=f"{area.name} (Clone)",
                geometry=area.geometry,
                area_class=area.area_class,
                severity_level=area.severity_level,
                access_isolation_score=area.access_isolation_score,
                area_m2=area.area_m2,
                confidence=area.confidence,
                review_status="proposed",
                is_original_model_output=False,
                model_version=area.model_version,
                limitations=area.limitations,
                data_mode="demo",
                source_name=f"clone:{source.id}",
                observed_at=area.observed_at,
                received_at=now,
                freshness=area.freshness,
            )
        )

    record_audit(
        db,
        actor=current_user,
        action="SCENARIO_CLONED",
        entity_type="scenario",
        entity_id=clone.id,
        after_state={"source_scenario_id": source.id, "name": clone.name},
    )
    db.commit()
    db.refresh(clone)
    return serialize_event(clone, settings.stale_threshold_minutes)


@router.post("/scenarios/{scenario_id}/reset")
def reset_scenario(
    scenario_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    event = _get_event_or_404(db, scenario_id)
    before = {"status": event.status, "version": event.version}
    event.status = "active"
    event.observed_at = utc_now()
    event.received_at = utc_now()
    event.freshness = "current"
    event.version += 1
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="SCENARIO_RESET",
        entity_type="scenario",
        entity_id=event.id,
        before_state=before,
        after_state={"status": event.status, "version": event.version},
        reason="Reset simulation clock and state to a known demo baseline.",
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.post("/scenarios/{scenario_id}/advance")
def advance_scenario(
    scenario_id: str,
    payload: ScenarioAdvanceRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    event = _get_event_or_404(db, scenario_id)
    before = {"status": event.status, "version": event.version}
    if payload.status is not None:
        event.status = payload.status
    event.observed_at = utc_now()
    event.received_at = utc_now()
    event.freshness = "current"
    event.version += 1
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="SCENARIO_ADVANCED",
        entity_type="scenario",
        entity_id=event.id,
        before_state=before,
        after_state={
            "status": event.status,
            "version": event.version,
            "clock_minutes": payload.clock_minutes,
        },
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)


@router.get("/events/{event_id}/reference-layers")
def list_reference_layers(
    event_id: str,
    layer_type: Optional[str] = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _get_event_or_404(db, event_id)
    stmt = select(ReferenceLayer).where(ReferenceLayer.event_id == event_id)
    if layer_type:
        stmt = stmt.where(ReferenceLayer.layer_type == layer_type)
    rows = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "event_id": r.event_id,
                "layer_type": r.layer_type,
                "name": r.name,
                "geometry": r.geometry,
                "properties": r.properties,
                "data_mode": r.data_mode,
                "source_name": r.source_name,
                "observed_at": r.observed_at.isoformat() if r.observed_at else None,
                "received_at": r.received_at.isoformat(),
                "freshness": r.freshness,
                "licence": r.licence,
            }
            for r in rows
        ],
        "next_cursor": None,
    }


@router.get("/events/{event_id}/map/layers")
def list_event_map_layers(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Describe map layer groups and event-backed vector sources for the GIS workspace."""
    event = _get_event_or_404(db, event_id)
    rows = db.execute(select(ReferenceLayer).where(ReferenceLayer.event_id == event_id)).scalars().all()
    counts = {
        "population_grid": 0,
        "admin_boundary": 0,
        "critical_facility": 0,
        "road_network": 0,
    }
    for row in rows:
        counts[row.layer_type] = counts.get(row.layer_type, 0) + 1

    affected_count = db.scalar(
        select(func.count()).select_from(AffectedArea).where(AffectedArea.event_id == event_id)
    ) or 0
    risk_count = db.scalar(
        select(func.count()).select_from(RiskEstimate).where(RiskEstimate.event_id == event_id)
    ) or 0
    damage_count = db.scalar(
        select(func.count()).select_from(DamageObservation).where(DamageObservation.event_id == event_id)
    ) or 0
    risk_layer_name = "Flood risk" if "flood" in event.hazard_type.lower() else "Hazard risk"
    catalog = [
        {
            "id": "satellite",
            "name": "Satellite basemap",
            "source": "Esri World Imagery",
            "status": "external_tile",
            "temporal": False,
        },
        {
            "id": "nasa_modis_flood_2day",
            "name": "NASA MODIS flood (2-day)",
            "source": "NASA LANCE / GIBS WMTS",
            "status": "optional_external",
            "temporal": True,
            "resolution": "approximately 250 m",
        },
        {
            "id": "weather",
            "name": "Weather and radar",
            "source": "Open-Meteo / RainViewer",
            "status": "optional_external",
            "temporal": True,
        },
        {
            "id": "affected_areas",
            "name": "Affected areas",
            "source": "Saved affected-area geometries",
            "status": "event_data" if affected_count else "no_data",
            "temporal": True,
            "count": affected_count,
        },
        {
            "id": "hazard",
            "name": risk_layer_name,
            "source": "Saved event risk estimates",
            "status": "event_data" if risk_count else "no_data",
            "temporal": True,
            "count": risk_count,
        },
        {
            "id": "damage_assessment",
            "name": "Damage assessment",
            "source": "Candidate damage observations",
            "status": "event_data" if damage_count else "no_data",
            "temporal": True,
            "count": damage_count,
        },
        {
            "id": "resources",
            "name": "Emergency facilities",
            "source": "Critical-facility reference layers",
            "status": "event_data" if counts["critical_facility"] else "no_data",
            "temporal": True,
            "count": counts["critical_facility"],
        },
        {
            "id": "roads",
            "name": "Road network",
            "source": "Event reference road network and road reports",
            "status": "event_data" if counts["road_network"] else "no_data",
            "temporal": True,
            "count": counts["road_network"],
        },
        {
            "id": "terrain",
            "name": "Terrain / topography",
            "source": "Esri World Topographic tiles",
            "status": "external_tile",
            "temporal": False,
        },
    ]
    return {"items": catalog, "counts": counts, "next_cursor": None}


@router.post("/events/{event_id}/reference-layers", status_code=201)
def create_reference_layer(
    event_id: str,
    payload: ReferenceLayerCreateRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    _get_event_or_404(db, event_id)
    geom = validate_geojson_geometry(payload.geometry)
    layer = ReferenceLayer(
        event_id=event_id,
        layer_type=payload.layer_type,
        name=payload.name,
        geometry=geom,
        properties=payload.properties,
        data_mode=payload.data_mode,
        source_name=payload.source_name,
        observed_at=payload.observed_at,
        freshness=compute_freshness(payload.observed_at, settings.stale_threshold_minutes),
        licence=payload.licence,
    )
    db.add(layer)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="REFERENCE_LAYER_ADDED",
        entity_type="reference_layer",
        entity_id=layer.id,
        after_state={"event_id": event_id, "layer_type": layer.layer_type, "name": layer.name},
    )
    db.commit()
    return {
        "id": layer.id,
        "event_id": layer.event_id,
        "layer_type": layer.layer_type,
        "name": layer.name,
        "geometry": layer.geometry,
        "properties": layer.properties,
        "data_mode": layer.data_mode,
        "source_name": layer.source_name,
        "freshness": layer.freshness,
    }


@router.get("/data-sources")
def list_data_sources(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(DataSource)).scalars().all()
    return {
        "items": [
            {
                "id": d.id,
                "provider": d.provider,
                "dataset_name": d.dataset_name,
                "licence": d.licence,
                "coverage": d.coverage,
                "resolution": d.resolution,
                "update_cadence": d.update_cadence,
                "configured_state": d.configured_state,
            }
            for d in rows
        ],
        "next_cursor": None,
    }


def _load_idmc_processed_events() -> List[Dict[str, Any]]:
    repo_root = Path(__file__).resolve().parents[4]
    processed_path = repo_root / "datasets" / "processed" / "india_flood_events.json"
    if not processed_path.is_file():
        return []
    payload = json.loads(processed_path.read_text(encoding="utf-8"))
    return list(payload.get("events", []))


@router.get("/datasets/idmc-flood-events")
def list_idmc_flood_events(
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=200),
    _: User = Depends(get_current_user),
) -> Dict[str, Any]:
    events = _load_idmc_processed_events()
    if q and q.strip():
        needle = q.strip().lower()
        events = [
            e
            for e in events
            if needle in e.get("name", "").lower() or any(needle in loc.lower() for loc in e.get("locations", []))
        ]
    return {"items": events[:limit], "total": len(events), "next_cursor": None}


@router.post("/datasets/idmc-flood-events/{source_event_id}/import", status_code=201)
def import_idmc_flood_event(
    source_event_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    events = _load_idmc_processed_events()
    match = next((e for e in events if str(e.get("source_event_id")) == source_event_id), None)
    if not match:
        raise AppError("IDMC_EVENT_NOT_FOUND", f"IDMC event '{source_event_id}' not found in processed dataset.", status_code=404)

    from datetime import datetime

    started = datetime.fromisoformat(match["started_at"].replace("Z", "+00:00"))
    observed = datetime.fromisoformat(match["observed_at"].replace("Z", "+00:00"))
    aoi = validate_geojson_geometry(match["area_of_interest"], allowed_types=["Polygon"])

    event = Event(
        name=match["name"][:200],
        hazard_type="flood",
        status="active",
        area_of_interest=aoi,
        started_at=started,
        observed_at=observed,
        received_at=utc_now(),
        freshness=compute_freshness(observed, settings.stale_threshold_minutes),
        source_name=match["source_name"][:120],
        data_mode="external",
        description=(
            f"IDMC Event #{source_event_id} ({', '.join(match.get('locations', []))}). "
            f"Reported displacement figure: {match.get('reported_displacement_figure')} across {match.get('record_count')} records. "
            f"Sources: {', '.join(match.get('sources', []))}."
        ),
        limitations=match.get("limitations", []),
        created_by=current_user.id,
        version=1,
    )
    db.add(event)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="IDMC_EVENT_IMPORTED",
        entity_type="event",
        entity_id=event.id,
        after_state={"source_event_id": source_event_id, "data_mode": "external"},
    )
    db.commit()
    db.refresh(event)
    return serialize_event(event, settings.stale_threshold_minutes)
