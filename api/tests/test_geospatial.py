"""Geospatial validation, area computation, and intersection tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.errors import AppError
from app.services.geospatial import (
    compute_area_m2,
    compute_exposure_intersection,
    validate_geojson_geometry,
)


def test_valid_polygon_passes_and_computes_area() -> None:
    poly = {
        "type": "Polygon",
        "coordinates": [[[77.58, 12.96], [77.59, 12.96], [77.59, 12.97], [77.58, 12.97], [77.58, 12.96]]],
    }
    validated = validate_geojson_geometry(poly, allowed_types=["Polygon"])
    assert validated == poly
    area_m2 = compute_area_m2(poly)
    assert 1_100_000.0 < area_m2 < 1_300_000.0


def test_self_intersecting_polygon_rejected() -> None:
    bowtie = {
        "type": "Polygon",
        "coordinates": [[[77.58, 12.96], [77.60, 12.98], [77.60, 12.96], [77.58, 12.98], [77.58, 12.96]]],
    }
    with pytest.raises(AppError) as exc:
        validate_geojson_geometry(bowtie, allowed_types=["Polygon"])
    assert exc.value.status_code == 422
    assert exc.value.code == "INVALID_GEOMETRY"


def test_out_of_bounds_crs_rejected_not_shifted() -> None:
    projected_coords = {
        "type": "Polygon",
        "coordinates": [[[500000, 1400000], [500100, 1400000], [500100, 1400100], [500000, 1400100], [500000, 1400000]]],
    }
    with pytest.raises(AppError) as exc:
        validate_geojson_geometry(projected_coords)
    assert exc.value.code == "INVALID_CRS_BOUNDS"


def test_exposure_intersection_proportional_population_and_facilities() -> None:
    area = {
        "type": "Polygon",
        "coordinates": [[[77.58, 12.96], [77.59, 12.96], [77.59, 12.97], [77.58, 12.97], [77.58, 12.96]]],
    }
    pop_layer = SimpleNamespace(
        geometry={
            "type": "Polygon",
            "coordinates": [[[77.58, 12.96], [77.60, 12.96], [77.60, 12.97], [77.58, 12.97], [77.58, 12.96]]],
        },
        properties={"population": 1000},
    )
    fac_inside = SimpleNamespace(
        geometry={"type": "Point", "coordinates": [77.585, 12.965]},
        properties={"category": "clinic"},
    )
    fac_outside = SimpleNamespace(
        geometry={"type": "Point", "coordinates": [77.62, 12.99]},
        properties={"category": "shelter"},
    )
    res = compute_exposure_intersection(None, area, [pop_layer], [fac_inside, fac_outside])
    assert res["population_estimate"] == 500
    assert res["facility_counts"] == {"clinic": 1}
    assert res["coverage"] == 1.0
