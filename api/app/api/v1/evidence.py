"""Evidence upload and metadata endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import compute_freshness, utc_now
from app.core.security import (
    client_rate_key,
    get_current_user,
    rate_limiter,
    require_roles,
    validate_upload_bytes,
)
from app.db.models import Event, EvidenceAsset, User
from app.db.session import get_db
from app.services.audit import record_audit
from app.services.geospatial import validate_geojson_geometry

router = APIRouter(tags=["evidence"])


def _serialize_evidence(asset: EvidenceAsset) -> Dict[str, Any]:
    # Never expose raw filesystem paths publicly; return sanitized logical storage identifier
    return {
        "id": asset.id,
        "event_id": asset.event_id,
        "kind": asset.kind,
        "filename": asset.filename,
        "media_type": asset.media_type,
        "size_bytes": asset.size_bytes,
        "sha256": asset.sha256,
        "storage_ref": f"private://{asset.id}/{asset.filename}",
        "footprint": asset.footprint,
        "crs": asset.crs,
        "captured_at": asset.captured_at.isoformat() if asset.captured_at else None,
        "data_mode": asset.data_mode,
        "source_name": asset.source_name,
        "observed_at": asset.observed_at.isoformat() if asset.observed_at else None,
        "received_at": asset.received_at.isoformat(),
        "freshness": asset.freshness,
        "licence": asset.licence,
        "upload_status": asset.upload_status,
        "created_at": asset.created_at.isoformat(),
    }


@router.get("/events/{event_id}/evidence")
def list_event_evidence(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    assets = (
        db.execute(select(EvidenceAsset).where(EvidenceAsset.event_id == event_id).order_by(EvidenceAsset.created_at.desc()))
        .scalars()
        .all()
    )
    return {"items": [_serialize_evidence(a) for a in assets], "next_cursor": None}


@router.post("/events/{event_id}/evidence", status_code=201)
async def upload_evidence(
    event_id: str,
    request: Request,
    file: UploadFile = File(...),
    kind: str = Form(default="imagery_or_geojson"),
    source_name: str = Form(default="analyst_upload"),
    data_mode: str = Form(default="uploaded"),
    captured_at: Optional[str] = Form(default=None),
    licence: Optional[str] = Form(default=None),
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    rate_limiter.check(client_rate_key(request, "upload"), settings.rate_limit_upload_per_min)

    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    if data_mode not in {"demo", "uploaded", "external", "operational"}:
        raise AppError("INVALID_DATA_MODE", f"Unsupported data_mode '{data_mode}'.", status_code=422)

    content = await file.read()
    safe_name, norm_mime, sha256_hex = validate_upload_bytes(
        file.filename or "upload",
        file.content_type,
        content,
        settings.max_upload_bytes,
    )

    existing = db.execute(
        select(EvidenceAsset).where(
            EvidenceAsset.event_id == event_id,
            EvidenceAsset.sha256 == sha256_hex,
        )
    ).scalar_one_or_none()
    if existing:
        record_audit(
            db,
            actor=current_user,
            action="EVIDENCE_UPLOAD_DEDUPLICATED",
            entity_type="evidence_asset",
            entity_id=existing.id,
            after_state={"event_id": event_id, "filename": safe_name, "sha256": sha256_hex},
        )
        db.commit()
        return _serialize_evidence(existing)

    footprint = None
    if norm_mime in {"application/geo+json", "application/json"}:
        parsed = json.loads(content.decode("utf-8"))
        if parsed.get("type") == "FeatureCollection" and parsed.get("features"):
            first_geom = parsed["features"][0].get("geometry")
            if first_geom:
                footprint = validate_geojson_geometry(first_geom)
        elif parsed.get("type") == "Feature" and parsed.get("geometry"):
            footprint = validate_geojson_geometry(parsed["geometry"])
        elif "coordinates" in parsed:
            footprint = validate_geojson_geometry(parsed)

    parsed_captured_at = None
    if captured_at:
        try:
            parsed_captured_at = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AppError("INVALID_TIMESTAMP", "captured_at must be ISO-8601 UTC.", status_code=422) from exc

    upload_root = Path(settings.upload_dir).resolve()
    event_dir = upload_root / event_id
    event_dir.mkdir(parents=True, exist_ok=True)
    asset_id = str(uuid.uuid4())
    dest_path = event_dir / f"{asset_id}_{safe_name}"
    dest_path.write_bytes(content)

    asset = EvidenceAsset(
        id=asset_id,
        event_id=event_id,
        kind=kind,
        filename=safe_name,
        media_type=norm_mime,
        size_bytes=len(content),
        sha256=sha256_hex,
        storage_uri=str(dest_path),
        footprint=footprint,
        crs="EPSG:4326",
        captured_at=parsed_captured_at,
        data_mode=data_mode,
        source_name=source_name,
        observed_at=parsed_captured_at or utc_now(),
        freshness=compute_freshness(parsed_captured_at or utc_now(), settings.stale_threshold_minutes),
        licence=licence,
        upload_status="ready",
        created_by=current_user.id,
    )
    db.add(asset)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="EVIDENCE_UPLOADED",
        entity_type="evidence_asset",
        entity_id=asset.id,
        after_state={"event_id": event_id, "filename": safe_name, "sha256": sha256_hex, "size_bytes": len(content)},
    )
    db.commit()
    db.refresh(asset)
    return _serialize_evidence(asset)


@router.get("/evidence/{evidence_id}")
def get_evidence(
    evidence_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    asset = db.execute(select(EvidenceAsset).where(EvidenceAsset.id == evidence_id)).scalar_one_or_none()
    if not asset:
        raise AppError("EVIDENCE_NOT_FOUND", f"Evidence asset '{evidence_id}' not found.", status_code=404)
    return _serialize_evidence(asset)


@router.get("/evidence/{evidence_id}/content")
def get_evidence_content(
    evidence_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Serve uploaded evidence image/GeoJSON bytes strictly to authenticated users."""
    asset = db.execute(select(EvidenceAsset).where(EvidenceAsset.id == evidence_id)).scalar_one_or_none()
    if not asset:
        raise AppError("EVIDENCE_NOT_FOUND", f"Evidence asset '{evidence_id}' not found.", status_code=404)

    upload_root = Path(settings.upload_dir).resolve()
    file_path = Path(asset.storage_uri).resolve()
    if not str(file_path).startswith(str(upload_root)) or not file_path.is_file():
        raise AppError("EVIDENCE_FILE_UNAVAILABLE", "Stored evidence file is unavailable.", status_code=404)

    return Response(
        content=file_path.read_bytes(),
        media_type=asset.media_type,
        headers={"Content-Disposition": f'inline; filename="{asset.filename}"'},
    )
