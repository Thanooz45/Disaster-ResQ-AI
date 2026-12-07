"""Baseline deterministic flood risk estimator (XGBoost/LSTM slot remains gated)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.core.provenance import compute_freshness, utc_now

BASELINE_VERSION = "risk-baseline-v1"


def compute_baseline_risk(
    *,
    area_name: str,
    area_geometry: Dict[str, Any],
    severity_level: Optional[float],
    access_isolation_score: Optional[float],
    latest_water_level_m: Optional[float],
    observed_at: Optional[datetime],
    data_mode: str,
    horizon_hours: int = 24,
) -> Dict[str, Any]:
    """Compute a transparent, time-bounded baseline risk estimate without ML fabrication."""
    now = utc_now()
    freshness = compute_freshness(observed_at)
    factors: Dict[str, Any] = {}
    weights_used = 0.0
    score_acc = 0.0
    limitations: List[str] = [
        "Deterministic weighted heuristic baseline; not a calibrated probabilistic ML forecast (XGBoost/LSTM not configured)."
    ]

    if severity_level is not None:
        factors["severity_level"] = severity_level
        score_acc += 0.45 * max(0.0, min(100.0, severity_level))
        weights_used += 0.45
    if access_isolation_score is not None:
        factors["access_isolation"] = access_isolation_score
        score_acc += 0.25 * max(0.0, min(100.0, access_isolation_score))
        weights_used += 0.25
    if latest_water_level_m is not None:
        water_score = min(100.0, max(0.0, (latest_water_level_m / 3.0) * 100.0))
        factors["observed_water_level_m"] = latest_water_level_m
        score_acc += 0.30 * water_score
        weights_used += 0.30
    else:
        limitations.append("No water-level gauge observation available for this estimate.")

    if weights_used <= 0.0:
        final_score: Optional[float] = None
        category = "unknown"
        limitations.append("Insufficient inputs to calculate baseline risk score.")
    else:
        final_score = round(score_acc / weights_used, 2)
        if final_score >= 75.0:
            category = "critical"
        elif final_score >= 50.0:
            category = "high"
        elif final_score >= 25.0:
            category = "moderate"
        else:
            category = "low"

    return {
        "area_name": area_name,
        "geometry": area_geometry,
        "score": final_score,
        "category": category,
        "horizon_start": now,
        "horizon_end": now + timedelta(hours=horizon_hours),
        "factors": factors,
        "model_version": BASELINE_VERSION,
        "input_freshness_summary": {
            "observed_at": observed_at.isoformat() if observed_at else None,
            "freshness": freshness,
        },
        "limitations": limitations,
        "data_mode": data_mode,
        "source_name": "risk_baseline_engine",
        "observed_at": observed_at,
        "freshness": freshness,
    }
