"""Signed HTTP webhooks."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.base import Adapter
from kazsocial.modules.events.ports import DomainEvent, WebhookEndpoint, WebhookSenderPort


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
