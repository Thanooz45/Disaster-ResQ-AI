"""Parametric building & infrastructure damage cost estimation (public & private assets)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from shapely.geometry import shape

from app.services.geospatial import compute_area_m2, haversine_distance_m

# Transparent regional baseline replacement cost rates in INR per m2 (or per km for roads).
# Always disclosed in `assumptions` and `limitations` as parametric planning estimates, not appraisals.
PUBLIC_BUILDING_TAGS = {
    "hospital",
    "clinic",
    "school",
    "university",
    "college",
    "civic",
    "public",
    "government",
    "fire_station",
    "police",
    "water_plant",
    "power_substation",
    "shelter",
    "transportation",
}

REPLACEMENT_RATE_INR_PER_M2: Dict[str, float] = {
    "hospital": 42_000.0,
    "clinic": 35_000.0,
    "school": 28_000.0,
    "civic": 32_000.0,
    "government": 32_000.0,
    "power_substation": 55_000.0,
    "water_plant": 48_000.0,
    "shelter": 24_000.0,
    "commercial": 30_000.0,
    "retail": 28_000.0,
    "industrial": 24_000.0,
    "warehouse": 20_000.0,
    "apartments": 26_000.0,
    "residential": 22_000.0,
    "house": 20_000.0,
    "yes": 22_000.0,
}

ROAD_REPAIR_INR_PER_KM = 3_500_000.0

DAMAGE_MULTIPLIERS: Dict[str, float] = {
    "no-damage": 0.0,
    "minor-damage": 0.15,
    "major-damage": 0.50,
    "destroyed": 1.0,
}


DEBRIS_CLEARANCE_RATE_INR_PER_M2 = 850.0


def _compute_rebuild_breakdown(
    *,
    full_replacement: float,
    gross_floor_m2: float,
    tier: str,
    cost_index: float,
) -> Dict[str, Any]:
    """Compute structural rebuild, MEP/finishing, debris clearance, and duration."""
    mult = DAMAGE_MULTIPLIERS[tier]
    damage_cost = round(full_replacement * mult, 2)
    structural = round(damage_cost * 0.70, 2)
    mep_finishing = round(damage_cost * 0.30, 2)
    if tier == "no-damage":
        debris = 0.0
        rebuild_days = 0
    elif tier == "minor-damage":
        debris = round(gross_floor_m2 * DEBRIS_CLEARANCE_RATE_INR_PER_M2 * cost_index * 0.15, 2)
        rebuild_days = max(14, round(15 + (gross_floor_m2 / 250.0) * 5))
    elif tier == "major-damage":
        debris = round(gross_floor_m2 * DEBRIS_CLEARANCE_RATE_INR_PER_M2 * cost_index * 0.45, 2)
        rebuild_days = max(45, round(60 + (gross_floor_m2 / 200.0) * 15))
    else:  # destroyed
        debris = round(gross_floor_m2 * DEBRIS_CLEARANCE_RATE_INR_PER_M2 * cost_index * 1.0, 2)
        rebuild_days = max(90, round(150 + (gross_floor_m2 / 150.0) * 25))
    rebuild_total = round(structural + mep_finishing + debris, 2)
    return {
        "estimated_damage_cost": damage_cost,
        "structural_rebuild_cost": structural,
        "mep_finishing_cost": mep_finishing,
        "debris_clearance_cost": debris,
        "rebuild_cost_total": rebuild_total,
        "estimated_rebuild_days": int(rebuild_days),
    }


def classify_ownership(asset_type: str, explicit_ownership: Optional[str] = None) -> str:
    if explicit_ownership in {"public", "private"}:
        return explicit_ownership
    norm = (asset_type or "yes").strip().lower()
    if norm in PUBLIC_BUILDING_TAGS:
        return "public"
    return "private"


def _infer_damage_tier_for_geometry(geom_dict: Dict[str, Any], affected_areas: List[Any]) -> Dict[str, Any]:
    """Match geometry against reviewed/proposed flood affected areas to infer damage multiplier."""
    g = shape(geom_dict)
    best_severity = 0.0
    matched_area = None
    for area in affected_areas:
        if getattr(area, "review_status", "") == "rejected":
            continue
        a_shape = shape(area.geometry)
        if g.intersects(a_shape):
            sev = float(area.severity_level or 50.0)
            if sev > best_severity:
                best_severity = sev
                matched_area = area.name

    if best_severity >= 85.0:
        tier = "destroyed"
    elif best_severity >= 65.0:
        tier = "major-damage"
    elif best_severity >= 40.0 or matched_area is not None:
        tier = "minor-damage"
    else:
        tier = "no-damage"
    return {"tier": tier, "multiplier": DAMAGE_MULTIPLIERS[tier], "matched_area": matched_area}


def estimate_land_damage_costs(
    *,
    buildings: List[Dict[str, Any]],
    reference_layers: List[Any],
    affected_areas: List[Any],
    currency: str = "INR",
    regional_cost_index: float = 1.0,
    override_damage_tier: Optional[str] = None,
) -> Dict[str, Any]:
    """Estimate parametric damage & rebuild costs for real buildings & public/private infrastructure."""
    cost_index = max(0.2, min(5.0, float(regional_cost_index)))
    building_items: List[Dict[str, Any]] = []
    public_total = 0.0
    private_total = 0.0
    road_total = 0.0
    total_rebuild = 0.0
    total_full_replacement = 0.0
    damaged_count = 0
    unaffected_count = 0

    def _append_asset(
        *,
        asset_id: str,
        name: str,
        asset_class: str,
        ownership: str,
        levels: int,
        footprint_m2: float,
        gross_floor_m2: float,
        geom_dict: Dict[str, Any],
        default_rate: float,
        source_name: str,
    ) -> None:
        nonlocal public_total, private_total, total_rebuild, total_full_replacement, damaged_count, unaffected_count
        inferred = _infer_damage_tier_for_geometry(geom_dict, affected_areas)
        tier = override_damage_tier if override_damage_tier in DAMAGE_MULTIPLIERS else inferred["tier"]
        mult = DAMAGE_MULTIPLIERS[tier]
        unit_rate = REPLACEMENT_RATE_INR_PER_M2.get(asset_class, default_rate) * cost_index
        full_replacement = round(gross_floor_m2 * unit_rate, 2)
        breakdown = _compute_rebuild_breakdown(
            full_replacement=full_replacement,
            gross_floor_m2=gross_floor_m2,
            tier=tier,
            cost_index=cost_index,
        )
        est_dmg = breakdown["estimated_damage_cost"]
        if ownership == "public":
            public_total += est_dmg
        else:
            private_total += est_dmg
        total_rebuild += breakdown["rebuild_cost_total"]
        total_full_replacement += full_replacement
        if tier == "no-damage":
            unaffected_count += 1
        else:
            damaged_count += 1

        building_items.append(
            {
                "id": asset_id,
                "name": name,
                "asset_class": asset_class,
                "ownership": ownership,
                "footprint_m2": round(footprint_m2, 1),
                "levels": levels,
                "gross_floor_m2": gross_floor_m2,
                "unit_rate_per_m2": round(unit_rate, 2),
                "damage_tier": tier,
                "damage_multiplier": mult,
                "matched_flood_sector": inferred["matched_area"],
                "full_replacement_cost": full_replacement,
                **breakdown,
                "source_name": source_name,
            }
        )

    # 1. Real OSM Buildings or user-supplied building footprints
    for idx, b in enumerate(buildings):
        geom = b.get("geometry")
        if not isinstance(geom, dict):
            continue
        b_type = str(b.get("building_type") or b.get("type") or "yes").lower()
        name = str(b.get("name") or f"Building #{idx + 1}")
        ownership = classify_ownership(b_type, b.get("ownership"))
        levels = max(1, int(b.get("levels") or (2 if b_type in {"apartments", "commercial", "hospital", "school"} else 1)))
        footprint_m2 = float(b.get("footprint_m2") or compute_area_m2(geom))
        if footprint_m2 <= 0:
            footprint_m2 = 120.0
        gross_floor_m2 = round(footprint_m2 * levels, 1)
        _append_asset(
            asset_id=str(b.get("id") or f"b-{idx}"),
            name=name,
            asset_class=b_type,
            ownership=ownership,
            levels=levels,
            footprint_m2=footprint_m2,
            gross_floor_m2=gross_floor_m2,
            geom_dict=geom,
            default_rate=22_000.0,
            source_name=str(b.get("source_name") or "OpenStreetMap Building Footprint (ODbL)"),
        )

    # 2. Reference Critical Facilities (treated as public infrastructure points with typical footprint 350 m2)
    for fac in reference_layers:
        if fac.layer_type != "critical_facility":
            continue
        cat = str((fac.properties or {}).get("category") or "civic").lower()
        ownership = classify_ownership(cat)
        footprint_m2 = float((fac.properties or {}).get("footprint_m2", 350.0))
        _append_asset(
            asset_id=fac.id,
            name=fac.name,
            asset_class=cat,
            ownership=ownership,
            levels=1,
            footprint_m2=footprint_m2,
            gross_floor_m2=footprint_m2,
            geom_dict=fac.geometry,
            default_rate=32_000.0,
            source_name=fac.source_name,
        )

    # 3. Road Infrastructure Segments intersecting flood polygons
    road_items: List[Dict[str, Any]] = []
    for road in reference_layers:
        if road.layer_type != "road_network":
            continue
        coords = (road.geometry or {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        length_m = sum(
            haversine_distance_m(float(coords[i][0]), float(coords[i][1]), float(coords[i + 1][0]), float(coords[i + 1][1]))
            for i in range(len(coords) - 1)
        )
        length_km = length_m / 1000.0
        inferred = _infer_damage_tier_for_geometry(road.geometry, affected_areas)
        tier = override_damage_tier if override_damage_tier in DAMAGE_MULTIPLIERS else inferred["tier"]
        mult = DAMAGE_MULTIPLIERS[tier]
        est_cost = round(length_km * ROAD_REPAIR_INR_PER_KM * cost_index * mult, 2)
        road_total += est_cost
        total_rebuild += est_cost
        road_items.append(
            {
                "id": road.id,
                "name": road.name,
                "ownership": "public",
                "length_km": round(length_km, 2),
                "damage_tier": tier,
                "matched_flood_sector": inferred["matched_area"],
                "estimated_damage_cost": est_cost,
                "rebuild_cost_total": est_cost,
                "source_name": road.source_name,
            }
        )

    total_estimated = round(public_total + private_total + road_total, 2)
    return {
        "calculation_method": "parametric_footprint_rebuild_v2",
        "currency": currency,
        "regional_cost_index": cost_index,
        "summary": {
            "buildings_and_facilities_count": len(building_items),
            "damaged_buildings_count": damaged_count,
            "unaffected_buildings_count": unaffected_count,
            "roads_count": len(road_items),
            "public_buildings_cost": round(public_total, 2),
            "private_buildings_cost": round(private_total, 2),
            "road_infrastructure_cost": round(road_total, 2),
            "total_estimated_cost": total_estimated,
            "total_rebuild_cost": round(total_rebuild, 2),
            "total_full_replacement_value": round(total_full_replacement + road_total, 2),
        },
        "buildings": building_items,
        "roads": road_items,
        "assumptions": [
            f"Regional cost index = {cost_index:.2f}; residential 22,000 {currency}/m2, hospital 42,000 {currency}/m2, road rehab 3,500,000 {currency}/km.",
            "Rebuild cost = Structural (70%) + MEP/Finishing (30%) + Debris Clearance (850 INR/m2 scaled by damage tier).",
            "Damage multipliers: minor-damage=15%, major-damage=50%, destroyed=100% of full parametric replacement cost.",
        ],
        "limitations": [
            "Parametric planning estimate based on footprint geometry and OSM/reference tags — NOT a structural engineering or certified insurance appraisal.",
            "Actual rebuild budgets and timelines depend on soil testing, contractor capacity, and material supply.",
        ],
    }
