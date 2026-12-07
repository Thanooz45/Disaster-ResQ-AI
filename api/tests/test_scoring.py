"""Deterministic priority scoring and renormalization unit tests."""

from __future__ import annotations

from app.services.scoring import compute_priority_score, rank_priority_items


def test_full_known_components_deterministic() -> None:
    res = compute_priority_score(
        population_score=90.0,
        severity_score=80.0,
        facility_score=70.0,
        access_isolation_score=60.0,
    )
    # 0.35*90 + 0.30*80 + 0.20*70 + 0.15*60 = 31.5 + 24 + 14 + 9 = 78.5
    assert res["status"] == "scored"
    assert res["score"] == 78.5
    assert res["coverage"] == 1.0


def test_missing_component_renormalizes_weights() -> None:
    res = compute_priority_score(
        population_score=90.0,
        severity_score=80.0,
        facility_score=None,
        access_isolation_score=70.0,
    )
    # Known weight = 0.35 + 0.30 + 0.15 = 0.80
    # Weighted sum = (0.35*90 + 0.30*80 + 0.15*70) / 0.80 = (31.5 + 24 + 10.5)/0.80 = 66.0/0.80 = 82.5
    assert res["status"] == "scored"
    assert res["coverage"] == 0.8
    assert res["score"] == 82.5
    assert res["components"]["critical_facilities"]["known"] is False
    assert res["components"]["critical_facilities"]["score"] is None


def test_zero_known_components_yields_unscored() -> None:
    res = compute_priority_score(
        population_score=None,
        severity_score=None,
        facility_score=None,
        access_isolation_score=None,
    )
    assert res["status"] == "unscored"
    assert res["score"] is None
    assert res["coverage"] == 0.0


def test_ranking_places_unscored_at_end_with_null_rank() -> None:
    items = [
        {"area_id": "a3", "status": "unscored", "score": None},
        {"area_id": "a1", "status": "scored", "score": 65.0},
        {"area_id": "a2", "status": "scored", "score": 88.0},
    ]
    ranked = rank_priority_items(items)
    assert [i["area_id"] for i in ranked] == ["a2", "a1", "a3"]
    assert ranked[0]["rank"] == 1
    assert ranked[1]["rank"] == 2
    assert ranked[2]["rank"] is None
