"""Web Push (RFC 8030) with VAPID (RFC 8292) and encrypted payloads (RFC 8291)."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.notifications import (
    DeliveryStatus, NotificationMessage, NotifierPort, Recipient,
)


class WebPushNotifier(Adapter, NotifierPort):
    """Web Push (RFC 8030) with VAPID (RFC 8292) and encrypted payloads (RFC 8291).

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "notify.web_push"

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
