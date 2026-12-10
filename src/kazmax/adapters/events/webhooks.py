"""Signed HTTP webhooks."""

from __future__ import annotations

from kazmax.core.context import Context
from kazmax.core.effects import EffectResult
from kazmax.ports.base import Adapter
from kazmax.ports.events import DomainEvent, WebhookEndpoint, WebhookSenderPort


class HttpWebhookSender(Adapter, WebhookSenderPort):
    """Signed HTTP webhooks. Stub: every method raises NotWired.

    POST through the pinned HTTP client with Standard Webhooks headers, recorded in the effect journal; a
    timeout is an unknown outcome.
    """

    option_id = "events.webhooks.http"

    async def deliver(
        self, ctx: Context, endpoint: WebhookEndpoint, event: DomainEvent, *, attempt: int
    ) -> EffectResult:
        self._not_wired()

    async def send_test(self, ctx: Context, endpoint: WebhookEndpoint) -> EffectResult:
        self._not_wired()
