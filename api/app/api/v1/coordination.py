"""Phase 2 team registry, tasks, assignment proposals/approvals, and route suggestion endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.routing import recommend_route
from app.api.v1.schemas import (
    AssignmentDecisionRequest,
    AssignmentProposalRequest,
    RouteVerifyRequest,
    TaskCreateRequest,
    TeamCreateRequest,
    TeamLocationUpdateRequest,
    TeamPatchRequest,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.provenance import compute_freshness, utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import (
    AffectedArea,
    Event,
    Observation,
    ReferenceLayer,
    ResponseTeam,
    RouteRecommendation,
    Task,
    TeamAssignment,
    TeamLocation,
    User,
)
from app.db.session import get_db
from app.services.audit import record_audit
from app.services.coordination import propose_team_assignments
from app.services.geospatial import geometry_centroid_lonlat, validate_geojson_geometry

router = APIRouter(tags=["coordination"])


def _can_see_contact(user: User) -> bool:
    roles = {r.name for r in user.roles}
    return bool(roles.intersection({"coordinator", "approver", "admin"}))


def _serialize_team(team: ResponseTeam, latest_loc: Optional[TeamLocation], show_contact: bool, stale_min: int) -> Dict[str, Any]:
    loc_freshness = compute_freshness(latest_loc.observed_at, stale_min) if latest_loc else "unknown"
    return {
        "id": team.id,
        "name": team.name,
        "callsign": team.callsign,
        "capabilities": team.capabilities,
        "capacity": team.capacity,
        "status": team.status,
        "base_geometry": team.base_geometry,
        "last_location": latest_loc.geometry if latest_loc else team.base_geometry,
        "last_location_at": latest_loc.observed_at.isoformat() if latest_loc else None,
        "location_freshness": loc_freshness,
        "contact_ref": team.contact_ref if show_contact else "[RESTRICTED]",
        "data_mode": team.data_mode,
        "source_name": team.source_name,
    }


def _latest_locations(db: Session) -> Dict[str, TeamLocation]:
    locs = db.execute(select(TeamLocation).order_by(TeamLocation.observed_at.desc())).scalars().all()
    out: Dict[str, TeamLocation] = {}
    for loc in locs:
        if loc.team_id not in out:
            out[loc.team_id] = loc
    return out


@router.get("/teams")
def list_teams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    teams = db.execute(select(ResponseTeam).order_by(ResponseTeam.callsign.asc())).scalars().all()
    latest = _latest_locations(db)
    show_contact = _can_see_contact(current_user)
    return {
        "items": [_serialize_team(t, latest.get(t.id), show_contact, settings.stale_threshold_minutes) for t in teams],
        "next_cursor": None,
    }


@router.post("/teams", status_code=201)
def create_team(
    payload: TeamCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    existing = db.execute(select(ResponseTeam).where(ResponseTeam.callsign == payload.callsign.strip())).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_CALLSIGN", f"Team callsign '{payload.callsign}' already exists.", status_code=409)
    geom = validate_geojson_geometry(payload.base_geometry, allowed_types=["Point"])
    team = ResponseTeam(
        name=payload.name.strip(),
        callsign=payload.callsign.strip(),
        capabilities=payload.capabilities,
        capacity=payload.capacity,
        status=payload.status,
        base_geometry=geom,
        contact_ref=payload.contact_ref,
        data_mode=payload.data_mode,
        source_name=payload.source_name,
    )
    db.add(team)
    db.flush()
    loc = TeamLocation(
        team_id=team.id,
        geometry=geom,
        observed_at=utc_now(),
        source_name=payload.source_name,
        freshness="current",
    )
    db.add(loc)
    db.flush()
    record_audit(db, actor=current_user, action="TEAM_CREATED", entity_type="response_team", entity_id=team.id, after_state={"callsign": team.callsign})
    db.commit()
    return _serialize_team(team, loc, True, settings.stale_threshold_minutes)


@router.patch("/teams/{team_id}")
def patch_team(
    team_id: str,
    payload: TeamPatchRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    team = db.execute(select(ResponseTeam).where(ResponseTeam.id == team_id)).scalar_one_or_none()
    if not team:
        raise AppError("TEAM_NOT_FOUND", f"Team '{team_id}' not found.", status_code=404)
    before = {"status": team.status, "capacity": team.capacity}
    if payload.status is not None:
        team.status = payload.status
    if payload.capabilities is not None:
        team.capabilities = payload.capabilities
    if payload.capacity is not None:
        team.capacity = payload.capacity
    if payload.contact_ref is not None:
        team.contact_ref = payload.contact_ref
    db.flush()
    record_audit(db, actor=current_user, action="TEAM_UPDATED", entity_type="response_team", entity_id=team.id, before_state=before, after_state={"status": team.status, "capacity": team.capacity})
    db.commit()
    latest = _latest_locations(db)
    return _serialize_team(team, latest.get(team.id), True, settings.stale_threshold_minutes)


@router.post("/teams/{team_id}/location", status_code=201)
def update_team_location(
    team_id: str,
    payload: TeamLocationUpdateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    team = db.execute(select(ResponseTeam).where(ResponseTeam.id == team_id)).scalar_one_or_none()
    if not team:
        raise AppError("TEAM_NOT_FOUND", f"Team '{team_id}' not found.", status_code=404)
    geom = validate_geojson_geometry(payload.geometry, allowed_types=["Point"])
    obs_at = payload.observed_at or utc_now()
    freshness = compute_freshness(obs_at, settings.stale_threshold_minutes)
    loc = TeamLocation(
        team_id=team.id,
        geometry=geom,
        observed_at=obs_at,
        source_name=payload.source_name,
        freshness=freshness,
    )
    db.add(loc)
    db.flush()
    record_audit(db, actor=current_user, action="TEAM_LOCATION_UPDATED", entity_type="response_team", entity_id=team.id, after_state={"freshness": freshness})
    db.commit()
    return _serialize_team(team, loc, True, settings.stale_threshold_minutes)


@router.get("/events/{event_id}/tasks")
def list_tasks(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    tasks = db.execute(select(Task).where(Task.event_id == event_id).order_by(Task.priority.asc())).scalars().all()
    areas = {a.id: a.name for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()}
    return {
        "items": [
            {
                "id": t.id,
                "event_id": t.event_id,
                "area_id": t.area_id,
                "area_name": areas.get(t.area_id, ""),
                "task_type": t.task_type,
                "title": t.title,
                "priority": t.priority,
                "required_capability": t.required_capability,
                "required_people": t.required_people,
                "status": t.status,
                "requested_at": t.requested_at.isoformat(),
            }
            for t in tasks
        ],
        "next_cursor": None,
    }


@router.post("/events/{event_id}/tasks", status_code=201)
def create_task(
    event_id: str,
    payload: TaskCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    area = db.execute(select(AffectedArea).where(AffectedArea.id == payload.area_id, AffectedArea.event_id == event_id)).scalar_one_or_none()
    if not area:
        raise AppError("AREA_NOT_FOUND", "Area not found for event.", status_code=404)

    task = Task(
        event_id=event_id,
        area_id=payload.area_id,
        task_type=payload.task_type,
        title=payload.title.strip(),
        priority=payload.priority,
        required_capability=payload.required_capability,
        required_people=payload.required_people,
        status="open",
        created_by=current_user.id,
    )
    db.add(task)
    db.flush()
    record_audit(db, actor=current_user, action="TASK_CREATED", entity_type="task", entity_id=task.id, after_state={"title": task.title})
    db.commit()
    return {
        "id": task.id,
        "event_id": task.event_id,
        "area_id": task.area_id,
        "task_type": task.task_type,
        "title": task.title,
        "priority": task.priority,
        "required_capability": task.required_capability,
        "required_people": task.required_people,
        "status": task.status,
    }


def _serialize_assignment(a: TeamAssignment, teams: Dict[str, ResponseTeam], tasks: Dict[str, Task]) -> Dict[str, Any]:
    team = teams.get(a.team_id)
    task = tasks.get(a.task_id)
    return {
        "id": a.id,
        "event_id": a.event_id,
        "team_id": a.team_id,
        "team_callsign": team.callsign if team else "",
        "team_name": team.name if team else "",
        "task_id": a.task_id,
        "task_title": task.title if task else "",
        "status": a.status,
        "approver_id": a.approver_id,
        "approved_at": a.approved_at.isoformat() if a.approved_at else None,
        "decision_reason": a.decision_reason,
        "rationale": a.rationale,
        "exclusions_summary": a.exclusions_summary,
        "version": a.version,
        "created_at": a.created_at.isoformat(),
    }


@router.post("/events/{event_id}/assignment-proposals", status_code=201)
def generate_assignment_proposals(
    event_id: str,
    payload: AssignmentProposalRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    task_stmt = select(Task).where(Task.event_id == event_id, Task.status.in_(["open", "proposed"]))
    if payload.task_ids:
        task_stmt = task_stmt.where(Task.id.in_(payload.task_ids))
    tasks = db.execute(task_stmt).scalars().all()
    teams = db.execute(select(ResponseTeam)).scalars().all()
    areas = {a.id: a for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()}
    latest_locs = _latest_locations(db)

    plan = propose_team_assignments(
        tasks=tasks,
        teams=teams,
        latest_location_by_team=latest_locs,
        area_by_id=areas,
        stale_threshold_minutes=settings.stale_threshold_minutes,
        allowed_team_ids=None if payload.auto_select else payload.team_ids,
    )

    # Clear prior unapproved 'proposed' assignments for targeted tasks
    task_id_set = {t.id for t in tasks}
    old_proposed = (
        db.execute(
            select(TeamAssignment).where(
                TeamAssignment.event_id == event_id,
                TeamAssignment.status == "proposed",
                TeamAssignment.task_id.in_(task_id_set) if task_id_set else True,
            )
        )
        .scalars()
        .all()
    )
    for old in old_proposed:
        db.delete(old)
    db.flush()

    created: List[TeamAssignment] = []
    task_map = {t.id: t for t in tasks}
    team_map = {t.id: t for t in teams}
    for prop in plan["proposals"]:
        assign = TeamAssignment(
            event_id=event_id,
            team_id=prop["team_id"],
            task_id=prop["task_id"],
            status="proposed",
            rationale=prop["rationale"],
            exclusions_summary=prop["exclusions_summary"],
            version=1,
        )
        db.add(assign)
        task_map[prop["task_id"]].status = "proposed"
        created.append(assign)

    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="ASSIGNMENT_PROPOSALS_GENERATED",
        entity_type="event",
        entity_id=event_id,
        after_state={"proposals_count": len(created), "uncovered_count": len(plan["uncovered_tasks"])},
    )
    db.commit()
    return {
        "items": [_serialize_assignment(a, team_map, task_map) for a in created],
        "uncovered_tasks": plan["uncovered_tasks"],
        "coordination_notice": "Proposals require human approver confirmation; no dispatch has occurred.",
    }


@router.get("/events/{event_id}/team-assignments")
def list_team_assignments(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(TeamAssignment).where(TeamAssignment.event_id == event_id).order_by(TeamAssignment.created_at.desc())).scalars().all()
    teams = {t.id: t for t in db.execute(select(ResponseTeam)).scalars().all()}
    tasks = {t.id: t for t in db.execute(select(Task).where(Task.event_id == event_id)).scalars().all()}
    return {"items": [_serialize_assignment(a, teams, tasks) for a in rows], "next_cursor": None}


def _transition_assignment(
    db: Session,
    assignment_id: str,
    new_status: str,
    reason: str,
    if_match: Optional[str],
    approver: User,
) -> Dict[str, Any]:
    assign = db.execute(select(TeamAssignment).where(TeamAssignment.id == assignment_id)).scalar_one_or_none()
    if not assign:
        raise AppError("ASSIGNMENT_NOT_FOUND", f"Assignment '{assignment_id}' not found.", status_code=404)
    if if_match is not None:
        try:
            expected_v = int(if_match.strip().strip('"'))
        except ValueError as exc:
            raise AppError("INVALID_IF_MATCH", "If-Match header must be an integer version.", status_code=400) from exc
        if assign.version != expected_v:
            raise AppError("VERSION_CONFLICT", f"Assignment version mismatch: expected {expected_v}, current {assign.version}.", status_code=409)
    if assign.status != "proposed":
        raise AppError("INVALID_ASSIGNMENT_STATE", f"Only proposed assignments can be transitioned (current: '{assign.status}').", status_code=409)

    before = {"status": assign.status, "version": assign.version}
    assign.status = new_status
    assign.approver_id = approver.id
    assign.approved_at = utc_now()
    assign.decision_reason = reason.strip()
    assign.version += 1

    task = db.execute(select(Task).where(Task.id == assign.task_id)).scalar_one_or_none()
    if task:
        task.status = "approved" if new_status == "approved" else "open"

    db.flush()
    record_audit(
        db,
        actor=approver,
        action=f"ASSIGNMENT_{new_status.upper()}",
        entity_type="team_assignment",
        entity_id=assign.id,
        before_state=before,
        after_state={"status": assign.status, "version": assign.version},
        reason=reason.strip(),
    )
    db.commit()
    db.refresh(assign)
    teams = {t.id: t for t in db.execute(select(ResponseTeam)).scalars().all()}
    tasks = {t.id: t for t in db.execute(select(Task).where(Task.event_id == assign.event_id)).scalars().all()}
    return _serialize_assignment(assign, teams, tasks)


@router.post("/team-assignments/{assignment_id}/approve")
def approve_assignment(
    assignment_id: str,
    payload: AssignmentDecisionRequest,
    if_match: Optional[str] = Header(default=None),
    approver: User = Depends(require_roles("approver")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return _transition_assignment(db, assignment_id, "approved", payload.reason, if_match, approver)


@router.post("/team-assignments/{assignment_id}/decline")
def decline_assignment(
    assignment_id: str,
    payload: AssignmentDecisionRequest,
    if_match: Optional[str] = Header(default=None),
    approver: User = Depends(require_roles("approver")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return _transition_assignment(db, assignment_id, "declined", payload.reason, if_match, approver)


def _serialize_route(r: RouteRecommendation) -> Dict[str, Any]:
    return {
        "id": r.id,
        "assignment_id": r.assignment_id,
        "event_id": r.event_id,
        "geometry": r.geometry,
        "provider": r.provider,
        "graph_version": r.graph_version,
        "distance_m": r.distance_m,
        "eta_minutes": r.eta_minutes,
        "closures_used": r.closures_used,
        "generated_at": r.generated_at.isoformat(),
        "source_name": r.source_name,
        "freshness": r.freshness,
        "caveats": r.caveats,
        "review_status": r.review_status,
        "verified_by": r.verified_by,
        "verified_at": r.verified_at.isoformat() if r.verified_at else None,
    }


@router.post("/team-assignments/{assignment_id}/route", status_code=201)
def suggest_route_for_assignment(
    assignment_id: str,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    assign = db.execute(select(TeamAssignment).where(TeamAssignment.id == assignment_id)).scalar_one_or_none()
    if not assign:
        raise AppError("ASSIGNMENT_NOT_FOUND", f"Assignment '{assignment_id}' not found.", status_code=404)

    team = db.execute(select(ResponseTeam).where(ResponseTeam.id == assign.team_id)).scalar_one()
    task = db.execute(select(Task).where(Task.id == assign.task_id)).scalar_one()
    area = db.execute(select(AffectedArea).where(AffectedArea.id == task.area_id)).scalar_one()

    latest_locs = _latest_locations(db)
    loc = latest_locs.get(team.id)
    origin_lonlat = geometry_centroid_lonlat(loc.geometry if loc else team.base_geometry)
    dest_lonlat = geometry_centroid_lonlat(area.geometry)

    roads = (
        db.execute(
            select(ReferenceLayer).where(
                ReferenceLayer.event_id == assign.event_id,
                ReferenceLayer.layer_type == "road_network",
            )
        )
        .scalars()
        .all()
    )
    closures = (
        db.execute(
            select(Observation).where(
                Observation.event_id == assign.event_id,
                Observation.observation_type == "road_closure",
            )
        )
        .scalars()
        .all()
    )

    out = recommend_route(
        routing_provider=settings.routing_provider,
        origin_lonlat=origin_lonlat,
        dest_lonlat=dest_lonlat,
        road_layers=roads,
        closure_observations=closures,
    )

    rec = RouteRecommendation(
        assignment_id=assign.id,
        event_id=assign.event_id,
        geometry=out.geometry,
        provider=out.provider,
        graph_version=out.graph_version,
        distance_m=out.distance_m,
        eta_minutes=out.eta_minutes,
        closures_used=out.closures_used,
        source_name=out.source_name,
        freshness=out.freshness,
        caveats=out.caveats,
        review_status=out.status,
    )
    db.add(rec)
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="ROUTE_SUGGESTED",
        entity_type="route_recommendation",
        entity_id=rec.id,
        after_state={"review_status": rec.review_status, "provider": rec.provider, "distance_m": rec.distance_m},
    )
    db.commit()
    db.refresh(rec)
    return _serialize_route(rec)


class CustomRouteRequest(BaseModel):
    origin_lon: float = Field(ge=-180.0, le=180.0)
    origin_lat: float = Field(ge=-90.0, le=90.0)
    dest_lon: float = Field(ge=-180.0, le=180.0)
    dest_lat: float = Field(ge=-90.0, le=90.0)
    avoid_closures: bool = True


@router.post("/events/{event_id}/routes/custom")
def compute_custom_route(
    event_id: str,
    payload: CustomRouteRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Compute custom Start -> Destination road directions with roadblock detection and rerouting."""
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    roads = (
        db.execute(
            select(ReferenceLayer).where(
                ReferenceLayer.event_id == event_id,
                ReferenceLayer.layer_type == "road_network",
            )
        )
        .scalars()
        .all()
    )
    closures = (
        db.execute(
            select(Observation).where(
                Observation.event_id == event_id,
                Observation.observation_type == "road_closure",
            )
        )
        .scalars()
        .all()
    )
    out = recommend_route(
        routing_provider=settings.routing_provider,
        origin_lonlat=(payload.origin_lon, payload.origin_lat),
        dest_lonlat=(payload.dest_lon, payload.dest_lat),
        road_layers=roads,
        closure_observations=closures,
        avoid_closures=payload.avoid_closures,
    )
    return {
        "status": out.status,
        "provider": out.provider,
        "rerouted": out.rerouted,
        "geometry": out.geometry,
        "blocked_geometry": out.blocked_geometry,
        "distance_m": out.distance_m,
        "eta_minutes": out.eta_minutes,
        "closures_used": out.closures_used,
        "steps": out.steps,
        "source_name": out.source_name,
        "freshness": out.freshness,
        "caveats": out.caveats,
    }


@router.get("/events/{event_id}/routes")
def list_event_routes(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(RouteRecommendation).where(RouteRecommendation.event_id == event_id).order_by(RouteRecommendation.generated_at.desc())).scalars().all()
    return {"items": [_serialize_route(r) for r in rows], "next_cursor": None}


@router.post("/routes/{route_id}/verify")
def verify_route(
    route_id: str,
    payload: RouteVerifyRequest,
    current_user: User = Depends(require_roles("coordinator", "approver")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rec = db.execute(select(RouteRecommendation).where(RouteRecommendation.id == route_id)).scalar_one_or_none()
    if not rec:
        raise AppError("ROUTE_NOT_FOUND", f"Route '{route_id}' not found.", status_code=404)
    if rec.review_status == "unavailable":
        raise AppError("ROUTE_UNAVAILABLE", "Unavailable routes cannot be marked verified.", status_code=409)
    before = {"review_status": rec.review_status}
    rec.review_status = payload.review_status
    rec.verified_by = current_user.id
    rec.verified_at = utc_now()
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action=f"ROUTE_{payload.review_status.upper()}",
        entity_type="route_recommendation",
        entity_id=rec.id,
        before_state=before,
        after_state={"review_status": rec.review_status},
        reason=payload.notes,
    )
    db.commit()
    db.refresh(rec)
    return _serialize_route(rec)
