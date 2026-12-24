"""Apache Kafka."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.events.ports import DomainEvent, EventBusPort, Handler


class KafkaEventBus(Adapter, EventBusPort):
    """Apache Kafka. Stub: every method raises NotWired.

    aiokafka's idempotent producer, keyed by tenant id; the CloudEvents Kafka binding.
    """

    option_id = "events.bus.kafka"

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
