"""NATS JetStream."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.events.ports import DomainEvent, EventBusPort, Handler


class NatsEventBus(Adapter, EventBusPort):
    """NATS JetStream. Stub: every method raises NotWired.

    nats-py JetStream publishing with Nats-Msg-Id de-duplication on subjects kazsocial.<tenant>.<type>.
    """

    option_id = "events.bus.nats"

    async def publish(self, ctx: Context, event: DomainEvent) -> None:
        self._not_wired()

    async def publish_many(self, ctx: Context, events: Sequence[DomainEvent]) -> int:
        self._not_wired()

    async def subscribe(self, name: str, types: Sequence[str], handler: Handler) -> str:
        self._not_wired()

    async def unsubscribe(self, subscription_id: str) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
