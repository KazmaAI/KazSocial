"""Cloud event services: Amazon EventBridge, Azure Event Grid and Google Pub/Sub."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.events.ports import DomainEvent, EventBusPort, Handler


class AwsEventBridgeBus(Adapter, EventBusPort):
    """Amazon EventBridge. Stub: every method raises NotWired.

    PutEvents through aioboto3.
    """

    option_id = "events.bus.aws_eventbridge"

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


class AzureEventGridBus(Adapter, EventBusPort):
    """Azure Event Grid. Stub: every method raises NotWired.

    The CloudEvents 1.0 schema through azure-eventgrid.
    """

    option_id = "events.bus.azure_event_grid"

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


class GcpPubSubBus(Adapter, EventBusPort):
    """Google Cloud Pub/Sub. Stub: every method raises NotWired.

    google-cloud-pubsub's publisher with an ordering key per tenant.
    """

    option_id = "events.bus.gcp_pubsub"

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
