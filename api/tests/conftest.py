"""Pytest fixtures providing isolated temporary SQLite databases and seeded FastAPI clients."""

from __future__ import annotations

from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.base import Base
from app.db.seed import seed_demo_data
from app.db.session import build_engine_from_url, get_db
from app.main import create_app
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def test_env(tmp_path: Path):
    db_file = tmp_path / "test_sdp.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file}"
    engine = build_engine_from_url(db_url)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        seed_demo_data(db, enable_demo_users=True)

    settings = Settings(
        app_env="development",
        data_mode_default="demo",
        database_url=db_url,
        upload_dir=str(upload_dir),
        enable_demo_auth=True,
        routing_provider="road_graph",
        alert_provider="mock",
        weather_provider="none",
    )
    app = create_app(settings)

    def _override_get_db() -> Generator:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    yield {"app": app, "client": client, "settings": settings, "session_factory": TestingSession}
    engine.dispose()


def auth_headers(client: TestClient, role: str) -> dict:
    res = client.post("/api/v1/auth/demo-session", json={"role": role})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
