"""Additional coverage tests: Alembic up/down, password auth, inventory concurrency, review reject, Phase 2 CRUD."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import Settings
from app.db.seed import DEMO_PASSWORD
from app.main import create_app
from fastapi.testclient import TestClient
from tests.conftest import auth_headers


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_roundtrip.db"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    # Clear cached settings so alembic/env.py picks up temporary DATABASE_URL
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "app/db/migrations"))
        cfg.set_main_option("sqlalchemy.url", db_url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()


def test_password_login_and_disabled_demo_auth(test_env) -> None:
    client = test_env["client"]

    # Password login succeeds with seeded demo user
    ok = client.post("/api/v1/auth/session", json={"email": "coordinator@demo.local", "password": DEMO_PASSWORD})
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.delete("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # Wrong password rejected
    bad = client.post("/api/v1/auth/session", json={"email": "coordinator@demo.local", "password": "wrong"})
    assert bad.status_code == 401

    # Disabled demo auth blocks /auth/demo-session
    prod_app = create_app(Settings(app_env="production", enable_demo_auth=False, data_mode_default="operational"))
    prod_client = TestClient(prod_app)
    res_demo = prod_client.post("/api/v1/auth/demo-session", json={"role": "coordinator"})
    assert res_demo.status_code == 403
    assert res_demo.json()["error"]["code"] == "DEMO_AUTH_DISABLED"


def test_inventory_concurrency_bounds_and_phase2_crud(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")
    coord_h = auth_headers(client, "coordinator")
    approver_h = auth_headers(client, "approver")

    event_id = client.get("/api/v1/events", headers=coord_h).json()["items"][0]["id"]
    areas = client.get(f"/api/v1/events/{event_id}/affected-areas", headers=analyst_h).json()["items"]

    # Reject boundary without reason fails 422; with reason succeeds
    bad_rej = client.post(f"/api/v1/affected-areas/{areas[2]['id']}/review", headers=analyst_h, json={"action": "reject", "notes": ""})
    assert bad_rej.status_code == 422
    ok_rej = client.post(
        f"/api/v1/affected-areas/{areas[2]['id']}/review",
        headers=analyst_h,
        json={"action": "reject", "notes": "Outside confirmed flood line"},
    )
    assert ok_rej.status_code == 200
    assert ok_rej.json()["review_status"] == "rejected"

    # Inventory concurrency & reserved > quantity check
    inv = client.get("/api/v1/inventory", headers=coord_h).json()["items"][0]
    assert client.patch(f"/api/v1/inventory/{inv['id']}", headers=coord_h, json={"quantity": 100, "version": 999}).status_code == 409
    assert (
        client.patch(
            f"/api/v1/inventory/{inv['id']}",
            headers=coord_h,
            json={"quantity": 10, "reserved_quantity": 20, "version": inv["version"]},
        ).status_code
        == 422
    )
    ok_inv = client.patch(
        f"/api/v1/inventory/{inv['id']}",
        headers=coord_h,
        json={"unit_cost": 460.0, "version": inv["version"]},
    )
    assert ok_inv.status_code == 200
    assert ok_inv.json()["version"] == inv["version"] + 1

    # Add team, update location, create task, propose, decline with If-Match check, verify route, cancel alert
    new_team = client.post(
        "/api/v1/teams",
        headers=coord_h,
        json={
            "name": "Pump Unit Echo",
            "callsign": "PUMP-ECHO",
            "capabilities": ["dewatering"],
            "capacity": 4,
            "base_geometry": {"type": "Point", "coordinates": [77.58, 12.97]},
        },
    )
    assert new_team.status_code == 201
    team_id = new_team.json()["id"]
    assert (
        client.post(
            f"/api/v1/teams/{team_id}/location",
            headers=coord_h,
            json={"geometry": {"type": "Point", "coordinates": [77.581, 12.971]}},
        ).status_code
        == 201
    )

    new_task = client.post(
        f"/api/v1/events/{event_id}/tasks",
        headers=coord_h,
        json={
            "area_id": areas[0]["id"],
            "task_type": "dewatering",
            "title": "Dewater Lowland Underpass",
            "priority": 1,
            "required_capability": "dewatering",
            "required_people": 3,
        },
    )
    assert new_task.status_code == 201

    prop = client.post(
        f"/api/v1/events/{event_id}/assignment-proposals",
        headers=coord_h,
        json={"task_ids": [new_task.json()["id"]], "auto_select": True},
    )
    assert prop.status_code == 201
    assign = prop.json()["items"][0]

    # Wrong If-Match fails 409
    assert (
        client.post(
            f"/api/v1/team-assignments/{assign['id']}/decline",
            headers={**approver_h, "If-Match": "99"},
            json={"reason": "Stale version test"},
        ).status_code
        == 409
    )

    # Decline succeeds
    dec = client.post(
        f"/api/v1/team-assignments/{assign['id']}/decline",
        headers={**approver_h, "If-Match": str(assign["version"])},
        json={"reason": "Reassigning pump locally"},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "declined"

    # Route suggest & verify
    route = client.post(f"/api/v1/team-assignments/{assign['id']}/route", headers=coord_h)
    assert route.status_code == 201
    verified = client.post(
        f"/api/v1/routes/{route.json()['id']}/verify",
        headers=coord_h,
        json={"review_status": "verified", "notes": "Field scout confirmed bypass clear"},
    )
    assert verified.status_code == 200
    assert verified.json()["review_status"] == "verified"

    # Alert cancel
    alerts = client.get(f"/api/v1/events/{event_id}/alerts", headers=coord_h).json()["items"]
    cancelled = client.post(f"/api/v1/alerts/{alerts[0]['id']}/cancel", headers=coord_h, json={"reason": "Superseded"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Reference layer & observation creation
    ref = client.post(
        f"/api/v1/events/{event_id}/reference-layers",
        headers=analyst_h,
        json={
            "layer_type": "critical_facility",
            "name": "North Water Tank",
            "geometry": {"type": "Point", "coordinates": [77.59, 12.97]},
            "properties": {"category": "water_plant"},
            "data_mode": "uploaded",
            "source_name": "municipal_gis",
        },
    )
    assert ref.status_code == 201

    obs = client.post(
        f"/api/v1/events/{event_id}/observations",
        headers=analyst_h,
        json={
            "observation_type": "water_level",
            "geometry": {"type": "Point", "coordinates": [77.59, 12.96]},
            "value": 2.1,
            "unit": "m",
            "notes": "Gauge reading",
            "data_mode": "operational",
        },
    )
    assert obs.status_code == 201


def test_idmc_dataset_catalog_and_import(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")

    catalog = client.get("/api/v1/datasets/idmc-flood-events?q=Meghalaya", headers=analyst_h)
    assert catalog.status_code == 200
    items = catalog.json()["items"]
    assert len(items) >= 1
    target = items[0]

    imported = client.post(
        f"/api/v1/datasets/idmc-flood-events/{target['source_event_id']}/import",
        headers=analyst_h,
    )
    assert imported.status_code == 201
    ev = imported.json()
    assert ev["data_mode"] == "external"
    assert "IDMC" in ev["source_name"]
    assert len(ev["limitations"]) >= 1


def test_damage_job_review_and_weather_endpoint(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")
    event_id = client.get("/api/v1/events", headers=analyst_h).json()["items"][0]["id"]

    # Weather endpoint returns honest unavailable when WEATHER_PROVIDER=none
    wx = client.get(f"/api/v1/events/{event_id}/weather", headers=analyst_h)
    assert wx.status_code == 200
    assert wx.json()["status"] == "unavailable"

    # Damage job unavailable when no weights and demo fallback false
    dmg_unavail = client.post(
        f"/api/v1/events/{event_id}/analysis-jobs",
        headers=analyst_h,
        json={"job_type": "damage_detection", "evidence_asset_ids": [], "options": {"allow_demo_fallback": False}},
    )
    assert dmg_unavail.status_code == 202
    assert dmg_unavail.json()["status"] == "unavailable"

    # Damage demo job creates observation that analyst can accept
    dmg_demo = client.post(
        f"/api/v1/events/{event_id}/analysis-jobs",
        headers=analyst_h,
        json={"job_type": "damage_detection", "evidence_asset_ids": [], "options": {"allow_demo_fallback": True, "sync": True}},
    )
    assert dmg_demo.status_code == 202
    assert dmg_demo.json()["status"] == "succeeded"

    obs_list = client.get(f"/api/v1/events/{event_id}/damage-observations", headers=analyst_h).json()["items"]
    assert len(obs_list) == 1
    reviewed = client.post(
        f"/api/v1/damage-observations/{obs_list[0]['id']}/review",
        headers=analyst_h,
        json={"action": "accept", "notes": "Reviewed demo damage fixture"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_state"] == "accepted"


def test_custom_route_reroute_image_preview_damage_cost_and_assistant(test_env) -> None:
    client = test_env["client"]
    viewer_h = auth_headers(client, "viewer")
    analyst_h = auth_headers(client, "analyst")
    event_id = client.get("/api/v1/events", headers=viewer_h).json()["items"][0]["id"]

    # 1. Custom Start -> Dest directions detect roadblock on R1 and reroute via R2
    route_res = client.post(
        f"/api/v1/events/{event_id}/routes/custom",
        headers=viewer_h,
        json={"origin_lon": 77.570, "origin_lat": 12.985, "dest_lon": 77.585, "dest_lat": 12.962, "avoid_closures": True},
    )
    assert route_res.status_code == 200
    rb = route_res.json()
    assert rb["rerouted"] is True
    assert rb["blocked_geometry"] is not None
    assert len(rb["closures_used"]) >= 1
    assert any("Roadblock ahead" in s for s in rb["steps"])

    # 2. Upload PNG -> ANY authenticated user (even viewer) can tap to view content; unauthenticated gets 401
    valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    up = client.post(
        f"/api/v1/events/{event_id}/evidence",
        headers=analyst_h,
        files={"file": ("flood_photo.png", valid_png, "image/png")},
    )
    assert up.status_code == 201
    ev_id = up.json()["id"]
    assert client.get(f"/api/v1/evidence/{ev_id}/content").status_code == 401
    img_res = client.get(f"/api/v1/evidence/{ev_id}/content", headers=viewer_h)
    assert img_res.status_code == 200
    assert img_res.content == valid_png

    # 3. Public & private building/infrastructure damage cost estimate
    sample_buildings = [
        {
            "id": "osm-pub-1",
            "name": "Govt School",
            "building_type": "school",
            "levels": 2,
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[77.582, 12.960], [77.583, 12.960], [77.583, 12.961], [77.582, 12.961], [77.582, 12.960]]],
            },
        },
        {
            "id": "osm-priv-1",
            "name": "Residential Block",
            "building_type": "residential",
            "levels": 1,
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[77.584, 12.960], [77.585, 12.960], [77.585, 12.961], [77.584, 12.961], [77.584, 12.960]]],
            },
        },
    ]
    cost_res = client.post(
        f"/api/v1/events/{event_id}/damage-cost-estimate",
        headers=viewer_h,
        json={"buildings": sample_buildings, "regional_cost_index": 1.0},
    )
    assert cost_res.status_code == 200
    cb = cost_res.json()
    assert cb["summary"]["public_buildings_cost"] > 0
    assert cb["summary"]["private_buildings_cost"] > 0
    assert cb["summary"]["total_estimated_cost"] > 0
    assert cb["summary"]["total_rebuild_cost"] > cb["summary"]["total_estimated_cost"]
    assert cb["summary"]["total_full_replacement_value"] > 0
    first_b = cb["buildings"][0]
    assert first_b["rebuild_cost_total"] > first_b["estimated_damage_cost"]
    assert first_b["estimated_rebuild_days"] >= 14

    # 4. NRSC 4-agent grounded AI assistant responds with 4 specialized agents, reasoning chain, and next steps
    ai_res = client.post(
        f"/api/v1/events/{event_id}/assistant",
        headers=viewer_h,
        json={"question": "How do we handle the roadblock and estimate damage costs?"},
    )
    assert ai_res.status_code == 200
    ab = ai_res.json()
    assert "GENERATED" in ab["label"]
    assert len(ab["agents"]) == 4
    agent_names = [a["agent_name"] for a in ab["agents"]]
    assert "Imagery & EO Detection Agent" in agent_names
    assert "Damage & Rebuild Cost Agent" in agent_names
    assert len(ab["reasoning_chain"]) >= 2
    assert len(ab["next_steps"]) >= 1
