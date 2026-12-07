"""Authentication and session endpoints."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.schemas import DemoRoleLoginRequest, LoginRequest
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import (
    ROLE_ALIASES,
    client_rate_key,
    create_access_token,
    get_current_user,
    rate_limiter,
    verify_password,
)
from app.db.models import Role, User
from app.db.seed import DEMO_PASSWORD
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _serialize_user(user: User) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "is_active": user.is_active,
        "roles": sorted([r.name for r in user.roles]),
    }


@router.post("/session")
def login_session(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    rate_limiter.check(client_rate_key(request, "auth"), settings.rate_limit_auth_per_min)
    user = db.execute(select(User).where(User.email == payload.email.strip().lower())).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password.", status_code=401)
    token = create_access_token(user, settings)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
        "data_mode": settings.data_mode_default,
    }


@router.post("/demo-session")
def login_demo_role(
    payload: DemoRoleLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Explicitly gated local demo sign-in by role (disabled when ENABLE_DEMO_AUTH=false)."""
    if not settings.enable_demo_auth:
        raise AppError("DEMO_AUTH_DISABLED", "Demo authentication is disabled.", status_code=403)
    rate_limiter.check(client_rate_key(request, "auth"), settings.rate_limit_auth_per_min)
    requested_role = payload.role
    canonical_role = ROLE_ALIASES.get(requested_role, requested_role)
    email = f"{canonical_role}@demo.local"
    if requested_role in {"data_analyst", "disaster_management_officer", "officer"}:
        email = f"{canonical_role}@demo.local"
    elif requested_role == "rescue_team":
        email = "rescue@demo.local"
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not user or not verify_password(DEMO_PASSWORD, user.password_hash):
        # Fallback: locate any active user with requested role
        role_row = db.execute(select(Role).where(Role.name == payload.role)).scalar_one_or_none()
        if not role_row or not role_row.users:
            raise AppError("DEMO_USER_NOT_FOUND", f"No demo user available for role '{payload.role}'.", status_code=404)
        user = role_row.users[0]
    token = create_access_token(user, settings)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
        "data_mode": "demo",
    }


@router.delete("/session")
def logout_session(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {"status": "signed_out", "user_id": current_user.id}


@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    return {
        "user": _serialize_user(current_user),
        "enable_demo_auth": settings.enable_demo_auth,
        "data_mode_default": settings.data_mode_default,
    }
