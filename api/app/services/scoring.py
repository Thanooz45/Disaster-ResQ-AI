"""Deterministic, explainable priority scoring with weight renormalization and unscored handling."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

PRIORITY_WEIGHTS: Dict[str, float] = {
    "population_exposure": 0.35,
    "severity": 0.30,
    "critical_facilities": 0.20,
    "access_isolation": 0.15,
}

METHOD_VERSION = "priority-v1"


def normalize_population_score(population_estimate: Optional[int]) -> Optional[float]:
    """Map exposed population estimate (0..25,000+) onto 0..100; preserve None as unknown."""
    if population_estimate is None:
        return None
    if population_estimate <= 0:
        return 0.0
    return round(min(100.0, (population_estimate / 10_000.0) * 100.0), 2)


def normalize_facility_score(facility_counts: Optional[Dict[str, int]]) -> Optional[float]:
    """Map exposed critical facility counts onto 0..100; preserve None as unknown."""
    if facility_counts is None:
        return None
    total = sum(max(0, int(v)) for v in facility_counts.values())
    if total == 0:
        return 0.0
    return round(min(100.0, total * 35.0), 2)


def compute_priority_score(
    *,
    population_score: Optional[float],
    severity_score: Optional[float],
    facility_score: Optional[float],
    access_isolation_score: Optional[float],
) -> Dict[str, Any]:
    """Compute explainable priority score over known components.

    - Unknown components remain None (`known: false`) and are NOT converted to zero.
    - Known component weights are renormalized so they sum to 1.0.
    - If zero components are known, status is explicitly 'unscored' with score=None.
    """
    raw_values: Dict[str, Optional[float]] = {
        "population_exposure": population_score,
        "severity": severity_score,
        "critical_facilities": facility_score,
        "access_isolation": access_isolation_score,
    }

    known_weight_sum = 0.0
    components_out: Dict[str, Dict[str, Any]] = {}
    limitations: List[str] = []

    for name, base_weight in PRIORITY_WEIGHTS.items():
        val = raw_values[name]
        is_known = val is not None
        if is_known:
            clamped = round(max(0.0, min(100.0, float(val))), 2)
            known_weight_sum += base_weight
            components_out[name] = {
                "score": clamped,
                "weight": base_weight,
                "known": True,
            }
        else:
            components_out[name] = {
                "score": None,
                "weight": base_weight,
                "known": False,
            }
            limitations.append(f"Component '{name}' unavailable; excluded rather than zeroed.")

    coverage = round(known_weight_sum, 4)

    if known_weight_sum <= 0.0:
        return {
            "status": "unscored",
            "score": None,
            "coverage": 0.0,
            "method_version": METHOD_VERSION,
            "components": components_out,
            "limitations": limitations + ["No known priority components available; area marked unscored."],
        }

    weighted_sum = 0.0
    for name, comp in components_out.items():
        if comp["known"]:
            effective_weight = comp["weight"] / known_weight_sum
            comp["effective_weight"] = round(effective_weight, 4)
            weighted_sum += float(comp["score"]) * effective_weight
        else:
            comp["effective_weight"] = 0.0

    if coverage < 1.0:
        limitations.append("Known component weights were renormalized to account for missing dimensions.")

    return {
        "status": "scored",
        "score": round(weighted_sum, 2),
        "coverage": coverage,
        "method_version": METHOD_VERSION,
        "components": components_out,
        "limitations": limitations,
    }


def rank_priority_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign deterministic 1-based ranks to scored items; leave unscored items with rank=None."""
    scored: List[Tuple[float, str, Dict[str, Any]]] = []
    unscored: List[Dict[str, Any]] = []
    for item in items:
        if item["status"] == "scored" and item["score"] is not None:
            scored.append((-float(item["score"]), str(item["area_id"]), item))
        else:
            item["rank"] = None
            unscored.append(item)
    scored.sort(key=lambda tup: (tup[0], tup[1]))
    for idx, (_, _, item) in enumerate(scored, start=1):
        item["rank"] = idx
    return [t[2] for t in scored] + unscored
