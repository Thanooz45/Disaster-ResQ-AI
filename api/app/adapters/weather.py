"""Weather/external feed adapter interface with Open-Meteo support and safe fallback."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from app.core.provenance import compute_freshness, utc_now


@dataclass
class WeatherObservationResult:
    status: str  # unavailable | ok | error
    provider: str
    payload: Optional[Dict[str, Any]]
    error: Optional[str] = None


def fetch_weather_summary(
    provider: str,
    *,
    latitude: float = 12.97,
    longitude: float = 77.60,
    timeout_seconds: float = 5.0,
) -> WeatherObservationResult:
    """Fetch weather context for event coordinates without fabricating unavailable telemetry."""
    norm = (provider or "none").strip().lower()
    if norm in {"none", "disabled", ""}:
        return WeatherObservationResult(
            status="unavailable",
            provider="none",
            payload=None,
            error="Weather provider is not configured (WEATHER_PROVIDER=none).",
        )

    if norm == "demo":
        now = utc_now()
        return WeatherObservationResult(
            status="ok",
            provider="demo",
            payload={
                "data_mode": "demo",
                "source_name": "Synthetic Weather Fixture",
                "observed_at": now.isoformat(),
                "freshness": "current",
                "latitude": latitude,
                "longitude": longitude,
                "precipitation_mm": 14.2,
                "rain_mm": 14.2,
                "precipitation_24h_forecast_mm": 118.0,
                "temperature_c": 24.5,
                "wind_speed_kmh": 28.0,
                "limitations": ["Synthetic demonstration fixture; not live meteorological telemetry."],
            },
        )

    if norm == "open_meteo":
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": round(latitude, 4),
            "longitude": round(longitude, 4),
            "current": "temperature_2m,precipitation,rain,wind_speed_10m",
            "daily": "precipitation_sum",
            "forecast_days": 2,
            "timezone": "UTC",
        }
        try:
            resp = httpx.get(url, params=params, timeout=timeout_seconds)
            resp.raise_for_status()
            data = resp.json()
            current = data.get("current")
            daily = data.get("daily", {})
            if not isinstance(current, dict) or "time" not in current:
                return WeatherObservationResult(
                    status="error",
                    provider="open_meteo",
                    payload=None,
                    error="Malformed response from Open-Meteo API.",
                )
            daily_precip = daily.get("precipitation_sum") or []
            forecast_24h = float(daily_precip[0]) if len(daily_precip) > 0 and daily_precip[0] is not None else None
            obs_time_raw = str(current.get("time"))
            obs_iso = obs_time_raw if obs_time_raw.endswith("Z") else f"{obs_time_raw}:00Z" if len(obs_time_raw) == 16 else obs_time_raw
            from datetime import datetime

            try:
                obs_dt = datetime.fromisoformat(obs_iso.replace("Z", "+00:00"))
                freshness = compute_freshness(obs_dt, stale_after_minutes=120)
            except ValueError:
                freshness = "unknown"

            return WeatherObservationResult(
                status="ok",
                provider="open_meteo",
                payload={
                    "data_mode": "external",
                    "source_name": "Open-Meteo Forecast API",
                    "observed_at": obs_iso,
                    "freshness": freshness,
                    "latitude": data.get("latitude", latitude),
                    "longitude": data.get("longitude", longitude),
                    "precipitation_mm": current.get("precipitation"),
                    "rain_mm": current.get("rain"),
                    "precipitation_24h_forecast_mm": forecast_24h,
                    "temperature_c": current.get("temperature_2m"),
                    "wind_speed_kmh": current.get("wind_speed_10m"),
                    "limitations": [
                        "Modelled/gridded meteorological feed (Open-Meteo); verify against local river gauges."
                    ],
                },
            )
        except httpx.TimeoutException:
            return WeatherObservationResult(
                status="unavailable",
                provider="open_meteo",
                payload=None,
                error="Open-Meteo request timed out.",
            )
        except Exception as exc:
            return WeatherObservationResult(
                status="unavailable",
                provider="open_meteo",
                payload=None,
                error=f"Open-Meteo request failed ({type(exc).__name__}).",
            )

    return WeatherObservationResult(
        status="unavailable",
        provider=norm,
        payload=None,
        error=f"External weather provider '{norm}' requires explicit endpoint/credentials.",
    )
