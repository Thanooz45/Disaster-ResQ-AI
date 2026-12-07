"""Authentication, role authorization, rate limiting, and upload security helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Deque, Dict, Iterable, List, Optional, Tuple

import jwt
from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db

ROLE_NAMES = (
    "viewer",
    "analyst",
    "coordinator",
    "approver",
    "admin",
    "data_analyst",
    "disaster_management_officer",
    "officer",
    "rescue_team",
)

ROLE_ALIASES = {
    "data_analyst": "analyst",
    "disaster_management_officer": "coordinator",
    "officer": "coordinator",
    "rescue_team": "rescue_team",
}

ALLOWED_UPLOAD_EXTENSIONS = {
    ".geojson": "application/geo+json",
    ".json": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

ALLOWED_UPLOAD_MIME_TYPES = {
    "application/geo+json",
    "application/json",
    "text/plain",
    "image/png",
    "image/jpeg",
    "image/tiff",
    "application/octet-stream",
}


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256$120000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def create_access_token(user: User, settings: Settings) -> str:
    """Issue a signed JWT session token."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.session_ttl_minutes)
    payload = {
        "sub": user.id,
        "email": user.email,
        "roles": [r.name for r in user.roles],
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.auth_secret_key, algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> Dict[str, object]:
    """Decode and validate a signed JWT session token."""
    try:
        return jwt.decode(token, settings.auth_secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError("SESSION_EXPIRED", "Session token has expired.", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError("INVALID_TOKEN", "Invalid authentication token.", status_code=401) from exc


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Extract and validate authenticated user from Bearer token."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError("UNAUTHENTICATED", "Authentication required.", status_code=401)
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token, settings)
    user_id = str(payload.get("sub") or "")
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user or not user.is_active:
        raise AppError("UNAUTHENTICATED", "User account not found or inactive.", status_code=401)
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Enforce role-based access control on API endpoints."""

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        user_role_names = {r.name for r in current_user.roles}
        if "admin" in user_role_names or any(role in user_role_names for role in allowed_roles):
            return current_user
        raise AppError(
            "FORBIDDEN",
            "Insufficient permissions for this action.",
            status_code=403,
            details={"required_roles": list(allowed_roles), "user_roles": sorted(user_role_names)},
        )

    return _dependency


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter for auth and upload routes."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_per_minute: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit_per_minute:
            raise AppError(
                "RATE_LIMITED",
                "Too many requests; please wait before retrying.",
                status_code=429,
                details={"limit_per_minute": limit_per_minute},
            )
        bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def client_rate_key(request: Request, bucket: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{bucket}:{host}"


def sanitize_filename(filename: str) -> str:
    """Sanitize uploaded filename to prevent path traversal and unsafe characters."""
    base = Path(filename or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "evidence_file"


def validate_upload_bytes(
    filename: str,
    content_type: Optional[str],
    content: bytes,
    max_bytes: int,
) -> Tuple[str, str, str]:
    """Validate upload extension, MIME type, size, and magic bytes.

    Returns (safe_filename, normalized_media_type, sha256_hex).
    """
    if not content:
        raise AppError("EMPTY_UPLOAD", "Uploaded file is empty.", status_code=422)
    if len(content) > max_bytes:
        raise AppError(
            "FILE_TOO_LARGE",
            f"Upload exceeds maximum allowed size of {max_bytes} bytes.",
            status_code=413,
            details={"size_bytes": len(content), "max_bytes": max_bytes},
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise AppError(
            "UNSUPPORTED_FILE_TYPE",
            f"Unsupported file extension '{ext}'.",
            status_code=422,
            details={"allowed_extensions": sorted(ALLOWED_UPLOAD_EXTENSIONS.keys())},
        )

    norm_mime = (content_type or ALLOWED_UPLOAD_EXTENSIONS[ext]).split(";")[0].strip().lower()
    if norm_mime not in ALLOWED_UPLOAD_MIME_TYPES:
        raise AppError(
            "UNSUPPORTED_MEDIA_TYPE",
            f"Unsupported media type '{norm_mime}'.",
            status_code=422,
            details={"allowed_media_types": sorted(ALLOWED_UPLOAD_MIME_TYPES)},
        )

    # Lightweight signature / structure verification
    if ext in {".geojson", ".json"}:
        try:
            import json

            parsed = json.loads(content.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("GeoJSON root must be an object.")
        except Exception as exc:
            raise AppError(
                "INVALID_GEOJSON_UPLOAD",
                "Uploaded JSON/GeoJSON file could not be parsed.",
                status_code=422,
            ) from exc
    elif ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AppError("INVALID_IMAGE_SIGNATURE", "PNG file header is invalid.", status_code=422)
    elif ext in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise AppError("INVALID_IMAGE_SIGNATURE", "JPEG file header is invalid.", status_code=422)
    elif ext in {".tif", ".tiff"} and not (content.startswith(b"II*\x00") or content.startswith(b"MM\x00*")):
        raise AppError("INVALID_IMAGE_SIGNATURE", "TIFF file header is invalid.", status_code=422)

    digest = hashlib.sha256(content).hexdigest()
    return safe_name, ALLOWED_UPLOAD_EXTENSIONS[ext], digest


def redact_sensitive_dict(data: Optional[Dict[str, object]]) -> Optional[Dict[str, object]]:
    """Redact credentials or personal contact fields before writing audit logs."""
    if data is None:
        return None
    sensitive_keys = {"password", "password_hash", "token", "secret", "contact_ref", "phone", "api_key"}
    redacted: Dict[str, object] = {}
    for k, v in data.items():
        if k.lower() in sensitive_keys:
            redacted[k] = "[REDACTED]"
        elif isinstance(v, dict):
            redacted[k] = redact_sensitive_dict(v)
        else:
            redacted[k] = v
    return redacted
