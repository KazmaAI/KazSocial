"""An HTTPS POST signed as the Standard Webhooks specification sets out (HMAC-SHA256), sent through a pinned
fetch."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.notifications import (
    DeliveryStatus, NotificationMessage, NotifierPort, Recipient,
)


class WebhookNotifier(Adapter, NotifierPort):
    """An HTTPS POST signed as the Standard Webhooks specification sets out (HMAC-SHA256), sent through a
    pinned fetch.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "notify.webhook"

    async def send(self, ctx: Context, recipient: Recipient, message: NotificationMessage) -> str:
        self._not_wired()

    async def send_batch(
        self, ctx: Context, recipients: tuple[Recipient, ...], message: NotificationMessage
    ) -> tuple[str, ...]:
        self._not_wired()

    async def validate_recipient(self, ctx: Context, recipient: Recipient) -> tuple[str, ...]:
        self._not_wired()

    async def parse_status_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[DeliveryStatus, ...]:
        self._not_wired()
