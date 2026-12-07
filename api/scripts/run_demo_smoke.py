"""Repeatable end-to-end demo verification script against an isolated temporary DB."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.seed import seed_demo_data
from app.db.session import build_engine_from_url, get_db
from app.main import create_app


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{Path(tmp) / 'demo.db'}"
        engine = build_engine_from_url(db_url)
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        with SessionLocal() as db:
            seed_demo_data(db, enable_demo_users=True)

        settings = Settings(database_url=db_url, upload_dir=str(Path(tmp) / "uploads"))
        app = create_app(settings)

        def _override_db():
            db = SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db
        client = TestClient(app)

        coord_h = {"Authorization": f"Bearer {client.post('/api/v1/auth/demo-session', json={'role': 'coordinator'}).json()['access_token']}"}
        approver_h = {"Authorization": f"Bearer {client.post('/api/v1/auth/demo-session', json={'role': 'approver'}).json()['access_token']}"}

        event_id = client.get("/api/v1/events", headers=coord_h).json()["items"][0]["id"]
        client.post(f"/api/v1/events/{event_id}/impact-assessments", headers=coord_h).raise_for_status()
        client.post(f"/api/v1/events/{event_id}/risk-estimates", headers=coord_h).raise_for_status()
        prio = client.post(f"/api/v1/events/{event_id}/priorities", headers=coord_h).json()["items"]
        opt = client.post(
            f"/api/v1/events/{event_id}/optimisation-runs",
            headers=coord_h,
            json={"scenario_name": "Demo Script Run", "currency": "INR", "budget": 500000, "algorithm": "ortools_min_cost"},
        ).json()
        props = client.post(f"/api/v1/events/{event_id}/assignment-proposals", headers=coord_h, json={"auto_select": True}).json()["items"]
        route = client.post(f"/api/v1/team-assignments/{props[0]['id']}/route", headers=coord_h).json()
        alerts = client.get(f"/api/v1/events/{event_id}/alerts", headers=coord_h).json()["items"]
        client.post(f"/api/v1/alerts/{alerts[0]['id']}/approve", headers=approver_h, json={}).raise_for_status()
        sent = client.post(
            f"/api/v1/alerts/{alerts[0]['id']}/send",
            headers=approver_h,
            json={"idempotency_key": "demo-script-001", "confirm_send": True, "confirmation_phrase": "CONFIRM SEND"},
        ).json()

        print(
            f"Demo flow OK: event={event_id}, priorities={len(prio)}, "
            f"opt_status={opt['solver_status']} (cost={opt['cost_total']} {opt['currency']}), "
            f"proposals={len(props)}, route_dist_m={route['distance_m']}, alert_status={sent['status']} ({sent['provider_mode']})"
        )
        engine.dispose()


if __name__ == "__main__":
    main()
