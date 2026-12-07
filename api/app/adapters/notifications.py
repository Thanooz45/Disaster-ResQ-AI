"""Notification delivery adapters (mock outbox default; disabled/unconfigured fail safely)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import AppError


@dataclass
class DeliveryResult:
    provider: str
    result: str
    external_id: str


class NotificationAdapter(Protocol):
    def send(self, *, audience: str, channel: str, title: str, body: str, idempotency_key: str) -> DeliveryResult: ...


class MockNotificationAdapter:
    """In-app mock outbox; never sends external SMS, email, or public alerts."""

    def send(self, *, audience: str, channel: str, title: str, body: str, idempotency_key: str) -> DeliveryResult:
        return DeliveryResult(
            provider="mock",
            result="mock_outbox_recorded",
            external_id=f"mock-{uuid.uuid5(uuid.NAMESPACE_DNS, idempotency_key)}",
        )


class DisabledNotificationAdapter:
    """Fails safely with 409 PROVIDER_DISABLED when external alert delivery is disabled."""

    def send(self, *, audience: str, channel: str, title: str, body: str, idempotency_key: str) -> DeliveryResult:
        raise AppError(
            "PROVIDER_DISABLED",
            "External alert delivery provider is disabled; message kept as approved draft.",
            status_code=409,
        )


def get_notification_adapter(provider_name: str) -> NotificationAdapter:
    normalized = (provider_name or "mock").strip().lower()
    if normalized == "mock":
        return MockNotificationAdapter()
    if normalized in {"none", "disabled", ""}:
        return DisabledNotificationAdapter()
    # Unconfigured real providers must fail closed rather than simulating sends
    raise AppError(
        "PROVIDER_NOT_CONFIGURED",
        f"Alert provider '{normalized}' has no configured credentials.",
        status_code=409,
    )
