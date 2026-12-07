"""Geospatial validation, geodesic distance, and PostGIS/Shapely spatial intersection services."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

from shapely.geometry import shape
from shapely.validation import explain_validity
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError

EARTH_RADIUS_M = 6_371_008.8


def validate_geojson_geometry(
    geom_dict: Any,
    allowed_types: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Validate GeoJSON geometry structure, WGS84 bounds, and topology without shifting coords."""
    if not isinstance(geom_dict, dict) or "type" not in geom_dict or "coordinates" not in geom_dict:
        raise AppError(
            "INVALID_GEOMETRY",
            "Geometry must be a GeoJSON object with 'type' and 'coordinates'.",
            status_code=422,
        )

    geom_type = geom_dict.get("type")
    if allowed_types and geom_type not in set(allowed_types):
        raise AppError(
            "INVALID_GEOMETRY_TYPE",
            f"Geometry type '{geom_type}' is not allowed.",
            status_code=422,
            details={"allowed_types": sorted(allowed_types)},
        )

    try:
        geom = shape(geom_dict)
    except Exception as exc:
        raise AppError(
            "INVALID_GEOMETRY",
            f"Could not parse GeoJSON geometry: {exc}",
            status_code=422,
        ) from exc

    if geom.is_empty:
        raise AppError("INVALID_GEOMETRY", "Geometry must not be empty.", status_code=422)

    if not geom.is_valid:
        reason = explain_validity(geom)
        raise AppError(
            "INVALID_GEOMETRY",
            f"Invalid geometry topology: {reason}",
            status_code=422,
            details={"validity_reason": reason},
        )

    minx, miny, maxx, maxy = geom.bounds
    if minx < -180.0 or maxx > 180.0 or miny < -90.0 or maxy > 90.0:
        raise AppError(
            "INVALID_CRS_BOUNDS",
            "Coordinates must be WGS84 (EPSG:4326) within [-180, 180] lon and [-90, 90] lat.",
            status_code=422,
            details={"bounds": [minx, miny, maxx, maxy]},
        )

    return geom_dict


def compute_area_m2(geom_dict: Dict[str, Any], db: Optional[Session] = None) -> float:
    """Compute surface area in square metres.

    Uses PostGIS geography ST_Area when backed by PostgreSQL, or a local spherical
    ellipsoidal approximation via Shapely when running without PostgreSQL.
    """
    if db is not None and db.bind is not None and db.bind.dialect.name == "postgresql":
        result = db.execute(
            text("SELECT ST_Area(ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4326)::geography)"),
            {"geojson": json.dumps(geom_dict)},
        ).scalar()
        if result is not None:
            return float(result)

    geom = shape(geom_dict)
    if geom.geom_type not in {"Polygon", "MultiPolygon"}:
        return 0.0
    _, lat_min, _, lat_max = geom.bounds
    mean_lat_rad = math.radians((lat_min + lat_max) / 2.0)
    m_per_deg_lat = 111_132.92 - 559.82 * math.cos(2 * mean_lat_rad) + 1.175 * math.cos(4 * mean_lat_rad)
    m_per_deg_lon = 111_412.84 * math.cos(mean_lat_rad) - 93.5 * math.cos(3 * mean_lat_rad)
    return round(abs(geom.area) * m_per_deg_lat * m_per_deg_lon, 2)


def haversine_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def geometry_centroid_lonlat(geom_dict: Dict[str, Any]) -> Tuple[float, float]:
    """Return (lon, lat) centroid for a GeoJSON geometry."""
    c = shape(geom_dict).centroid
    return float(c.x), float(c.y)


def compute_exposure_intersection(
    db: Optional[Session],
    area_geom: Dict[str, Any],
    population_layers: List[Any],
    facility_layers: List[Any],
) -> Dict[str, Any]:
    """Intersect an affected-area polygon against population grid cells and critical facilities.

    Uses PostGIS ST_Intersects / ST_Intersection / ST_Area on PostgreSQL and Shapely locally.
    """
    use_postgis = db is not None and db.bind is not None and db.bind.dialect.name == "postgresql"
    area_shape = shape(area_geom)
    area_json = json.dumps(area_geom)

    pop_total: Optional[int] = None
    pop_layers_matched = 0
    if population_layers:
        pop_acc = 0.0
        for layer in population_layers:
            layer_pop = float((layer.properties or {}).get("population", 0))
            if layer_pop <= 0:
                continue
            if use_postgis:
                assert db is not None
                frac = db.execute(
                    text(
                        """
                        SELECT CASE
                            WHEN ST_Area(g_layer::geography) > 0 AND ST_Intersects(g_area, g_layer)
                            THEN ST_Area(ST_Intersection(g_area, g_layer)::geography) / ST_Area(g_layer::geography)
                            ELSE 0.0
                        END
                        FROM (
                            SELECT
                                ST_SetSRID(ST_GeomFromGeoJSON(:area_json), 4326) AS g_area,
                                ST_SetSRID(ST_GeomFromGeoJSON(:layer_json), 4326) AS g_layer
                        ) t
                        """
                    ),
                    {"area_json": area_json, "layer_json": json.dumps(layer.geometry)},
                ).scalar()
                ratio = float(frac or 0.0)
            else:
                layer_shape = shape(layer.geometry)
                if layer_shape.area > 0 and area_shape.intersects(layer_shape):
                    ratio = area_shape.intersection(layer_shape).area / layer_shape.area
                else:
                    ratio = 0.0
            if ratio > 0:
                pop_layers_matched += 1
                pop_acc += layer_pop * min(1.0, ratio)
        if pop_layers_matched > 0:
            pop_total = int(round(pop_acc))

    facility_counts: Optional[Dict[str, int]] = None
    if facility_layers:
        counts: Dict[str, int] = {}
        for fac in facility_layers:
            if use_postgis:
                assert db is not None
                hits = db.execute(
                    text(
                        "SELECT ST_Intersects(ST_SetSRID(ST_GeomFromGeoJSON(:a), 4326), ST_SetSRID(ST_GeomFromGeoJSON(:f), 4326))"
                    ),
                    {"a": area_json, "f": json.dumps(fac.geometry)},
                ).scalar()
                is_inside = bool(hits)
            else:
                is_inside = area_shape.intersects(shape(fac.geometry))
            if is_inside:
                cat = str((fac.properties or {}).get("category", "other"))
                counts[cat] = counts.get(cat, 0) + 1
        if counts or pop_total is not None:
            facility_counts = counts
        else:
            # Outside both population grid and mapped facility points -> coverage unknown, do not assume zero
            facility_counts = None

    limitations: List[str] = [
        "Population exposure is an approximate area-proportional gridded estimate; never infer individual harm."
    ]
    if pop_total is None:
        limitations.append("No overlapping population grid layer covers this area; population exposure is unknown.")
    if facility_counts is None:
        limitations.append("No critical facility reference layer configured for this event.")

    known_layers = int(pop_total is not None) + int(facility_counts is not None)
    coverage = round(known_layers / 2.0, 2)

    return {
        "population_estimate": pop_total,
        "facility_counts": facility_counts,
        "calculation_method": "postgis_area_proportional_v1" if use_postgis else "shapely_area_proportional_v1",
        "coverage": coverage,
        "limitations": limitations,
    }
