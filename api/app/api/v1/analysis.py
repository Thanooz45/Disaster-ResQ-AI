"""Analysis jobs and affected-area human review endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.schemas import (
    AffectedAreaReviewRequest,
    AnalysisJobCreateRequest,
    DamageObservationReviewRequest,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import AffectedArea, AnalysisJob, DamageObservation, Event, EvidenceAsset, User
from app.db.session import SessionLocal, get_db
from app.jobs.runner import execute_analysis_job
from app.ml.damage import check_damage_capability
from app.services.audit import record_audit
from app.services.geospatial import compute_area_m2, validate_geojson_geometry

router = APIRouter(tags=["analysis"])


def _serialize_job(job: AnalysisJob) -> Dict[str, Any]:
    return {
        "id": job.id,
        "event_id": job.event_id,
        "job_type": job.job_type,
        "evidence_asset_ids": job.evidence_asset_ids,
        "status": job.status,
        "progress": job.progress,
        "capability": job.capability,
        "message": job.message,
        "error_code": job.error_code,
        "model_version": job.model_version,
        "options": job.options,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "created_at": job.created_at.isoformat(),
    }


def _serialize_area(area: AffectedArea) -> Dict[str, Any]:
    return {
        "id": area.id,
        "event_id": area.event_id,
        "analysis_job_id": area.analysis_job_id,
        "name": area.name,
        "geometry": area.geometry,
        "area_class": area.area_class,
        "severity_level": area.severity_level,
        "access_isolation_score": area.access_isolation_score,
        "area_m2": area.area_m2,
        "confidence": area.confidence,
        "review_status": area.review_status,
        "is_original_model_output": area.is_original_model_output,
        "parent_area_id": area.parent_area_id,
        "reviewed_by": area.reviewed_by,
        "reviewed_at": area.reviewed_at.isoformat() if area.reviewed_at else None,
        "review_notes": area.review_notes,
        "model_version": area.model_version,
        "limitations": area.limitations or [],
        "data_mode": area.data_mode,
        "source_name": area.source_name,
        "observed_at": area.observed_at.isoformat() if area.observed_at else None,
        "received_at": area.received_at.isoformat(),
        "freshness": area.freshness,
    }


def _run_job_bg(job_id: str, settings: Settings) -> None:
    db = SessionLocal()
    try:
        execute_analysis_job(db, job_id, settings)
    finally:
        db.close()


@router.get("/events/{event_id}/analysis-jobs")
def list_analysis_jobs(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    jobs = (
        db.execute(select(AnalysisJob).where(AnalysisJob.event_id == event_id).order_by(AnalysisJob.created_at.desc()))
        .scalars()
        .all()
    )
    return {"items": [_serialize_job(j) for j in jobs], "next_cursor": None}


@router.post("/events/{event_id}/analysis-jobs", status_code=202)
def start_analysis_job(
    event_id: str,
    payload: AnalysisJobCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    allow_demo = bool(payload.options.get("allow_demo_fallback", False))
    damage_capability = (
        check_damage_capability(settings.damage_model_path) if payload.job_type == "damage_detection" else None
    )
    model_configured = (
        damage_capability["state"] == "available"
        if payload.job_type == "damage_detection"
        else bool(settings.flood_model_path)
    )
    if not model_configured and not allow_demo:
        job = AnalysisJob(
            event_id=event_id,
            job_type=payload.job_type,
            evidence_asset_ids=payload.evidence_asset_ids,
            status="unavailable",
            progress=0,
            capability="not_configured",
            message=(
                f"{damage_capability['note']} A real inference also requires a pre-event and post-event GeoTIFF pair."
                if payload.job_type == "damage_detection"
                else "No compatible trained model is configured."
            ),
            model_version=None,
            options=payload.options,
            created_by=current_user.id,
        )
        db.add(job)
        db.flush()
        record_audit(
            db,
            actor=current_user,
            action="ANALYSIS_JOB_UNAVAILABLE",
            entity_type="analysis_job",
            entity_id=job.id,
            after_state={"status": job.status, "capability": job.capability},
        )
        db.commit()
        db.refresh(job)
        return _serialize_job(job)

    if payload.job_type == "damage_detection" and not allow_demo:
        evidence_ids = payload.evidence_asset_ids
        if len(evidence_ids) != 2 or evidence_ids[0] == evidence_ids[1]:
            raise AppError(
                "DAMAGE_IMAGE_PAIR_REQUIRED",
                "Select exactly two GeoTIFF evidence assets in order: pre-event, then post-event.",
                status_code=422,
            )
        evidence_rows = (
            db.execute(
                select(EvidenceAsset).where(
                    EvidenceAsset.event_id == event_id,
                    EvidenceAsset.id.in_(evidence_ids),
                )
            )
            .scalars()
            .all()
        )
        evidence_by_id = {asset.id: asset for asset in evidence_rows}
        pre_asset = evidence_by_id.get(evidence_ids[0])
        post_asset = evidence_by_id.get(evidence_ids[1])
        if pre_asset is None or post_asset is None:
            raise AppError(
                "DAMAGE_IMAGE_PAIR_INVALID",
                "Both selected images must be uploaded to this event.",
                status_code=422,
            )
        for asset in (pre_asset, post_asset):
            if (
                asset.upload_status != "ready"
                or asset.media_type not in {"image/tiff", "application/octet-stream"}
                or Path(asset.filename).suffix.lower() not in {".tif", ".tiff"}
                or asset.captured_at is None
                or asset.captured_at.utcoffset() is None
            ):
                raise AppError(
                    "DAMAGE_IMAGE_PAIR_INVALID",
                    "Each image must be a ready GeoTIFF with an explicit timezone-aware capture time.",
                    status_code=422,
                )
            upload_root = Path(settings.upload_dir).resolve()
            asset_path = Path(asset.storage_uri).resolve()
            try:
                asset_path.relative_to(upload_root)
            except ValueError as exc:
                raise AppError(
                    "DAMAGE_IMAGE_PAIR_INVALID",
                    "Selected evidence is not stored in the configured evidence directory.",
                    status_code=422,
                ) from exc
            if not asset_path.is_file():
                raise AppError(
                    "DAMAGE_IMAGE_PAIR_INVALID",
                    "A selected GeoTIFF is no longer available in evidence storage.",
                    status_code=422,
                )
        if pre_asset.captured_at >= post_asset.captured_at:
            raise AppError(
                "DAMAGE_IMAGE_PAIR_INVALID",
                "The first image must be captured before the second image.",
                status_code=422,
            )

    job = AnalysisJob(
        event_id=event_id,
        job_type=payload.job_type,
        evidence_asset_ids=payload.evidence_asset_ids,
        status="queued",
        progress=0,
        capability="demo" if allow_demo and not model_configured else "available",
        message="Job queued.",
        options=payload.options,
        created_by=current_user.id,
    )
    db.add(job)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="ANALYSIS_JOB_STARTED",
        entity_type="analysis_job",
        entity_id=job.id,
        after_state={"job_type": job.job_type, "capability": job.capability},
    )
    db.commit()
    db.refresh(job)

    # Execute synchronously if requested or via background task
    if payload.options.get("sync", False):
        execute_analysis_job(db, job.id, settings)
        db.refresh(job)
    else:
        background_tasks.add_task(_run_job_bg, job.id, settings)
    return _serialize_job(job)


@router.get("/analysis-jobs/{job_id}")
def get_analysis_job(
    job_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id)).scalar_one_or_none()
    if not job:
        raise AppError("JOB_NOT_FOUND", f"Analysis job '{job_id}' not found.", status_code=404)
    return _serialize_job(job)


@router.post("/analysis-jobs/{job_id}/cancel")
def cancel_analysis_job(
    job_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    job = db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id)).scalar_one_or_none()
    if not job:
        raise AppError("JOB_NOT_FOUND", f"Analysis job '{job_id}' not found.", status_code=404)
    if job.status in {"succeeded", "failed", "unavailable"}:
        return _serialize_job(job)
    job.status = "cancelled"
    job.completed_at = utc_now()
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="ANALYSIS_JOB_CANCELLED",
        entity_type="analysis_job",
        entity_id=job.id,
    )
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


@router.get("/events/{event_id}/affected-areas")
def list_affected_areas(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    areas = (
        db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id).order_by(AffectedArea.created_at.asc()))
        .scalars()
        .all()
    )
    return {"items": [_serialize_area(a) for a in areas], "next_cursor": None}


@router.post("/affected-areas/{area_id}/review")
def review_affected_area(
    area_id: str,
    payload: AffectedAreaReviewRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    area = db.execute(select(AffectedArea).where(AffectedArea.id == area_id)).scalar_one_or_none()
    if not area:
        raise AppError("AREA_NOT_FOUND", f"Affected area '{area_id}' not found.", status_code=404)

    before = {"review_status": area.review_status, "area_m2": area.area_m2}

    if payload.action == "accept":
        area.review_status = "accepted"
        area.reviewed_by = current_user.id
        area.reviewed_at = utc_now()
        area.review_notes = payload.notes
        if payload.severity_level is not None:
            area.severity_level = payload.severity_level
        if payload.access_isolation_score is not None:
            area.access_isolation_score = payload.access_isolation_score
        db.flush()
        record_audit(
            db,
            actor=current_user,
            action="AFFECTED_AREA_ACCEPTED",
            entity_type="affected_area",
            entity_id=area.id,
            before_state=before,
            after_state={"review_status": "accepted"},
            reason=payload.notes,
        )
        db.commit()
        db.refresh(area)
        return _serialize_area(area)

    if payload.action == "reject":
        if not payload.notes or len(payload.notes.strip()) < 3:
            raise AppError("REVIEW_REASON_REQUIRED", "A rejection reason is required.", status_code=422)
        area.review_status = "rejected"
        area.reviewed_by = current_user.id
        area.reviewed_at = utc_now()
        area.review_notes = payload.notes
        db.flush()
        record_audit(
            db,
            actor=current_user,
            action="AFFECTED_AREA_REJECTED",
            entity_type="affected_area",
            entity_id=area.id,
            before_state=before,
            after_state={"review_status": "rejected"},
            reason=payload.notes,
        )
        db.commit()
        db.refresh(area)
        return _serialize_area(area)

    # Edit action: preserve original model output and save edited boundary as a separate version!
    if payload.edited_geometry is None:
        raise AppError("EDITED_GEOMETRY_REQUIRED", "edited_geometry is required for action='edit'.", status_code=422)
    valid_geom = validate_geojson_geometry(payload.edited_geometry, allowed_types=["Polygon", "MultiPolygon"])
    new_area_m2 = compute_area_m2(valid_geom, db=db)

    edited = AffectedArea(
        event_id=area.event_id,
        analysis_job_id=area.analysis_job_id,
        name=payload.edited_name or f"{area.name} (Edited)",
        geometry=valid_geom,
        area_class=area.area_class,
        severity_level=payload.severity_level if payload.severity_level is not None else area.severity_level,
        access_isolation_score=(
            payload.access_isolation_score
            if payload.access_isolation_score is not None
            else area.access_isolation_score
        ),
        area_m2=new_area_m2,
        confidence=None,
        review_status="edited",
        is_original_model_output=False,
        parent_area_id=area.id,
        reviewed_by=current_user.id,
        reviewed_at=utc_now(),
        review_notes=payload.notes or "Analyst boundary edit",
        model_version=area.model_version,
        limitations=area.limitations,
        data_mode=area.data_mode,
        source_name="analyst_boundary_edit",
        observed_at=area.observed_at,
        freshness=area.freshness,
    )
    db.add(edited)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="AFFECTED_AREA_EDITED",
        entity_type="affected_area",
        entity_id=edited.id,
        before_state={"parent_area_id": area.id, "area_m2": area.area_m2},
        after_state={"review_status": "edited", "area_m2": new_area_m2},
        reason=payload.notes,
    )
    db.commit()
    db.refresh(edited)
    return _serialize_area(edited)


def _serialize_damage(obs: DamageObservation) -> Dict[str, Any]:
    return {
        "id": obs.id,
        "event_id": obs.event_id,
        "geometry": obs.geometry,
        "category": obs.category,
        "severity": obs.severity,
        "confidence": obs.confidence,
        "evidence_ids": obs.evidence_ids,
        "model_version": obs.model_version,
        "review_state": obs.review_state,
        "data_mode": obs.data_mode,
        "source_name": obs.source_name,
        "freshness": obs.freshness,
        "created_at": obs.created_at.isoformat(),
    }


@router.get("/events/{event_id}/damage-observations")
def list_damage_observations(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = (
        db.execute(
            select(DamageObservation)
            .where(DamageObservation.event_id == event_id)
            .order_by(DamageObservation.created_at.desc())
        )
        .scalars()
        .all()
    )
    return {"items": [_serialize_damage(r) for r in rows], "next_cursor": None}


@router.post("/damage-observations/{obs_id}/review")
def review_damage_observation(
    obs_id: str,
    payload: DamageObservationReviewRequest,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    obs = db.execute(select(DamageObservation).where(DamageObservation.id == obs_id)).scalar_one_or_none()
    if not obs:
        raise AppError("DAMAGE_OBSERVATION_NOT_FOUND", f"Damage observation '{obs_id}' not found.", status_code=404)
    before = {"review_state": obs.review_state}
    obs.review_state = "accepted" if payload.action == "accept" else "rejected"
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action=f"DAMAGE_OBSERVATION_{obs.review_state.upper()}",
        entity_type="damage_observation",
        entity_id=obs.id,
        before_state=before,
        after_state={"review_state": obs.review_state},
        reason=payload.notes,
    )
    db.commit()
    db.refresh(obs)
    return _serialize_damage(obs)
