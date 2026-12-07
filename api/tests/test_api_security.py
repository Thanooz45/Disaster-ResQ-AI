"""API authorization, upload security, concurrency, and idempotency tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers


def test_role_matrix_blocks_unauthorized_actions(test_env) -> None:
    client = test_env["client"]
    viewer_h = auth_headers(client, "viewer")
    analyst_h = auth_headers(client, "analyst")
    coord_h = auth_headers(client, "coordinator")

    # Unauthenticated blocked
    assert client.get("/api/v1/events").status_code == 401

    # Viewer cannot create event
    res = client.post(
        "/api/v1/events",
        headers=viewer_h,
        json={
            "name": "Unauthorized Event",
            "hazard_type": "flood",
            "status": "active",
            "area_of_interest": {"type": "Polygon", "coordinates": [[[77.58, 12.96], [77.60, 12.96], [77.60, 12.98], [77.58, 12.98], [77.58, 12.96]]]},
            "started_at": "2026-12-06T04:00:00Z",
        },
    )
    assert res.status_code == 403

    # Viewer/analyst cannot see restricted team contact_ref
    teams_viewer = client.get("/api/v1/teams", headers=viewer_h).json()["items"]
    assert all(t["contact_ref"] == "[RESTRICTED]" for t in teams_viewer)

    # Coordinator CAN see team contact_ref, CANNOT approve alerts
    teams_coord = client.get("/api/v1/teams", headers=coord_h).json()["items"]
    assert any(t["contact_ref"] != "[RESTRICTED]" for t in teams_coord)

    events = client.get("/api/v1/events", headers=coord_h).json()["items"]
    event_id = events[0]["id"]
    alerts = client.get(f"/api/v1/events/{event_id}/alerts", headers=coord_h).json()["items"]
    alert_id = alerts[0]["id"]
    assert client.post(f"/api/v1/alerts/{alert_id}/approve", headers=coord_h, json={}).status_code == 403
    assert client.post(f"/api/v1/alerts/{alert_id}/approve", headers=analyst_h, json={}).status_code == 403


def test_upload_security_rejects_bad_extensions_and_spoofed_magic_bytes(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")
    event_id = client.get("/api/v1/events", headers=analyst_h).json()["items"][0]["id"]

    # Executable rejected
    res_exe = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert res_exe.status_code == 422
    assert res_exe.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Spoofed PNG magic bytes rejected
    res_bad_png = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("fake.png", b"NOT_A_PNG_HEADER", "image/png")},
    )
    assert res_bad_png.status_code == 422
    assert res_bad_png.json()["error"]["code"] == "INVALID_IMAGE_SIGNATURE"

    # Valid GeoJSON accepted with SHA-256 and private storage ref
    geojson_bytes = b'{"type":"Polygon","coordinates":[[[77.58,12.96],[77.60,12.96],[77.60,12.98],[77.58,12.98],[77.58,12.96]]]}'
    res_ok = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("../../evil_path.geojson", geojson_bytes, "application/geo+json")},
    )
    assert res_ok.status_code == 201
    body = res_ok.json()
    assert body["filename"] == "evil_path.geojson"
    assert len(body["sha256"]) == 64
    assert body["storage_ref"].startswith("private://")


def test_integration_contract_duplicate_route_dedup_and_provider_status(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    assert "/api/v1/events/{event_id}/assistant" in openapi.json()["paths"]

    event_id = client.get("/api/v1/events", headers=analyst_h).json()["items"][0]["id"]
    payload = b'{"type":"Polygon","coordinates":[[[77.58,12.96],[77.60,12.96],[77.60,12.98],[77.58,12.98],[77.58,12.96]]]}'
    first = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("duplicate.geojson", payload, "application/geo+json")},
    )
    second = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("duplicate.geojson", payload, "application/geo+json")},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]

    providers = client.get("/api/v1/providers/status", headers=analyst_h)
    assert providers.status_code == 200
    names = {item["name"] for item in providers.json()["items"]}
    assert {"weather", "routing", "imagery", "alerts"} == names

    map_catalog = client.get(f"/api/v1/events/{event_id}/map/layers", headers=analyst_h)
    assert map_catalog.status_code == 200
    assert {item["id"] for item in map_catalog.json()["items"]} >= {
        "satellite",
        "weather",
        "hazard",
        "resources",
        "roads",
        "terrain",
    }


def test_upgrade_scenario_aliases_and_multi_hazard(test_env) -> None:
    client = test_env["client"]
    officer_h = auth_headers(client, "disaster_management_officer")

    created = client.post(
        "/api/v1/scenarios",
        headers=officer_h,
        json={
            "name": "Cyclone Panel Scenario",
            "hazard_type": "cyclone",
            "status": "draft",
            "area_of_interest": {
                "type": "Polygon",
                "coordinates": [[[80.0, 13.0], [80.1, 13.0], [80.1, 13.1], [80.0, 13.1], [80.0, 13.0]]],
            },
            "started_at": "2026-12-07T04:00:00Z",
            "data_mode": "demo",
        },
    )
    assert created.status_code == 201
    scenario = created.json()
    assert scenario["hazard_type"] == "cyclone"
    assert scenario["data_mode"] == "demo"

    cloned = client.post(
        f"/api/v1/scenarios/{scenario['id']}/clone",
        headers=officer_h,
    )
    assert cloned.status_code == 201
    clone = cloned.json()
    assert clone["status"] == "draft"
    assert "(Clone)" in clone["name"]

    reset = client.post(
        f"/api/v1/scenarios/{clone['id']}/reset",
        headers=officer_h,
    )
    assert reset.status_code == 200
    assert reset.json()["status"] == "active"
    assert reset.json()["freshness"] == "current"

    advanced = client.post(
        f"/api/v1/scenarios/{clone['id']}/advance",
        headers=officer_h,
        json={"status": "contained", "clock_minutes": 120},
    )
    assert advanced.status_code == 200
    assert advanced.json()["status"] == "contained"


def test_event_optimistic_concurrency_and_alert_idempotency(test_env) -> None:
    client = test_env["client"]
    coord_h = auth_headers(client, "coordinator")
    approver_h = auth_headers(client, "approver")

    event = client.get("/api/v1/events", headers=coord_h).json()["items"][0]
    event_id = event["id"]

    # Stale version rejected with 409
    patch_bad = client.patch(
        f"/api/v1/events/{event_id}",
        headers=coord_h,
        json={"description": "Stale edit", "version": 99},
    )
    assert patch_bad.status_code == 409

    # Valid version increments
    patch_ok = client.patch(
        f"/api/v1/events/{event_id}",
        headers=coord_h,
        json={"description": "Updated description", "version": event["version"]},
    )
    assert patch_ok.status_code == 200
    assert patch_ok.json()["version"] == event["version"] + 1

    # Alert approval + send idempotency
    draft = client.post(
        f"/api/v1/events/{event_id}/alerts",
        headers=coord_h,
        json={
            "audience": "Demo Ward",
            "channel": "mock_outbox",
            "language": "en",
            "title": "Test Alert",
            "body": "Test alert body grounded in reviewed facts.",
            "source_facts": ["Fact 1"],
            "data_mode": "demo",
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat(),
        },
    ).json()

    # Cannot send unapproved draft
    unapproved = client.post(
        f"/api/v1/alerts/{draft['id']}/send",
        headers=approver_h,
        json={"idempotency_key": "key-1", "confirm_send": True, "confirmation_phrase": "CONFIRM SEND"},
    )
    assert unapproved.status_code == 409

    assert client.post(f"/api/v1/alerts/{draft['id']}/approve", headers=approver_h, json={}).status_code == 200

    # Missing confirmation phrase rejected
    no_confirm = client.post(
        f"/api/v1/alerts/{draft['id']}/send",
        headers=approver_h,
        json={"idempotency_key": "key-1", "confirm_send": True, "confirmation_phrase": "NOPE"},
    )
    assert no_confirm.status_code == 422

    # First send records 1 delivery; retry with same key is idempotent (still 1 delivery)
    s1 = client.post(
        f"/api/v1/alerts/{draft['id']}/send",
        headers=approver_h,
        json={"idempotency_key": "idem-key-1", "confirm_send": True, "confirmation_phrase": "CONFIRM SEND"},
    )
    assert s1.status_code == 200
    assert len(s1.json()["deliveries"]) == 1

    s2 = client.post(
        f"/api/v1/alerts/{draft['id']}/send",
        headers=approver_h,
        json={"idempotency_key": "idem-key-1", "confirm_send": True, "confirmation_phrase": "CONFIRM SEND"},
    )
    assert s2.status_code == 200
    assert len(s2.json()["deliveries"]) == 1
