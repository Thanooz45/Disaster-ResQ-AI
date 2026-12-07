"""Cost-optimised resource allocation service (OR-Tools MIP/LP + deterministic greedy baseline)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ortools.linear_solver import pywraplp

from app.core.errors import AppError
from app.services.geospatial import geometry_centroid_lonlat, haversine_distance_m

TRANSPORT_COST_PER_KM_PER_UNIT = 12.0
UNMET_PENALTY_BASE = 100_000.0


@dataclass
class DepotStockInput:
    depot_id: str
    depot_name: str
    depot_geometry: Dict[str, Any]
    resource_type_id: str
    resource_name: str
    available_quantity: float
    unit_cost: float
    currency: str
    is_integer_unit: bool


@dataclass
class DemandInput:
    area_id: str
    area_name: str
    area_geometry: Dict[str, Any]
    resource_type_id: str
    resource_name: str
    quantity: float
    priority_weight: float
    currency: str
    is_integer_unit: bool


def _pair_transport_cost(depot_geom: Dict[str, Any], area_geom: Dict[str, Any]) -> float:
    d_lon, d_lat = geometry_centroid_lonlat(depot_geom)
    a_lon, a_lat = geometry_centroid_lonlat(area_geom)
    dist_km = haversine_distance_m(d_lon, d_lat, a_lon, a_lat) / 1000.0
    return round(dist_km * TRANSPORT_COST_PER_KM_PER_UNIT, 2)


def solve_resource_allocation(
    *,
    currency: str,
    budget: Optional[float],
    allow_unmet_demand: bool,
    algorithm: str,
    stocks: List[DepotStockInput],
    demands: List[DemandInput],
    timeout_ms: int = 5000,
) -> Dict[str, Any]:
    """Solve capacitated supply + transport cost minimisation with optional budget constraint."""
    if budget is not None and budget < 0:
        raise AppError("INVALID_BUDGET", "Budget must be nonnegative.", status_code=422)

    for d in demands:
        if d.quantity < 0:
            raise AppError("INVALID_DEMAND", "Demand quantities must be nonnegative.", status_code=422)
        if d.currency != currency:
            raise AppError(
                "CURRENCY_MISMATCH",
                f"All demands must match run currency '{currency}' (found '{d.currency}').",
                status_code=422,
            )
        if d.is_integer_unit and abs(d.quantity - round(d.quantity)) > 1e-9:
            raise AppError(
                "INTEGER_UNIT_REQUIRED",
                f"Resource '{d.resource_name}' requires integer quantities.",
                status_code=422,
            )

    for s in stocks:
        if s.currency != currency:
            raise AppError(
                "CURRENCY_MISMATCH",
                f"Inventory for '{s.resource_name}' uses currency '{s.currency}', expected '{currency}'.",
                status_code=422,
            )

    snapshot_payload = {
        "currency": currency,
        "budget": budget,
        "allow_unmet_demand": allow_unmet_demand,
        "algorithm": algorithm,
        "stocks": [
            {
                "depot_id": s.depot_id,
                "resource_type_id": s.resource_type_id,
                "available": s.available_quantity,
                "unit_cost": s.unit_cost,
            }
            for s in sorted(stocks, key=lambda x: (x.depot_id, x.resource_type_id))
        ],
        "demands": [
            {
                "area_id": d.area_id,
                "resource_type_id": d.resource_type_id,
                "quantity": d.quantity,
                "priority_weight": d.priority_weight,
            }
            for d in sorted(demands, key=lambda x: (x.area_id, x.resource_type_id))
        ],
    }
    snapshot_hash = hashlib.sha256(
        json.dumps(snapshot_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    assumptions = [
        f"Transport cost assumed at {TRANSPORT_COST_PER_KM_PER_UNIT:.2f} {currency} per km per unit (straight-line geodesic distance).",
        "Single currency enforced across all inventory and demands.",
    ]
    limitations = [
        "Straight-line geodesic transport approximation; does not account for road closures or vehicle capacity.",
    ]

    # Handle empty / zero-demand cleanly
    total_requested = sum(d.quantity for d in demands)
    if not demands or total_requested == 0:
        return {
            "algorithm": algorithm,
            "solver_version": "ortools-cbc-v1" if algorithm == "ortools_min_cost" else "greedy-baseline-v1",
            "solver_status": "optimal",
            "cost_total": 0.0,
            "supply_cost_total": 0.0,
            "transport_cost_total": 0.0,
            "allocations": [],
            "assumptions": assumptions,
            "limitations": limitations + ["Zero demand requested; no allocations required."],
            "input_snapshot_hash": snapshot_hash,
        }

    if algorithm == "greedy_baseline":
        return _solve_greedy_baseline(
            currency=currency,
            budget=budget,
            allow_unmet_demand=allow_unmet_demand,
            stocks=stocks,
            demands=demands,
            assumptions=assumptions,
            limitations=limitations,
            snapshot_hash=snapshot_hash,
        )

    return _solve_ortools(
        currency=currency,
        budget=budget,
        allow_unmet_demand=allow_unmet_demand,
        stocks=stocks,
        demands=demands,
        assumptions=assumptions,
        limitations=limitations,
        snapshot_hash=snapshot_hash,
        timeout_ms=timeout_ms,
    )


def _solve_ortools(
    *,
    currency: str,
    budget: Optional[float],
    allow_unmet_demand: bool,
    stocks: List[DepotStockInput],
    demands: List[DemandInput],
    assumptions: List[str],
    limitations: List[str],
    snapshot_hash: str,
    timeout_ms: int,
) -> Dict[str, Any]:
    solver = pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        return {
            "algorithm": "ortools_min_cost",
            "solver_version": "unavailable",
            "solver_status": "unavailable",
            "cost_total": 0.0,
            "supply_cost_total": 0.0,
            "transport_cost_total": 0.0,
            "allocations": [],
            "assumptions": assumptions,
            "limitations": limitations + ["OR-Tools CBC solver could not be initialized."],
            "input_snapshot_hash": snapshot_hash,
        }

    solver.SetTimeLimit(timeout_ms)

    # Index stocks by (depot_id, resource_type_id)
    stock_by_res: Dict[str, List[DepotStockInput]] = {}
    for s in stocks:
        stock_by_res.setdefault(s.resource_type_id, []).append(s)

    alloc_vars: Dict[tuple, Any] = {}
    unmet_vars: Dict[int, Any] = {}
    pair_costs: Dict[tuple, tuple] = {}

    for idx, d in enumerate(demands):
        if d.is_integer_unit:
            unmet_vars[idx] = solver.IntVar(0.0, d.quantity, f"unmet_{idx}")
        else:
            unmet_vars[idx] = solver.NumVar(0.0, d.quantity, f"unmet_{idx}")

        matching_stocks = stock_by_res.get(d.resource_type_id, [])
        for s in matching_stocks:
            key = (idx, s.depot_id)
            ub = min(d.quantity, max(0.0, s.available_quantity))
            if d.is_integer_unit:
                var = solver.IntVar(0.0, float(int(ub)), f"x_{idx}_{s.depot_id}")
            else:
                var = solver.NumVar(0.0, ub, f"x_{idx}_{s.depot_id}")
            alloc_vars[key] = var
            t_cost = _pair_transport_cost(s.depot_geometry, d.area_geometry)
            pair_costs[key] = (s.unit_cost, t_cost)

        # Demand balance: sum(allocations) + unmet == requested
        ct = solver.Constraint(d.quantity, d.quantity, f"demand_{idx}")
        for s in matching_stocks:
            ct.SetCoefficient(alloc_vars[(idx, s.depot_id)], 1.0)
        ct.SetCoefficient(unmet_vars[idx], 1.0)
        if not allow_unmet_demand:
            unmet_vars[idx].SetBounds(0.0, 0.0)

    # Stock capacity constraints per (depot_id, resource_type_id)
    for s in stocks:
        relevant_vars = [
            alloc_vars[(idx, s.depot_id)]
            for idx, d in enumerate(demands)
            if d.resource_type_id == s.resource_type_id and (idx, s.depot_id) in alloc_vars
        ]
        if relevant_vars:
            ct_stock = solver.Constraint(0.0, max(0.0, s.available_quantity), f"stock_{s.depot_id}_{s.resource_type_id}")
            for v in relevant_vars:
                ct_stock.SetCoefficient(v, 1.0)

    # Budget constraint
    if budget is not None:
        ct_budget = solver.Constraint(0.0, budget, "budget_cap")
        for key, var in alloc_vars.items():
            s_cost, t_cost = pair_costs[key]
            ct_budget.SetCoefficient(var, s_cost + t_cost)

    # Objective: minimize supply + transport + priority-weighted unmet demand penalty
    objective = solver.Objective()
    for key, var in alloc_vars.items():
        s_cost, t_cost = pair_costs[key]
        objective.SetCoefficient(var, s_cost + t_cost)
    for idx, d in enumerate(demands):
        objective.SetCoefficient(unmet_vars[idx], UNMET_PENALTY_BASE * max(0.1, d.priority_weight))
    objective.SetMinimization()

    status_code = solver.Solve()
    status_map = {
        pywraplp.Solver.OPTIMAL: "optimal",
        pywraplp.Solver.FEASIBLE: "feasible",
        pywraplp.Solver.INFEASIBLE: "infeasible",
        pywraplp.Solver.UNBOUNDED: "infeasible",
        pywraplp.Solver.ABNORMAL: "unavailable",
        pywraplp.Solver.NOT_SOLVED: "unavailable",
    }
    solver_status = status_map.get(status_code, "unavailable")

    if solver_status in {"infeasible", "unavailable"}:
        # Build explicit explanation of unmet demand/budget conflict
        unmet_allocs = [
            {
                "depot_id": None,
                "area_id": d.area_id,
                "resource_type_id": d.resource_type_id,
                "quantity": 0.0,
                "unmet_quantity": d.quantity,
                "supply_cost": 0.0,
                "transport_cost": 0.0,
                "rationale": "Infeasible under current stock or budget constraints with allow_unmet_demand=false.",
            }
            for d in demands
            if d.quantity > 0
        ]
        return {
            "algorithm": "ortools_min_cost",
            "solver_version": f"ortools-{pywraplp.__name__}-cbc",
            "solver_status": solver_status,
            "cost_total": 0.0,
            "supply_cost_total": 0.0,
            "transport_cost_total": 0.0,
            "allocations": unmet_allocs,
            "assumptions": assumptions,
            "limitations": limitations
            + [
                "No feasible solution satisfied all demands within available stock and budget."
                if solver_status == "infeasible"
                else "Solver failed or timed out before finding a solution."
            ],
            "input_snapshot_hash": snapshot_hash,
        }

    allocations_out: List[Dict[str, Any]] = []
    supply_total = 0.0
    transport_total = 0.0

    for idx, d in enumerate(demands):
        matching_stocks = stock_by_res.get(d.resource_type_id, [])
        for s in matching_stocks:
            qty = float(alloc_vars[(idx, s.depot_id)].solution_value())
            if d.is_integer_unit:
                qty = float(round(qty))
            if qty > 1e-6:
                s_cost, t_cost = pair_costs[(idx, s.depot_id)]
                line_supply = round(qty * s_cost, 2)
                line_transport = round(qty * t_cost, 2)
                supply_total += line_supply
                transport_total += line_transport
                allocations_out.append(
                    {
                        "depot_id": s.depot_id,
                        "area_id": d.area_id,
                        "resource_type_id": d.resource_type_id,
                        "quantity": qty,
                        "unmet_quantity": 0.0,
                        "supply_cost": line_supply,
                        "transport_cost": line_transport,
                        "rationale": f"Allocated {qty:g} from {s.depot_name} to {d.area_name} via OR-Tools CBC.",
                    }
                )
        unmet_qty = float(unmet_vars[idx].solution_value())
        if d.is_integer_unit:
            unmet_qty = float(round(unmet_qty))
        if unmet_qty > 1e-6:
            allocations_out.append(
                {
                    "depot_id": None,
                    "area_id": d.area_id,
                    "resource_type_id": d.resource_type_id,
                    "quantity": 0.0,
                    "unmet_quantity": unmet_qty,
                    "supply_cost": 0.0,
                    "transport_cost": 0.0,
                    "rationale": f"Unmet demand ({unmet_qty:g}) due to stock or budget limit.",
                }
            )

    return {
        "algorithm": "ortools_min_cost",
        "solver_version": "ortools-cbc-v1",
        "solver_status": solver_status,
        "cost_total": round(supply_total + transport_total, 2),
        "supply_cost_total": round(supply_total, 2),
        "transport_cost_total": round(transport_total, 2),
        "allocations": allocations_out,
        "assumptions": assumptions,
        "limitations": limitations,
        "input_snapshot_hash": snapshot_hash,
    }


def _solve_greedy_baseline(
    *,
    currency: str,
    budget: Optional[float],
    allow_unmet_demand: bool,
    stocks: List[DepotStockInput],
    demands: List[DemandInput],
    assumptions: List[str],
    limitations: List[str],
    snapshot_hash: str,
) -> Dict[str, Any]:
    """Transparent deterministic greedy baseline sorted by priority_weight desc, unit+transport cost asc."""
    remaining_stock = {(s.depot_id, s.resource_type_id): max(0.0, s.available_quantity) for s in stocks}
    remaining_budget = budget if budget is not None else float("inf")
    allocations_out: List[Dict[str, Any]] = []
    supply_total = 0.0
    transport_total = 0.0
    any_unmet = False

    sorted_demands = sorted(demands, key=lambda d: (-d.priority_weight, d.area_id, d.resource_type_id))
    for d in sorted_demands:
        needed = d.quantity
        candidates = [s for s in stocks if s.resource_type_id == d.resource_type_id]
        candidates.sort(
            key=lambda s: (s.unit_cost + _pair_transport_cost(s.depot_geometry, d.area_geometry), s.depot_id)
        )
        for s in candidates:
            if needed <= 1e-6:
                break
            avail = remaining_stock.get((s.depot_id, s.resource_type_id), 0.0)
            if avail <= 1e-6:
                continue
            t_cost = _pair_transport_cost(s.depot_geometry, d.area_geometry)
            unit_total = s.unit_cost + t_cost
            max_by_budget = needed if unit_total <= 0 else (remaining_budget / unit_total)
            take = min(needed, avail, max_by_budget)
            if d.is_integer_unit:
                take = float(int(take))
            if take <= 1e-6:
                continue
            remaining_stock[(s.depot_id, s.resource_type_id)] -= take
            if budget is not None:
                remaining_budget -= take * unit_total
            needed -= take
            line_supply = round(take * s.unit_cost, 2)
            line_transport = round(take * t_cost, 2)
            supply_total += line_supply
            transport_total += line_transport
            allocations_out.append(
                {
                    "depot_id": s.depot_id,
                    "area_id": d.area_id,
                    "resource_type_id": d.resource_type_id,
                    "quantity": take,
                    "unmet_quantity": 0.0,
                    "supply_cost": line_supply,
                    "transport_cost": line_transport,
                    "rationale": f"Greedy baseline allocated {take:g} from {s.depot_name} to {d.area_name}.",
                }
            )
        if needed > 1e-6:
            any_unmet = True
            allocations_out.append(
                {
                    "depot_id": None,
                    "area_id": d.area_id,
                    "resource_type_id": d.resource_type_id,
                    "quantity": 0.0,
                    "unmet_quantity": round(needed, 4),
                    "supply_cost": 0.0,
                    "transport_cost": 0.0,
                    "rationale": "Unmet demand under greedy baseline (insufficient stock or budget).",
                }
            )

    solver_status = "infeasible" if (any_unmet and not allow_unmet_demand) else "feasible"
    return {
        "algorithm": "greedy_baseline",
        "solver_version": "greedy-baseline-v1",
        "solver_status": solver_status,
        "cost_total": round(supply_total + transport_total, 2),
        "supply_cost_total": round(supply_total, 2),
        "transport_cost_total": round(transport_total, 2),
        "allocations": allocations_out,
        "assumptions": assumptions + ["Greedy heuristic prioritizes higher-weight demand and lowest unit+transport cost; does not guarantee global optimality."],
        "limitations": limitations,
        "input_snapshot_hash": snapshot_hash,
    }
