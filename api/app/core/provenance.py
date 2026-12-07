"""Shared provenance types and freshness calculation helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class DataMode(str, Enum):
    DEMO = "demo"
    UPLOADED = "uploaded"
    EXTERNAL = "external"
    OPERATIONAL = "operational"


class FreshnessStatus(str, Enum):
    CURRENT = "current"
    STALE = "stale"
    UNKNOWN = "unknown"


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize naive/aware datetime to UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_freshness(
    observed_at: Optional[datetime],
    stale_after_minutes: int = 120,
    reference_time: Optional[datetime] = None,
) -> str:
    """Compute current/stale/unknown freshness from observed_at timestamp."""
    if observed_at is None:
        return FreshnessStatus.UNKNOWN.value
    ref = ensure_utc(reference_time) or utc_now()
    obs = ensure_utc(observed_at)
    assert obs is not None
    age_minutes = (ref - obs).total_seconds() / 60.0
    if age_minutes > stale_after_minutes:
        return FreshnessStatus.STALE.value
    return FreshnessStatus.CURRENT.value
