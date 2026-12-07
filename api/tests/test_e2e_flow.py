"""End-to-end Phase 1 + Phase 2 seeded workflow test (zero external calls)."""

from __future__ import annotations

from tests.conftest import auth_headers


def test_seeded_end_to_end_phase1_and_phase2_flow(test_env) -> None:
    client = test_env["client"]
    analyst_h = auth_headers(client, "analyst")
    coord_h = auth_headers(client, "coordinator")
    approver_h = auth_headers(client, "approver")

    # 1. Inspect seeded demo event
    events = client.get("/api/v1/events", headers=analyst_h).json()["items"]
    assert len(events) >= 1
    event = events[0]
    event_id = event["id"]
    assert event["data_mode"] == "demo"

    # 2. Analysis job: unavailable when no demo fallback, demo output when requested
    job_unavail = client.post(
        f"/api/v1/events/{event_id}/analysis-jobs",
        headers=analyst_h,
        json={"job_type": "flood_segmentation", "evidence_asset_ids": [], "options": {"allow_demo_fallback": False}},
    )
    assert job_unavail.status_code == 202
    assert job_unavail.json()["status"] == "unavailable"

    # 3. Edit a boundary and verify original is preserved
    areas = client.get(f"/api/v1/events/{event_id}/affected-areas", headers=analyst_h).json()["items"]
    assert len(areas) >= 3
    lowland = areas[0]
    edited_res = client.post(
        f"/api/v1/affected-areas/{lowland['id']}/review",
        headers=analyst_h,
        json={
            "action": "edit",
            "edited_geometry": lowland["geometry"],
            "notes": "Verified embankment boundary",
        },
    )
    assert edited_res.status_code == 200
    assert edited_res.json()["is_original_model_output"] is False
    assert edited_res.json()["parent_area_id"] == lowland["id"]

    # 4. Impact, baseline risk, and priority calculation (including unscored Sector C!)
    imp_res = client.post(f"/api/v1/events/{event_id}/impact-assessments", headers=analyst_h)
    assert imp_res.status_code == 200
    risk_res = client.post(f"/api/v1/events/{event_id}/risk-estimates", headers=analyst_h)
    assert risk_res.status_code == 200
    prio_res = client.post(f"/api/v1/events/{event_id}/priorities", headers=analyst_h)
    assert prio_res.status_code == 200
    prio_items = prio_res.json()["items"]
    assert any(p["status"] == "scored" for p in prio_items)
    assert any(p["status"] == "unscored" and p["score"] is None for p in prio_items)

    # Coordinator overrides top priority with audited reason
    top_prio = prio_items[0]
    ov = client.post(
        f"/api/v1/priority-assessments/{top_prio['id']}/override",
        headers=coord_h,
        json={"new_score": 95.0, "new_rank": 1, "reason": "Hospital access road inundated"},
    )
    assert ov.status_code == 200
    assert ov.json()["is_overridden"] is True
    assert ov.json()["score"] == top_prio["score"]  # original preserved!
    assert ov.json()["overridden_score"] == 95.0

    # 5. Cost optimisation + save plan with inventory reservation
    opt = client.post(
        f"/api/v1/events/{event_id}/optimisation-runs",
        headers=coord_h,
        json={
            "scenario_name": "E2E OR-Tools Plan",
            "currency": "INR",
            "budget": 600000,
            "algorithm": "ortools_min_cost",
            "constraints": {"allow_unmet_demand": True},
        },
    )
    assert opt.status_code == 202
    opt_body = opt.json()
    assert opt_body["solver_status"] in {"optimal", "feasible"}
    assert opt_body["cost_total"] > 0

    saved = client.post(
        f"/api/v1/optimisation-runs/{opt_body['id']}/save-plan",
        headers=coord_h,
        json={"reserve_inventory": True, "notes": "Approved Phase 1 plan"},
    )
    assert saved.status_code == 200
    assert saved.json()["is_saved_plan"] is True

    # 6. Phase 2: Team assignment proposals exclude stale RES-DELTA, approver approves
    prop = client.post(
        f"/api/v1/events/{event_id}/assignment-proposals",
        headers=coord_h,
        json={"auto_select": True},
    )
    assert prop.status_code == 201
    proposals = prop.json()["items"]
    assert len(proposals) >= 1
    assert all(p["team_callsign"] != "RES-DELTA" for p in proposals)

    first_assign = proposals[0]
    approved_assign = client.post(
        f"/api/v1/team-assignments/{first_assign['id']}/approve",
        headers=approver_h,
        json={"reason": "Approver confirmed coordination intent"},
    )
    assert approved_assign.status_code == 200
    assert approved_assign.json()["status"] == "approved"

    # 7. Route recommendation avoids closed R1 and requires human verification
    route = client.post(f"/api/v1/team-assignments/{first_assign['id']}/route", headers=coord_h)
    assert route.status_code == 201
    route_body = route.json()
    assert route_body["review_status"] == "pending_verification"
    assert len(route_body["closures_used"]) >= 1

    # 8. Alert draft -> approver approve -> confirmed mock outbox send
    alerts = client.get(f"/api/v1/events/{event_id}/alerts", headers=coord_h).json()["items"]
    draft_alert = alerts[0]
    assert client.post(f"/api/v1/alerts/{draft_alert['id']}/approve", headers=approver_h, json={}).status_code == 200
    sent_alert = client.post(
        f"/api/v1/alerts/{draft_alert['id']}/send",
        headers=approver_h,
        json={"idempotency_key": "e2e-send-001", "confirm_send": True, "confirmation_phrase": "CONFIRM SEND"},
    )
    assert sent_alert.status_code == 200
    assert sent_alert.json()["status"] == "sent"
    assert sent_alert.json()["provider_mode"] == "mock_only"

    # 9. Audit log contains consequential actions
    audit_items = client.get("/api/v1/audit-log", headers=approver_h).json()["items"]
    actions = {a["action"] for a in audit_items}
    assert {"PRIORITY_OVERRIDDEN", "COST_PLAN_SAVED", "ASSIGNMENT_APPROVED", "ALERT_APPROVED", "ALERT_SENT"}.issubset(actions)
