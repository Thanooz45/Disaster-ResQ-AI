"""Database engine, session factory, and readiness checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine_from_url(database_url: str):
    """Build SQLAlchemy engine configured for PostgreSQL/PostGIS or SQLite dev mode."""
    connect_args: Dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if ":///" in database_url and ":memory:" not in database_url:
            db_path = database_url.split(":///", 1)[1]
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
        future=True,
    )


engine = build_engine_from_url(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_readiness(target_engine=None) -> Dict[str, Any]:
    """Check database connectivity and PostGIS availability without leaking secrets."""
    eng = target_engine or engine
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
            dialect = conn.dialect.name
            if dialect == "postgresql":
                postgis_version = conn.execute(text("SELECT PostGIS_Version()")).scalar()
                return {
                    "database": "ok",
                    "dialect": "postgresql",
                    "postgis": "ok",
                    "postgis_version": str(postgis_version) if postgis_version else None,
                }
            return {
                "database": "ok",
                "dialect": dialect,
                "postgis": "not_applicable_sqlite",
                "postgis_version": None,
            }
    except Exception as exc:  # pragma: no cover - exercised in readiness failure tests
        return {
            "database": "unavailable",
            "postgis": "unavailable",
            "error": type(exc).__name__,
        }
