"""Impact assessment, risk estimate, and explainable priority endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.schemas import PriorityOverrideRequest
from app.core.errors import AppError
from app.core.provenance import utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import (
    AffectedArea,
    Event,
    ImpactAssessment,
    Observation,
    PriorityAssessment,
    PriorityOverride,
    ReferenceLayer,
    RiskEstimate,
    User,
)
from app.db.session import get_db
from app.ml.risk import compute_baseline_risk
from app.services.audit import record_audit
from app.services.damage_cost import estimate_land_damage_costs
from app.services.geospatial import compute_exposure_intersection
from app.services.scoring import (
    compute_priority_score,
    normalize_facility_score,
    normalize_population_score,
    rank_priority_items,
)

router = APIRouter(tags=["impact_and_priority"])


def _serialize_impact(row: ImpactAssessment) -> Dict[str, Any]:
    return {
        "id": row.id,
        "event_id": row.event_id,
        "area_id": row.area_id,
        "population_estimate": row.population_estimate,
        "facility_counts": row.facility_counts,
        "calculation_method": row.calculation_method,
        "reference_date": row.reference_date,
        "spatial_resolution": row.spatial_resolution,
        "coverage": row.coverage,
        "limitations": row.limitations,
        "data_mode": row.data_mode,
        "source_name": row.source_name,
        "observed_at": row.observed_at.isoformat() if row.observed_at else None,
        "freshness": row.freshness,
        "created_at": row.created_at.isoformat(),
    }


def _serialize_risk(row: RiskEstimate) -> Dict[str, Any]:
    return {
        "id": row.id,
        "event_id": row.event_id,
        "area_id": row.area_id,
        "geometry": row.geometry,
        "score": row.score,
        "category": row.category,
        "horizon_start": row.horizon_start.isoformat(),
        "horizon_end": row.horizon_end.isoformat(),
        "factors": row.factors,
        "model_version": row.model_version,
        "input_freshness_summary": row.input_freshness_summary,
        "limitations": row.limitations,
        "data_mode": row.data_mode,
        "source_name": row.source_name,
        "freshness": row.freshness,
    }


def _serialize_priority(row: PriorityAssessment, area_name: str = "") -> Dict[str, Any]:
    return {
        "id": row.id,
        "event_id": row.event_id,
        "area_id": row.area_id,
        "area_name": area_name,
        "score": row.score,
        "rank": row.rank,
        "status": row.status,
        "components": row.components,
        "coverage": row.coverage,
        "method_version": row.method_version,
        "data_mode": row.data_mode,
        "source_name": row.source_name,
        "computed_at": row.computed_at.isoformat(),
        "limitations": row.limitations,
        "is_overridden": row.is_overridden,
        "overridden_score": row.overridden_score,
        "overridden_rank": row.overridden_rank,
        "override_reason": row.override_reason,
    }


@router.post("/events/{event_id}/impact-assessments")
def run_impact_assessments(
    event_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    areas = (
        db.execute(
            select(AffectedArea)
            .where(AffectedArea.event_id == event_id, AffectedArea.review_status != "rejected")
        )
        .scalars()
        .all()
    )
    pop_layers = (
        db.execute(
            select(ReferenceLayer).where(
                ReferenceLayer.event_id == event_id, ReferenceLayer.layer_type == "population_grid"
            )
        )
        .scalars()
        .all()
    )
    fac_layers = (
        db.execute(
            select(ReferenceLayer).where(
                ReferenceLayer.event_id == event_id, ReferenceLayer.layer_type == "critical_facility"
            )
        )
        .scalars()
        .all()
    )

    # Replace previous assessments for a fresh recalculation
    old_rows = db.execute(select(ImpactAssessment).where(ImpactAssessment.event_id == event_id)).scalars().all()
    for row in old_rows:
        db.delete(row)
    db.flush()

    created: List[ImpactAssessment] = []
    for area in areas:
        res = compute_exposure_intersection(db, area.geometry, pop_layers, fac_layers)
        assessment = ImpactAssessment(
            event_id=event_id,
            area_id=area.id,
            population_estimate=res["population_estimate"],
            facility_counts=res["facility_counts"],
            calculation_method=res["calculation_method"],
            reference_date=pop_layers[0].observed_at.date().isoformat() if pop_layers and pop_layers[0].observed_at else None,
            spatial_resolution="250m grid" if pop_layers else None,
            coverage=res["coverage"],
            limitations=res["limitations"],
            data_mode=event.data_mode,
            source_name="geospatial_exposure_service",
            observed_at=area.observed_at,
            freshness=area.freshness,
        )
        db.add(assessment)
        created.append(assessment)

    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="IMPACT_ASSESSMENTS_COMPUTED",
        entity_type="event",
        entity_id=event_id,
        after_state={"areas_assessed": len(created)},
    )
    db.commit()
    return {"items": [_serialize_impact(r) for r in created], "next_cursor": None}


@router.get("/events/{event_id}/impact-assessments")
def list_impact_assessments(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(ImpactAssessment).where(ImpactAssessment.event_id == event_id)).scalars().all()
    return {"items": [_serialize_impact(r) for r in rows], "next_cursor": None}


@router.post("/events/{event_id}/risk-estimates")
def run_risk_estimates(
    event_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    areas = (
        db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id, AffectedArea.review_status != "rejected"))
        .scalars()
        .all()
    )
    water_obs = (
        db.execute(
            select(Observation)
            .where(Observation.event_id == event_id, Observation.observation_type == "water_level")
            .order_by(Observation.observed_at.desc())
        )
        .scalars()
        .first()
    )

    old_rows = db.execute(select(RiskEstimate).where(RiskEstimate.event_id == event_id)).scalars().all()
    for row in old_rows:
        db.delete(row)
    db.flush()

    created: List[RiskEstimate] = []
    for area in areas:
        r = compute_baseline_risk(
            area_name=area.name,
            area_geometry=area.geometry,
            severity_level=area.severity_level,
            access_isolation_score=area.access_isolation_score,
            latest_water_level_m=water_obs.value if water_obs else None,
            observed_at=water_obs.observed_at if water_obs else area.observed_at,
            data_mode=event.data_mode,
        )
        est = RiskEstimate(
            event_id=event_id,
            area_id=area.id,
            geometry=r["geometry"],
            score=r["score"],
            category=r["category"],
            horizon_start=r["horizon_start"],
            horizon_end=r["horizon_end"],
            factors=r["factors"],
            model_version=r["model_version"],
            input_freshness_summary=r["input_freshness_summary"],
            limitations=r["limitations"],
            data_mode=r["data_mode"],
            source_name=r["source_name"],
            observed_at=r["observed_at"],
            freshness=r["freshness"],
        )
        db.add(est)
        created.append(est)

    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="RISK_ESTIMATES_COMPUTED",
        entity_type="event",
        entity_id=event_id,
        after_state={"estimates_count": len(created), "model_version": "risk-baseline-v1"},
    )
    db.commit()
    return {"items": [_serialize_risk(r) for r in created], "next_cursor": None}


@router.get("/events/{event_id}/risk-estimates")
def list_risk_estimates(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(RiskEstimate).where(RiskEstimate.event_id == event_id)).scalars().all()
    return {"items": [_serialize_risk(r) for r in rows], "next_cursor": None}


@router.post("/events/{event_id}/priorities")
def compute_priorities(
    event_id: str,
    current_user: User = Depends(require_roles("analyst", "coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    areas = (
        db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id, AffectedArea.review_status != "rejected"))
        .scalars()
        .all()
    )
    impacts = db.execute(select(ImpactAssessment).where(ImpactAssessment.event_id == event_id)).scalars().all()
    impact_by_area = {imp.area_id: imp for imp in impacts}

    # Remove prior non-overridden priorities and recompute cleanly
    old_priorities = db.execute(select(PriorityAssessment).where(PriorityAssessment.event_id == event_id)).scalars().all()
    for p in old_priorities:
        db.delete(p)
    db.flush()

    computed_dicts: List[Dict[str, Any]] = []
    area_name_by_id = {a.id: a.name for a in areas}

    for area in areas:
        imp = impact_by_area.get(area.id)
        pop_score = normalize_population_score(imp.population_estimate) if imp else None
        fac_score = normalize_facility_score(imp.facility_counts) if imp else None
        res = compute_priority_score(
            population_score=pop_score,
            severity_score=area.severity_level,
            facility_score=fac_score,
            access_isolation_score=area.access_isolation_score,
        )
        computed_dicts.append(
            {
                "area_id": area.id,
                "score": res["score"],
                "status": res["status"],
                "components": res["components"],
                "coverage": res["coverage"],
                "method_version": res["method_version"],
                "limitations": res["limitations"],
                "data_mode": area.data_mode,
            }
        )

    ranked = rank_priority_items(computed_dicts)
    rows: List[PriorityAssessment] = []
    for item in ranked:
        row = PriorityAssessment(
            event_id=event_id,
            area_id=item["area_id"],
            score=item["score"],
            rank=item["rank"],
            status=item["status"],
            method_version=item["method_version"],
            components=item["components"],
            coverage=item["coverage"],
            limitations=item["limitations"],
            data_mode=item["data_mode"],
            source_name="priority_engine",
        )
        db.add(row)
        rows.append(row)

    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="PRIORITIES_COMPUTED",
        entity_type="event",
        entity_id=event_id,
        after_state={"areas_scored": len(rows)},
    )
    db.commit()
    return {
        "items": [_serialize_priority(r, area_name_by_id.get(r.area_id, "")) for r in rows],
        "next_cursor": None,
    }


@router.get("/events/{event_id}/priorities")
def get_priorities(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    areas = db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()
    area_name_by_id = {a.id: a.name for a in areas}
    rows = (
        db.execute(
            select(PriorityAssessment)
            .where(PriorityAssessment.event_id == event_id)
            .order_by(PriorityAssessment.rank.asc().nullslast())
        )
        .scalars()
        .all()
    )
    return {
        "items": [_serialize_priority(r, area_name_by_id.get(r.area_id, "")) for r in rows],
        "next_cursor": None,
    }


@router.post("/priority-assessments/{assessment_id}/override")
def override_priority(
    assessment_id: str,
    payload: PriorityOverrideRequest,
    current_user: User = Depends(require_roles("coordinator", "approver")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    row = db.execute(select(PriorityAssessment).where(PriorityAssessment.id == assessment_id)).scalar_one_or_none()
    if not row:
        raise AppError("PRIORITY_NOT_FOUND", f"Priority assessment '{assessment_id}' not found.", status_code=404)
    if payload.new_score is None and payload.new_rank is None:
        raise AppError("OVERRIDE_VALUE_REQUIRED", "Provide new_score or new_rank to override.", status_code=422)

    prev_score = row.overridden_score if row.is_overridden else row.score
    prev_rank = row.overridden_rank if row.is_overridden else row.rank

    override_entry = PriorityOverride(
        assessment_id=row.id,
        previous_score=prev_score,
        new_score=payload.new_score,
        previous_rank=prev_rank,
        new_rank=payload.new_rank,
        reason=payload.reason.strip(),
        actor_id=current_user.id,
    )
    db.add(override_entry)

    row.is_overridden = True
    if payload.new_score is not None:
        row.overridden_score = payload.new_score
    if payload.new_rank is not None:
        row.overridden_rank = payload.new_rank
    row.override_reason = payload.reason.strip()
    db.flush()

    record_audit(
        db,
        actor=current_user,
        action="PRIORITY_OVERRIDDEN",
        entity_type="priority_assessment",
        entity_id=row.id,
        before_state={"score": prev_score, "rank": prev_rank},
        after_state={"overridden_score": row.overridden_score, "overridden_rank": row.overridden_rank},
        reason=payload.reason.strip(),
    )
    db.commit()
    db.refresh(row)

    area = db.execute(select(AffectedArea).where(AffectedArea.id == row.area_id)).scalar_one_or_none()
    return _serialize_priority(row, area.name if area else "")


class DamageCostRequest(BaseModel):
    buildings: List[Dict[str, Any]] = Field(default_factory=list)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    regional_cost_index: float = Field(default=1.0, ge=0.2, le=5.0)
    override_damage_tier: Optional[str] = Field(
        default=None, pattern="^(no-damage|minor-damage|major-damage|destroyed)$"
    )


@router.post("/events/{event_id}/damage-cost-estimate")
def estimate_event_damage_cost(
    event_id: str,
    payload: DamageCostRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Estimate parametric public & private building + road damage costs for the event area."""
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    areas = db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()
    ref_layers = db.execute(select(ReferenceLayer).where(ReferenceLayer.event_id == event_id)).scalars().all()

    return estimate_land_damage_costs(
        buildings=payload.buildings,
        reference_layers=ref_layers,
        affected_areas=areas,
        currency=payload.currency.upper(),
        regional_cost_index=payload.regional_cost_index,
        override_damage_tier=payload.override_damage_tier,
    )
