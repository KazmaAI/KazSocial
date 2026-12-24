"""Webhooks: endpoints organisations register, signed deliveries with retries, and endpoint health.

A delivery goes through the pinned HTTP client and the effect journal. It is retried with backoff; a
timeout is an unknown outcome (the receiver de-duplicates by the event id). An endpoint that keeps
failing is disabled and its owner told.
"""

from __future__ import annotations

import logging

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.events.ports import (
    DeliveryId,
    EndpointHealth,
    EndpointId,
    WebhookEndpoint,
    WebhookSenderPort,
    WebhookStorePort,
)
from kazsocial.modules.security.ports import SecretStorePort

logger = logging.getLogger(__name__)


class WebhookService:
    """Manages webhook endpoints and their deliveries."""

    def __init__(self, store: WebhookStorePort, sender: WebhookSenderPort, secrets: SecretStorePort) -> None:
        self._store = store
        self._sender = sender
        self._secrets = secrets

    async def register(self, ctx: Context, url: str, event_types: tuple[str, ...]) -> WebhookEndpoint:
        """Check the address is public, create a signing secret in the vault, store the endpoint."""
        not_wired("events.webhooks.register")

    async def rotate_secret(self, ctx: Context, endpoint_id: EndpointId, *, overlap_s: int = 86_400) -> None:
        """A new signing secret; both are sent during the overlap so receivers can switch."""
        not_wired("events.webhooks.rotate_secret")

    async def disable(self, ctx: Context, endpoint_id: EndpointId, *, reason: str) -> None:
        """Stop deliveries to an endpoint."""
        not_wired("events.webhooks.disable")

    async def enable(self, ctx: Context, endpoint_id: EndpointId) -> None:
        """Resume deliveries; missed events can be redelivered."""
        not_wired("events.webhooks.enable")

    async def send_test(self, ctx: Context, endpoint_id: EndpointId) -> bool:
        """Send a signed test event."""
        not_wired("events.webhooks.test")

    async def redeliver(self, ctx: Context, delivery_id: DeliveryId) -> DeliveryId:
        """Queue one delivery again, with the same event id."""
        not_wired("events.webhooks.redeliver")

    async def health(self, ctx: Context, endpoint_id: EndpointId) -> EndpointHealth:
        """Failures in a row, success rate and the last success and failure."""
        not_wired("events.webhooks.health")
