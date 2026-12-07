"""FastAPI application entrypoint for SDP."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.db.base import Base
from app.db.seed import seed_demo_data
from app.db.session import SessionLocal, engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Ensure local upload directory exists and seed demo data when configured."""
    settings = get_settings()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    if settings.data_mode_default == "demo" and settings.enable_demo_auth:
        db = SessionLocal()
        try:
            seed_demo_data(db, enable_demo_users=True)
        except Exception:
            # In PostgreSQL before `alembic upgrade head`, avoid crashing `/health`
            db.rollback()
        finally:
            db.close()
    yield


def create_app(settings_override: Optional[Settings] = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Decision-support API for disaster intelligence, cost optimisation, and human-approved response coordination.",
        lifespan=lifespan,
    )

    if settings_override is not None:
        app.dependency_overrides[get_settings] = lambda: settings_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response

    register_exception_handlers(app)

    app.include_router(api_v1_router)
    app.include_router(health_router, include_in_schema=False)

    return app


app = create_app()
