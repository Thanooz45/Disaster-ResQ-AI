"""M0 tests for health, readiness, capabilities, and error envelope."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_endpoint() -> None:
    app = create_app(Settings())
    client = TestClient(app)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["data_mode_default"] == "demo"
    assert "X-Request-ID" in response.headers

    root_response = client.get("/health")
    assert root_response.status_code == 200
    assert root_response.json()["status"] == "ok"


def test_ready_endpoint_healthy(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.health.check_db_readiness",
        lambda: {"database": "ok", "dialect": "postgresql", "postgis": "ok", "postgis_version": "3.4 USE_GEOS=1"},
    )
    app = create_app(Settings())
    client = TestClient(app)

    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["postgis"] == "ok"

    # SQLite local dev mode also reports ready while clearly marking PostGIS N/A
    monkeypatch.setattr(
        "app.api.v1.health.check_db_readiness",
        lambda: {"database": "ok", "dialect": "sqlite", "postgis": "not_applicable_sqlite", "postgis_version": None},
    )
    sqlite_res = client.get("/api/v1/ready")
    assert sqlite_res.status_code == 200
    assert sqlite_res.json()["status"] == "ready"


def test_ready_endpoint_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.v1.health.check_db_readiness",
        lambda: {"database": "unavailable", "postgis": "unavailable", "error": "OperationalError"},
    )
    app = create_app(Settings())
    client = TestClient(app)

    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "unavailable"
    assert "password" not in response.text.lower()


def test_capabilities_default_honest_states() -> None:
    demo_app = create_app(Settings(data_mode_default="demo", routing_provider="none", alert_provider="mock"))
    demo_client = TestClient(demo_app)
    demo_body = demo_client.get("/api/v1/capabilities").json()
    assert demo_body["flood_segmentation"]["state"] == "demo"
    assert demo_body["damage_detection"]["state"] == "not_configured"
    assert demo_body["risk_prediction"]["state"] == "baseline"
    assert demo_body["optimisation"]["state"] == "available"
    assert demo_body["routing"]["state"] == "not_configured"
    assert demo_body["alert_delivery"]["state"] == "mock_only"

    op_app = create_app(Settings(data_mode_default="operational", routing_provider="none", alert_provider="disabled"))
    op_client = TestClient(op_app)
    op_body = op_client.get("/api/v1/capabilities").json()
    assert op_body["flood_segmentation"]["state"] == "not_configured"
    assert op_body["alert_delivery"]["state"] == "not_configured"


def test_standard_error_envelope_and_request_id() -> None:
    app = create_app(Settings())
    client = TestClient(app)

    response = client.get("/api/v1/nonexistent", headers={"X-Request-ID": "req-m0-check"})
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "HTTP_404"
    assert body["error"]["request_id"] == "req-m0-check"
