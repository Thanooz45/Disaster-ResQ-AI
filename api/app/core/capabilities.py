"""Honest capability reporting derived strictly from runtime configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import Settings
from app.ml.damage import check_damage_capability


def _model_path_configured(path_value: Optional[str]) -> bool:
    if not path_value or not path_value.strip():
        return False
    return Path(path_value.strip()).exists()


def build_capabilities(settings: Settings) -> Dict[str, Any]:
    """Return current system capabilities without fabricating unconfigured models/providers."""
    flood_ready = _model_path_configured(settings.flood_model_path)
    risk_ready = _model_path_configured(settings.risk_model_path)

    routing_prov = (settings.routing_provider or "none").strip().lower()
    routing_configured = routing_prov not in {"none", "disabled", ""}

    alert_provider = (settings.alert_provider or "mock").strip().lower()
    if alert_provider == "mock":
        alert_state = "mock_only"
        alert_note = "Mock outbox only; external sends disabled."
    elif alert_provider in {"none", "disabled", ""}:
        alert_state = "not_configured"
        alert_note = "Alert delivery disabled."
    else:
        alert_state = "configured"
        alert_note = "External provider configured; explicit human approval and send confirmation required."

    return {
        "flood_segmentation": {
            "state": "demo" if settings.data_mode_default == "demo" and not flood_ready else ("available" if flood_ready else "not_configured"),
            "model_version": None if not flood_ready else "unet-configured",
            "note": (
                "No trained U-Net weights configured; synthetic demo fixture available for demo scenarios."
                if not flood_ready
                else "Flood segmentation model artifact configured."
            ),
        },
        "damage_detection": check_damage_capability(settings.damage_model_path),
        "risk_prediction": {
            "state": "available" if risk_ready else "baseline",
            "model_version": "risk-baseline-v1" if not risk_ready else "ml-configured",
            "note": (
                "Deterministic weighted heuristic baseline; XGBoost/LSTM disabled without temporal evaluation."
                if not risk_ready
                else "Evaluated risk model configured."
            ),
        },
        "optimisation": {
            "state": "available",
            "solver": "ortools",
            "mode": settings.data_mode_default,
            "note": "OR-Tools CBC solver with deterministic greedy baseline fallback.",
        },
        "routing": {
            "state": "available" if routing_configured else "not_configured",
            "provider": routing_prov if routing_configured else None,
            "note": (
                "Road-graph suggestions via NetworkX; human verification required (never claims route safety)."
                if routing_configured
                else "No routing provider configured."
            ),
        },
        "alert_delivery": {
            "state": alert_state,
            "provider": alert_provider,
            "note": alert_note,
        },
        "weather_feed": {
            "state": (
                "available"
                if settings.weather_provider == "open_meteo"
                else ("demo" if settings.weather_provider == "demo" else "not_configured")
            ),
            "provider": settings.weather_provider if settings.weather_provider != "none" else None,
            "note": (
                "Open-Meteo public forecast/current conditions adapter configured."
                if settings.weather_provider == "open_meteo"
                else "External weather feed disabled unless configured."
            ),
        },
        "narrative_assistant": {
            "state": "available" if (settings.llm_provider in {"openai", "gemini"} and settings.llm_api_key) else "baseline",
            "provider": settings.llm_provider if settings.llm_provider != "none" else "deterministic_grounded",
            "note": "Grounded multi-step assistant using saved DB facts with deterministic fallback.",
        },
    }
