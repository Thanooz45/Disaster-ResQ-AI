"""Optimisation solver unit tests (stock, budget, integer rules, infeasible, zero demand)."""

from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.services.optimisation import DemandInput, DepotStockInput, solve_resource_allocation


def _sample_stocks():
    return [
        DepotStockInput(
            depot_id="d1",
            depot_name="Depot A",
            depot_geometry={"type": "Point", "coordinates": [77.58, 12.96]},
            resource_type_id="r1",
            resource_name="Water Kit",
            available_quantity=50.0,
            unit_cost=100.0,
            currency="INR",
            is_integer_unit=True,
        ),
        DepotStockInput(
            depot_id="d2",
            depot_name="Depot B",
            depot_geometry={"type": "Point", "coordinates": [77.62, 12.99]},
            resource_type_id="r1",
            resource_name="Water Kit",
            available_quantity=50.0,
            unit_cost=200.0,
            currency="INR",
            is_integer_unit=True,
        ),
    ]


def _sample_demand(qty: float = 70.0):
    return [
        DemandInput(
            area_id="a1",
            area_name="Sector 1",
            area_geometry={"type": "Point", "coordinates": [77.585, 12.962]},
            resource_type_id="r1",
            resource_name="Water Kit",
            quantity=qty,
            priority_weight=1.0,
            currency="INR",
            is_integer_unit=True,
        )
    ]


def test_ortools_respects_stock_and_picks_cheaper_depot_first() -> None:
    res = solve_resource_allocation(
        currency="INR",
        budget=None,
        allow_unmet_demand=True,
        algorithm="ortools_min_cost",
        stocks=_sample_stocks(),
        demands=_sample_demand(70.0),
    )
    assert res["solver_status"] == "optimal"
    by_depot = {a["depot_id"]: a["quantity"] for a in res["allocations"] if a["depot_id"]}
    assert by_depot["d1"] == 50.0
    assert by_depot["d2"] == 20.0
    assert sum(a["unmet_quantity"] for a in res["allocations"]) == 0.0


def test_infeasible_when_budget_too_low_and_unmet_disallowed() -> None:
    res = solve_resource_allocation(
        currency="INR",
        budget=1000.0,
        allow_unmet_demand=False,
        algorithm="ortools_min_cost",
        stocks=_sample_stocks(),
        demands=_sample_demand(70.0),
    )
    assert res["solver_status"] == "infeasible"


def test_zero_demand_returns_zero_cost_optimal() -> None:
    res = solve_resource_allocation(
        currency="INR",
        budget=1000.0,
        allow_unmet_demand=False,
        algorithm="ortools_min_cost",
        stocks=_sample_stocks(),
        demands=_sample_demand(0.0),
    )
    assert res["solver_status"] == "optimal"
    assert res["cost_total"] == 0.0
    assert res["allocations"] == []


def test_currency_mismatch_and_fractional_integer_unit_rejected() -> None:
    with pytest.raises(AppError) as exc1:
        solve_resource_allocation(
            currency="USD",
            budget=None,
            allow_unmet_demand=True,
            algorithm="greedy_baseline",
            stocks=_sample_stocks(),
            demands=_sample_demand(10.0),
        )
    assert exc1.value.code == "CURRENCY_MISMATCH"

    with pytest.raises(AppError) as exc2:
        solve_resource_allocation(
            currency="INR",
            budget=None,
            allow_unmet_demand=True,
            algorithm="ortools_min_cost",
            stocks=_sample_stocks(),
            demands=_sample_demand(10.5),
        )
    assert exc2.value.code == "INTEGER_UNIT_REQUIRED"
