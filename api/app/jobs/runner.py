"""Database-backed analysis job runner for flood segmentation and optional damage detection."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.provenance import compute_freshness, utc_now
from app.db.models import AffectedArea, AnalysisJob, DamageObservation, Event, EvidenceAsset
from app.ml.damage import run_damage_detection
from app.ml.segmentation import run_flood_segmentation
from app.services.geospatial import compute_area_m2


def execute_analysis_job(db: Session, job_id: str, settings: Settings) -> None:
    """Execute a queued analysis job and persist honest results or unavailable state."""
    job = db.execute(select(AnalysisJob).where(AnalysisJob.id == job_id)).scalar_one_or_none()
    if not job or job.status == "cancelled":
        return

    event = db.execute(select(Event).where(Event.id == job.event_id)).scalar_one_or_none()
    if not event:
        job.status = "failed"
        job.error_code = "EVENT_NOT_FOUND"
        job.message = "Parent event no longer exists."
        job.completed_at = utc_now()
        db.commit()
        return

    job.status = "running"
    job.started_at = utc_now()
    job.progress = 20
    db.commit()

    allow_demo = bool((job.options or {}).get("allow_demo_fallback", False))

    if job.job_type == "damage_detection":
        paired_image_paths = None
        image_observed_at = None
        image_data_mode = None
        image_source_name = None
        evidence_ids = list(job.evidence_asset_ids or [])
        if len(evidence_ids) == 2 and evidence_ids[0] != evidence_ids[1]:
            evidence_rows = (
                db.execute(
                    select(EvidenceAsset).where(
                        EvidenceAsset.event_id == event.id,
                        EvidenceAsset.id.in_(evidence_ids),
                    )
                )
                .scalars()
                .all()
            )
            evidence_by_id = {asset.id: asset for asset in evidence_rows}
            pair = [evidence_by_id.get(asset_id) for asset_id in evidence_ids]
            if pair[0] is not None and pair[1] is not None:
                post_asset = pair[1]
                upload_root = Path(settings.upload_dir).resolve()
                paths = [Path(asset.storage_uri).resolve() for asset in pair if asset is not None]
                try:
                    for path in paths:
                        path.relative_to(upload_root)
                except ValueError:
                    paths = []
                if len(paths) == 2 and all(path.is_file() for path in paths):
                    paired_image_paths = (str(paths[0]), str(paths[1]))
                    image_observed_at = post_asset.captured_at
                    image_data_mode = post_asset.data_mode
                    image_source_name = post_asset.source_name

        dmg = run_damage_detection(
            event_aoi=event.area_of_interest,
            evidence_ids=evidence_ids,
            model_path=settings.damage_model_path,
            allow_demo_fallback=allow_demo,
            paired_image_paths=paired_image_paths,
            force_demo=bool((job.options or {}).get("force_demo_fallback", False)),
        )
        if dmg.status == "unavailable":
            job.status = "unavailable"
            job.progress = 0
            job.capability = dmg.capability
            job.message = dmg.message
            job.model_version = dmg.model_version
            job.completed_at = utc_now()
            db.commit()
            return

        for item in dmg.observations:
            observed_at = image_observed_at or utc_now()
            db.add(
                DamageObservation(
                    event_id=event.id,
                    geometry=item["geometry"],
                    category=item["category"],
                    severity=item["severity"],
                    confidence=item.get("confidence"),
                    evidence_ids=list(job.evidence_asset_ids or []),
                    model_version=dmg.model_version or "xview2-demo-fixture-v1",
                    review_state="proposed",
                    data_mode="demo" if dmg.capability == "demo" else (image_data_mode or "uploaded"),
                    source_name=image_source_name or dmg.model_version or "damage_adapter",
                    observed_at=observed_at,
                    freshness=compute_freshness(observed_at, settings.stale_threshold_minutes),
                )
            )
        job.status = "succeeded"
        job.progress = 100
        job.capability = dmg.capability
        job.message = dmg.message
        job.model_version = dmg.model_version
        job.completed_at = utc_now()
        db.commit()
        return

    seg = run_flood_segmentation(
        event_aoi=event.area_of_interest,
        evidence_ids=list(job.evidence_asset_ids or []),
        model_path=settings.flood_model_path,
        allow_demo_fallback=allow_demo,
    )

    if seg.status == "unavailable":
        job.status = "unavailable"
        job.progress = 0
        job.capability = seg.capability
        job.message = seg.message
        job.model_version = seg.model_version
        job.completed_at = utc_now()
        db.commit()
        return

    for item in seg.areas:
        area_m2 = compute_area_m2(item["geometry"], db=db)
        db.add(
            AffectedArea(
                event_id=event.id,
                analysis_job_id=job.id,
                name=item["name"],
                geometry=item["geometry"],
                area_class=item["area_class"],
                severity_level=item.get("severity_level"),
                access_isolation_score=item.get("access_isolation_score"),
                area_m2=area_m2,
                confidence=item.get("confidence"),
                review_status="proposed",
                is_original_model_output=True,
                model_version=seg.model_version,
                limitations=item.get("limitations", seg.limitations),
                data_mode="demo" if seg.capability == "demo" else "uploaded",
                source_name=seg.model_version or "segmentation_adapter",
                observed_at=utc_now(),
                freshness="current",
            )
        )

    job.status = "succeeded"
    job.progress = 100
    job.capability = seg.capability
    job.message = seg.message
    job.model_version = seg.model_version
    job.completed_at = utc_now()
    db.commit()
