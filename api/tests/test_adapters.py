"""Adapter contract tests for ML segmentation, routing, weather, and notifications."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.adapters.notifications import get_notification_adapter
from app.adapters.routing import recommend_route
from app.adapters.weather import fetch_weather_summary
from app.core.errors import AppError
from app.ml.damage import DAMAGE_CLASSES, run_damage_detection, verify_damage_manifest
from app.ml.segmentation import run_flood_segmentation


def test_segmentation_honestly_unavailable_without_weights() -> None:
    aoi = {"type": "Polygon", "coordinates": [[[77.58, 12.96], [77.60, 12.96], [77.60, 12.98], [77.58, 12.98], [77.58, 12.96]]]}
    res_unavail = run_flood_segmentation(event_aoi=aoi, evidence_ids=[], model_path=None, allow_demo_fallback=False)
    assert res_unavail.status == "unavailable"
    assert res_unavail.capability == "not_configured"
    assert res_unavail.areas == []

    res_demo = run_flood_segmentation(event_aoi=aoi, evidence_ids=["e1"], model_path=None, allow_demo_fallback=True)
    assert res_demo.status == "succeeded"
    assert res_demo.capability == "demo"
    assert len(res_demo.areas) == 1
    assert res_demo.areas[0]["confidence"] is None


def test_routing_adapter_unavailable_and_closure_bypass() -> None:
    unavail = recommend_route(
        routing_provider="none",
        origin_lonlat=(77.57, 12.98),
        dest_lonlat=(77.59, 12.96),
        road_layers=[],
        closure_observations=[],
    )
    assert unavail.status == "unavailable"
    assert unavail.geometry is None

    roads = [
        SimpleNamespace(
            name="Direct R1",
            geometry={"type": "LineString", "coordinates": [[77.57, 12.985], [77.585, 12.975], [77.585, 12.962]]},
            properties={"speed_kmh": 35},
        ),
        SimpleNamespace(
            name="Bypass R2",
            geometry={"type": "LineString", "coordinates": [[77.57, 12.985], [77.605, 12.985], [77.585, 12.962]]},
            properties={"speed_kmh": 30},
        ),
    ]
    closure = SimpleNamespace(
        id="obs1",
        geometry={"type": "Point", "coordinates": [77.585, 12.975]},
        observed_at=datetime.now(timezone.utc),
        notes="R1 flooded",
        source_name="field",
    )
    routed = recommend_route(
        routing_provider="road_graph",
        origin_lonlat=(77.57, 12.985),
        dest_lonlat=(77.585, 12.962),
        road_layers=roads,
        closure_observations=[closure],
    )
    assert routed.status == "pending_verification"
    assert routed.geometry is not None
    assert len(routed.closures_used) == 1
    assert any("never certifies any route as safe" in c for c in routed.caveats)


def test_osrm_street_routing_detour_and_offline_fallback(monkeypatch) -> None:
    roads = [
        SimpleNamespace(
            name="Fallback Corridor",
            geometry={"type": "LineString", "coordinates": [[77.57, 12.985], [77.59, 12.97], [77.585, 12.962]]},
            properties={"speed_kmh": 30},
        ),
    ]
    closure = SimpleNamespace(
        id="obs-block",
        geometry={"type": "Point", "coordinates": [77.575, 12.980]},
        observed_at=datetime.now(timezone.utc),
        notes="Bridge submerged",
        source_name="field",
    )

    # 1. Mock OSRM returning a primary route through the closure and a clear alternate street route
    class _OsrmResp:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "code": "Ok",
                "routes": [
                    {
                        "distance": 2400.0,
                        "duration": 360.0,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[77.570, 12.985], [77.575, 12.980], [77.585, 12.962]],
                        },
                        "legs": [{"steps": [{"name": "Sampige Road", "distance": 1200, "duration": 180, "maneuver": {"type": "depart", "modifier": "south"}}]}],
                    },
                    {
                        "distance": 3100.0,
                        "duration": 420.0,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[77.570, 12.985], [77.595, 12.985], [77.595, 12.962], [77.585, 12.962]],
                        },
                        "legs": [
                            {
                                "steps": [
                                    {"name": "Sankey Road", "distance": 1500, "duration": 200, "maneuver": {"type": "depart", "modifier": "east"}},
                                    {"name": "Kasturba Road", "distance": 1600, "duration": 220, "maneuver": {"type": "turn", "modifier": "right"}},
                                ]
                            }
                        ],
                    },
                ],
            }

    monkeypatch.setattr("app.adapters.routing.httpx.get", lambda *a, **kw: _OsrmResp())
    street_route = recommend_route(
        routing_provider="osrm_street",
        origin_lonlat=(77.570, 12.985),
        dest_lonlat=(77.585, 12.962),
        road_layers=roads,
        closure_observations=[closure],
    )
    assert street_route.provider == "osrm_openstreetmap_streets"
    assert street_route.rerouted is True
    assert street_route.blocked_geometry is not None
    assert any("Sankey Road" in s for s in street_route.steps)
    assert any("Roadblock ahead" in s for s in street_route.steps)

    # 2. OSRM network failure cleanly falls back to NetworkX road graph without crashing
    import httpx

    monkeypatch.setattr("app.adapters.routing.httpx.get", lambda *a, **kw: (_ for _ in ()).throw(httpx.ConnectError("offline")))
    fallback_route = recommend_route(
        routing_provider="osrm_street",
        origin_lonlat=(77.570, 12.985),
        dest_lonlat=(77.585, 12.962),
        road_layers=roads,
        closure_observations=[],
    )
    assert fallback_route.provider == "networkx_road_graph"
    assert fallback_route.status == "pending_verification"


def test_disabled_notification_adapter_raises_409() -> None:
    adapter = get_notification_adapter("disabled")
    with pytest.raises(AppError) as exc:
        adapter.send(audience="All", channel="sms", title="T", body="B", idempotency_key="k1")
    assert exc.value.status_code == 409
    assert exc.value.code == "PROVIDER_DISABLED"


def test_weather_adapter_safe_unavailable_and_open_meteo(monkeypatch) -> None:
    res = fetch_weather_summary("none")
    assert res.status == "unavailable"
    assert res.payload is None

    demo_res = fetch_weather_summary("demo")
    assert demo_res.status == "ok"
    assert demo_res.payload["data_mode"] == "demo"

    # Mock Open-Meteo success
    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "latitude": 12.97,
                "longitude": 77.6,
                "current": {
                    "time": "2026-12-06T07:00",
                    "temperature_2m": 25.1,
                    "precipitation": 2.4,
                    "rain": 2.4,
                    "wind_speed_10m": 14.0,
                },
                "daily": {"precipitation_sum": [18.5, 4.0]},
            }

    monkeypatch.setattr("app.adapters.weather.httpx.get", lambda *a, **kw: _FakeResp())
    wx = fetch_weather_summary("open_meteo", latitude=12.97, longitude=77.6)
    assert wx.status == "ok"
    assert wx.payload["data_mode"] == "external"
    assert wx.payload["precipitation_24h_forecast_mm"] == 18.5

    # Mock Open-Meteo timeout degrades safely
    import httpx

    def _raise_timeout(*a, **kw):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("app.adapters.weather.httpx.get", _raise_timeout)
    wx_timeout = fetch_weather_summary("open_meteo")
    assert wx_timeout.status == "unavailable"
    assert wx_timeout.payload is None


def test_damage_detection_honestly_unavailable_without_weights() -> None:
    aoi = {"type": "Polygon", "coordinates": [[[77.58, 12.96], [77.60, 12.96], [77.60, 12.98], [77.58, 12.98], [77.58, 12.96]]]}
    unavail = run_damage_detection(event_aoi=aoi, evidence_ids=[], model_path=None, allow_demo_fallback=False)
    assert unavail.status == "unavailable"
    assert unavail.capability == "not_configured"
    assert unavail.observations == []

    demo = run_damage_detection(event_aoi=aoi, evidence_ids=["e1"], model_path=None, allow_demo_fallback=True)
    assert demo.status == "succeeded"
    assert demo.capability == "demo"
    assert len(demo.observations) == 1
    assert demo.observations[0]["confidence"] is None


def test_damage_model_requires_labelled_held_out_manifest_and_image_pair(tmp_path) -> None:
    import hashlib
    import json

    model_path = tmp_path / "damage_model.pt"
    model_bytes = b"trusted-test-artifact"
    model_path.write_bytes(model_bytes)
    manifest_path = tmp_path / "damage_model.pt.manifest.json"
    manifest = {
        "version": "xbd-test-v1",
        "task": "xbd_building_damage_instance_segmentation",
        "format": "torchscript",
        "sha256": hashlib.sha256(model_bytes).hexdigest(),
        "labels": list(DAMAGE_CLASSES.values()),
        "input": {
            "bands": ["R", "G", "B"],
            "pair_order": ["pre", "post"],
            "normalization": "uint8_0_1",
        },
        "output": {"type": "instance_masks", "score_threshold": 0.5, "mask_threshold": 0.5},
        "evaluation": {
            "dataset": "xBD",
            "split": "test",
            "labelled": True,
            "sample_count": 1,
            "metrics": {
                "macro_f1": 0.5,
                "no-damage": 0.5,
                "minor-damage": 0.5,
                "major-damage": 0.5,
                "destroyed": 0.5,
            },
        },
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    assert verify_damage_manifest(str(model_path)) is not None
    result = run_damage_detection(
        event_aoi={"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]},
        evidence_ids=[],
        model_path=str(model_path),
        allow_demo_fallback=False,
    )
    assert result.status == "unavailable"
    assert "pre-event and post-event GeoTIFF pair" in result.message

    manifest["evaluation"]["labelled"] = False
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert verify_damage_manifest(str(model_path)) is None
