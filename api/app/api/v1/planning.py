"""Resource types, depots, inventory, demands, and cost optimisation endpoints."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.schemas import (
    DemandCreateRequest,
    DepotCreateRequest,
    InventoryPatchRequest,
    OptimisationRunCreateRequest,
    ResourceTypeCreateRequest,
    SavePlanRequest,
)
from app.core.errors import AppError
from app.core.provenance import utc_now
from app.core.security import get_current_user, require_roles
from app.db.models import (
    AffectedArea,
    Allocation,
    Demand,
    Depot,
    Event,
    Inventory,
    OptimisationRun,
    ResourceType,
    User,
)
from app.db.session import get_db
from app.services.audit import record_audit
from app.services.geospatial import validate_geojson_geometry
from app.services.optimisation import DemandInput, DepotStockInput, solve_resource_allocation

router = APIRouter(tags=["planning"])


@router.get("/resource-types")
def list_resource_types(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(ResourceType).order_by(ResourceType.name.asc())).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "unit": r.unit,
                "category": r.category,
                "currency": r.currency,
                "default_unit_cost": r.default_unit_cost,
                "is_integer_unit": r.is_integer_unit,
            }
            for r in rows
        ],
        "next_cursor": None,
    }


@router.post("/resource-types", status_code=201)
def create_resource_type(
    payload: ResourceTypeCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    existing = db.execute(select(ResourceType).where(ResourceType.name == payload.name.strip())).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_RESOURCE_TYPE", f"Resource type '{payload.name}' already exists.", status_code=409)
    rt = ResourceType(
        name=payload.name.strip(),
        unit=payload.unit.strip(),
        category=payload.category.strip(),
        currency=payload.currency.upper(),
        default_unit_cost=payload.default_unit_cost,
        is_integer_unit=payload.is_integer_unit,
    )
    db.add(rt)
    db.flush()
    record_audit(db, actor=current_user, action="RESOURCE_TYPE_CREATED", entity_type="resource_type", entity_id=rt.id, after_state={"name": rt.name})
    db.commit()
    return {
        "id": rt.id,
        "name": rt.name,
        "unit": rt.unit,
        "category": rt.category,
        "currency": rt.currency,
        "default_unit_cost": rt.default_unit_cost,
        "is_integer_unit": rt.is_integer_unit,
    }


@router.get("/depots")
def list_depots(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(Depot).order_by(Depot.name.asc())).scalars().all()
    return {
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "geometry": d.geometry,
                "status": d.status,
                "capacity_metadata": d.capacity_metadata,
                "data_mode": d.data_mode,
                "source_name": d.source_name,
                "freshness": d.freshness,
            }
            for d in rows
        ],
        "next_cursor": None,
    }


@router.post("/depots", status_code=201)
def create_depot(
    payload: DepotCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    geom = validate_geojson_geometry(payload.geometry, allowed_types=["Point"])
    depot = Depot(
        name=payload.name.strip(),
        geometry=geom,
        status=payload.status,
        capacity_metadata=payload.capacity_metadata,
        data_mode=payload.data_mode,
        source_name=payload.source_name,
        observed_at=utc_now(),
        freshness="current",
    )
    db.add(depot)
    db.flush()
    record_audit(db, actor=current_user, action="DEPOT_CREATED", entity_type="depot", entity_id=depot.id, after_state={"name": depot.name})
    db.commit()
    return {
        "id": depot.id,
        "name": depot.name,
        "geometry": depot.geometry,
        "status": depot.status,
        "data_mode": depot.data_mode,
    }


@router.get("/inventory")
def list_inventory(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(Inventory)).scalars().all()
    depots = {d.id: d.name for d in db.execute(select(Depot)).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    return {
        "items": [
            {
                "id": inv.id,
                "depot_id": inv.depot_id,
                "depot_name": depots.get(inv.depot_id, ""),
                "resource_type_id": inv.resource_type_id,
                "resource_name": resources[inv.resource_type_id].name if inv.resource_type_id in resources else "",
                "unit": resources[inv.resource_type_id].unit if inv.resource_type_id in resources else "",
                "quantity": inv.quantity,
                "reserved_quantity": inv.reserved_quantity,
                "available_quantity": max(0.0, inv.quantity - inv.reserved_quantity),
                "unit_cost": inv.unit_cost,
                "currency": inv.currency,
                "version": inv.version,
                "updated_at": inv.updated_at.isoformat(),
            }
            for inv in rows
        ],
        "next_cursor": None,
    }


@router.patch("/inventory/{inventory_id}")
def patch_inventory(
    inventory_id: str,
    payload: InventoryPatchRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    inv = db.execute(select(Inventory).where(Inventory.id == inventory_id)).scalar_one_or_none()
    if not inv:
        raise AppError("INVENTORY_NOT_FOUND", f"Inventory '{inventory_id}' not found.", status_code=404)
    if inv.version != payload.version:
        raise AppError(
            "VERSION_CONFLICT",
            f"Inventory version mismatch: expected {payload.version}, current is {inv.version}.",
            status_code=409,
        )

    new_qty = payload.quantity if payload.quantity is not None else inv.quantity
    new_res = payload.reserved_quantity if payload.reserved_quantity is not None else inv.reserved_quantity
    if new_res > new_qty:
        raise AppError("INVALID_INVENTORY_BOUNDS", "Reserved quantity cannot exceed total quantity.", status_code=422)

    before = {"quantity": inv.quantity, "reserved_quantity": inv.reserved_quantity, "unit_cost": inv.unit_cost, "version": inv.version}
    inv.quantity = new_qty
    inv.reserved_quantity = new_res
    if payload.unit_cost is not None:
        inv.unit_cost = payload.unit_cost
    inv.version += 1
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="INVENTORY_UPDATED",
        entity_type="inventory",
        entity_id=inv.id,
        before_state=before,
        after_state={"quantity": inv.quantity, "reserved_quantity": inv.reserved_quantity, "unit_cost": inv.unit_cost, "version": inv.version},
    )
    db.commit()
    db.refresh(inv)
    return {
        "id": inv.id,
        "depot_id": inv.depot_id,
        "resource_type_id": inv.resource_type_id,
        "quantity": inv.quantity,
        "reserved_quantity": inv.reserved_quantity,
        "available_quantity": max(0.0, inv.quantity - inv.reserved_quantity),
        "unit_cost": inv.unit_cost,
        "currency": inv.currency,
        "version": inv.version,
    }


@router.get("/events/{event_id}/demands")
def list_event_demands(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rows = db.execute(select(Demand).where(Demand.event_id == event_id)).scalars().all()
    areas = {a.id: a.name for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    return {
        "items": [
            {
                "id": d.id,
                "event_id": d.event_id,
                "area_id": d.area_id,
                "area_name": areas.get(d.area_id, ""),
                "resource_type_id": d.resource_type_id,
                "resource_name": resources[d.resource_type_id].name if d.resource_type_id in resources else "",
                "requested_quantity": d.requested_quantity,
                "priority_weight": d.priority_weight,
                "assumptions": d.assumptions,
            }
            for d in rows
        ],
        "next_cursor": None,
    }


@router.post("/events/{event_id}/demands", status_code=201)
def create_event_demand(
    event_id: str,
    payload: DemandCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ev = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not ev:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)
    area = db.execute(select(AffectedArea).where(AffectedArea.id == payload.area_id, AffectedArea.event_id == event_id)).scalar_one_or_none()
    if not area:
        raise AppError("AREA_NOT_FOUND", "Affected area not found for this event.", status_code=404)
    rt = db.execute(select(ResourceType).where(ResourceType.id == payload.resource_type_id)).scalar_one_or_none()
    if not rt:
        raise AppError("RESOURCE_NOT_FOUND", "Resource type not found.", status_code=404)

    demand = Demand(
        event_id=event_id,
        area_id=payload.area_id,
        resource_type_id=payload.resource_type_id,
        requested_quantity=payload.requested_quantity,
        priority_weight=payload.priority_weight,
        assumptions=payload.assumptions,
        entered_by=current_user.id,
    )
    db.add(demand)
    db.flush()
    record_audit(db, actor=current_user, action="DEMAND_CREATED", entity_type="demand", entity_id=demand.id, after_state={"quantity": demand.requested_quantity})
    db.commit()
    return {
        "id": demand.id,
        "event_id": demand.event_id,
        "area_id": demand.area_id,
        "resource_type_id": demand.resource_type_id,
        "requested_quantity": demand.requested_quantity,
        "priority_weight": demand.priority_weight,
        "assumptions": demand.assumptions,
    }


def _serialize_opt_run(run: OptimisationRun, allocs: List[Allocation], depots: Dict[str, str], areas: Dict[str, str], resources: Dict[str, ResourceType]) -> Dict[str, Any]:
    return {
        "id": run.id,
        "event_id": run.event_id,
        "scenario_name": run.scenario_name,
        "algorithm": run.algorithm,
        "solver_version": run.solver_version,
        "objective": run.objective,
        "constraints": run.constraints,
        "status": run.status,
        "solver_status": run.solver_status,
        "cost_total": run.cost_total,
        "supply_cost_total": run.supply_cost_total,
        "transport_cost_total": run.transport_cost_total,
        "currency": run.currency,
        "budget": run.budget,
        "assumptions": run.assumptions,
        "limitations": run.limitations,
        "input_snapshot_hash": run.input_snapshot_hash,
        "is_saved_plan": run.is_saved_plan,
        "saved_by": run.saved_by,
        "saved_at": run.saved_at.isoformat() if run.saved_at else None,
        "data_mode": run.data_mode,
        "created_at": run.created_at.isoformat(),
        "allocations": [
            {
                "id": a.id,
                "depot_id": a.depot_id,
                "depot_name": depots.get(a.depot_id, "UNMET") if a.depot_id else "UNMET",
                "area_id": a.area_id,
                "area_name": areas.get(a.area_id, ""),
                "resource_type_id": a.resource_type_id,
                "resource_name": resources[a.resource_type_id].name if a.resource_type_id in resources else "",
                "unit": resources[a.resource_type_id].unit if a.resource_type_id in resources else "",
                "quantity": a.quantity,
                "unmet_quantity": a.unmet_quantity,
                "supply_cost": a.supply_cost,
                "transport_cost": a.transport_cost,
                "rationale": a.rationale,
            }
            for a in allocs
        ],
    }


@router.get("/events/{event_id}/optimisation-runs")
def list_optimisation_runs(
    event_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    runs = db.execute(select(OptimisationRun).where(OptimisationRun.event_id == event_id).order_by(OptimisationRun.created_at.desc())).scalars().all()
    depots = {d.id: d.name for d in db.execute(select(Depot)).scalars().all()}
    areas = {a.id: a.name for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    items = []
    for r in runs:
        allocs = db.execute(select(Allocation).where(Allocation.run_id == r.id)).scalars().all()
        items.append(_serialize_opt_run(r, allocs, depots, areas, resources))
    return {"items": items, "next_cursor": None}


@router.post("/events/{event_id}/optimisation-runs", status_code=202)
def create_optimisation_run(
    event_id: str,
    payload: OptimisationRunCreateRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if not event:
        raise AppError("EVENT_NOT_FOUND", f"Event '{event_id}' not found.", status_code=404)

    depots = {d.id: d for d in db.execute(select(Depot).where(Depot.status == "active")).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    areas = {a.id: a for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == event_id)).scalars().all()}
    inv_rows = db.execute(select(Inventory)).scalars().all()

    stocks: List[DepotStockInput] = []
    for inv in inv_rows:
        dep = depots.get(inv.depot_id)
        rt = resources.get(inv.resource_type_id)
        if not dep or not rt:
            continue
        stocks.append(
            DepotStockInput(
                depot_id=dep.id,
                depot_name=dep.name,
                depot_geometry=dep.geometry,
                resource_type_id=rt.id,
                resource_name=rt.name,
                available_quantity=max(0.0, inv.quantity - inv.reserved_quantity),
                unit_cost=inv.unit_cost,
                currency=inv.currency,
                is_integer_unit=rt.is_integer_unit,
            )
        )

    demand_inputs: List[DemandInput] = []
    if payload.demands is not None:
        for d in payload.demands:
            area = areas.get(d.area_id)
            rt = resources.get(d.resource_type_id)
            if not area:
                raise AppError("AREA_NOT_FOUND", f"Area '{d.area_id}' not found for event.", status_code=404)
            if not rt:
                raise AppError("RESOURCE_NOT_FOUND", f"Resource '{d.resource_type_id}' not found.", status_code=404)
            demand_inputs.append(
                DemandInput(
                    area_id=area.id,
                    area_name=area.name,
                    area_geometry=area.geometry,
                    resource_type_id=rt.id,
                    resource_name=rt.name,
                    quantity=d.quantity,
                    priority_weight=d.priority_weight,
                    currency=rt.currency,
                    is_integer_unit=rt.is_integer_unit,
                )
            )
    else:
        db_demands = db.execute(select(Demand).where(Demand.event_id == event_id)).scalars().all()
        for d in db_demands:
            area = areas.get(d.area_id)
            rt = resources.get(d.resource_type_id)
            if not area or not rt:
                continue
            demand_inputs.append(
                DemandInput(
                    area_id=area.id,
                    area_name=area.name,
                    area_geometry=area.geometry,
                    resource_type_id=rt.id,
                    resource_name=rt.name,
                    quantity=d.requested_quantity,
                    priority_weight=d.priority_weight,
                    currency=rt.currency,
                    is_integer_unit=rt.is_integer_unit,
                )
            )

    allow_unmet = bool(payload.constraints.get("allow_unmet_demand", True))
    result = solve_resource_allocation(
        currency=payload.currency.upper(),
        budget=payload.budget,
        allow_unmet_demand=allow_unmet,
        algorithm=payload.algorithm,
        stocks=stocks,
        demands=demand_inputs,
    )

    run = OptimisationRun(
        event_id=event_id,
        scenario_name=payload.scenario_name.strip(),
        algorithm=result["algorithm"],
        solver_version=result["solver_version"],
        objective="Minimize supply + transport cost + priority-weighted unmet demand penalty",
        constraints={"allow_unmet_demand": allow_unmet, "budget": payload.budget},
        status="succeeded",
        solver_status=result["solver_status"],
        cost_total=result["cost_total"],
        supply_cost_total=result["supply_cost_total"],
        transport_cost_total=result["transport_cost_total"],
        currency=payload.currency.upper(),
        budget=payload.budget,
        assumptions=result["assumptions"],
        limitations=result["limitations"],
        input_snapshot_hash=result["input_snapshot_hash"],
        data_mode=event.data_mode,
        created_by=current_user.id,
    )
    db.add(run)
    db.flush()

    alloc_rows: List[Allocation] = []
    for a in result["allocations"]:
        row = Allocation(
            run_id=run.id,
            depot_id=a["depot_id"],
            area_id=a["area_id"],
            resource_type_id=a["resource_type_id"],
            quantity=a["quantity"],
            unmet_quantity=a["unmet_quantity"],
            supply_cost=a["supply_cost"],
            transport_cost=a["transport_cost"],
            rationale=a["rationale"],
        )
        db.add(row)
        alloc_rows.append(row)

    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="OPTIMISATION_RUN_EXECUTED",
        entity_type="optimisation_run",
        entity_id=run.id,
        after_state={"solver_status": run.solver_status, "cost_total": run.cost_total},
    )
    db.commit()
    db.refresh(run)
    return _serialize_opt_run(run, alloc_rows, {k: v.name for k, v in depots.items()}, {k: v.name for k, v in areas.items()}, resources)


@router.get("/optimisation-runs/{run_id}")
def get_optimisation_run(
    run_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.execute(select(OptimisationRun).where(OptimisationRun.id == run_id)).scalar_one_or_none()
    if not run:
        raise AppError("OPTIMISATION_RUN_NOT_FOUND", f"Optimisation run '{run_id}' not found.", status_code=404)
    allocs = db.execute(select(Allocation).where(Allocation.run_id == run.id)).scalars().all()
    depots = {d.id: d.name for d in db.execute(select(Depot)).scalars().all()}
    areas = {a.id: a.name for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == run.event_id)).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    return _serialize_opt_run(run, allocs, depots, areas, resources)


@router.post("/optimisation-runs/{run_id}/save-plan")
def save_optimisation_plan(
    run_id: str,
    payload: SavePlanRequest,
    current_user: User = Depends(require_roles("coordinator")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    run = db.execute(select(OptimisationRun).where(OptimisationRun.id == run_id)).scalar_one_or_none()
    if not run:
        raise AppError("OPTIMISATION_RUN_NOT_FOUND", f"Optimisation run '{run_id}' not found.", status_code=404)
    if run.solver_status in {"infeasible", "unavailable"}:
        raise AppError("CANNOT_SAVE_INFEASIBLE_PLAN", "Infeasible or unavailable runs cannot be saved as an active plan.", status_code=409)

    allocs = db.execute(select(Allocation).where(Allocation.run_id == run.id)).scalars().all()
    if payload.reserve_inventory and not run.is_saved_plan:
        for a in allocs:
            if not a.depot_id or a.quantity <= 0:
                continue
            inv = db.execute(
                select(Inventory).where(Inventory.depot_id == a.depot_id, Inventory.resource_type_id == a.resource_type_id)
            ).scalar_one_or_none()
            if not inv or (inv.quantity - inv.reserved_quantity) < a.quantity - 1e-6:
                raise AppError("INSUFFICIENT_STOCK_TO_RESERVE", "Available inventory changed and can no longer cover this plan.", status_code=409)
            inv.reserved_quantity += a.quantity
            inv.version += 1

    run.is_saved_plan = True
    run.saved_by = current_user.id
    run.saved_at = utc_now()
    db.flush()
    record_audit(
        db,
        actor=current_user,
        action="COST_PLAN_SAVED",
        entity_type="optimisation_run",
        entity_id=run.id,
        after_state={"is_saved_plan": True, "reserve_inventory": payload.reserve_inventory, "cost_total": run.cost_total},
        reason=payload.notes,
    )
    db.commit()
    db.refresh(run)
    depots = {d.id: d.name for d in db.execute(select(Depot)).scalars().all()}
    areas = {a.id: a.name for a in db.execute(select(AffectedArea).where(AffectedArea.event_id == run.event_id)).scalars().all()}
    resources = {r.id: r for r in db.execute(select(ResourceType)).scalars().all()}
    return _serialize_opt_run(run, allocs, depots, areas, resources)
