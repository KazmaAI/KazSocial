"""The outbox and webhook stores in Postgres."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.events.ports import (
    DeliveryId,
    DomainEvent,
    DueDelivery,
    EndpointHealth,
    EndpointId,
    EventId,
    OutboxPort,
    WebhookDelivery,
    WebhookEndpoint,
    WebhookStorePort,
)
from kazsocial.modules.storage.ports import Session


class PostgresOutbox(Adapter, OutboxPort):
    """Outbox in Postgres. Stub: every method raises NotWired.

    domain_events written in the caller's transaction, NOTIFY kazsocial_events on commit, claimed by the
    dispatcher role.
    """

    option_id = "events.outbox.postgres"

    async def append(self, ctx: Context, session: Session, event: DomainEvent) -> DomainEvent:
        self._not_wired()

    async def claim(
        self, dispatcher_id: str, *, limit: int = 100, lease_s: float = 30.0
    ) -> list[DomainEvent]:
        self._not_wired()

    async def mark_dispatched(self, ctx: Context, event_ids: Sequence[EventId]) -> None:
        self._not_wired()

    async def mark_failed(
        self, ctx: Context, event_id: EventId, *, error_code: str, retry_after_s: float
    ) -> None:
        self._not_wired()

    async def replay(
        self, ctx: Context, *, since_seq: int, types: Sequence[str] = (), limit: int = 1000
    ) -> list[DomainEvent]:
        self._not_wired()

    async def purge(self, ctx: Context, *, before: datetime) -> int:
        self._not_wired()


class PostgresWebhookStore(Adapter, WebhookStorePort):
    """Webhook endpoints in Postgres. Stub: every method raises NotWired.

    webhook_endpoints and webhook_deliveries; signing secrets are vault references.
    """

    option_id = "events.webhooks.store.postgres"

    async def create_endpoint(self, ctx: Context, endpoint: WebhookEndpoint) -> EndpointId:
        self._not_wired()

    async def update_endpoint(self, ctx: Context, endpoint: WebhookEndpoint) -> None:
        self._not_wired()

    async def get_endpoint(self, ctx: Context, endpoint_id: EndpointId) -> WebhookEndpoint | None:
        self._not_wired()

    async def list_endpoints(self, ctx: Context) -> list[WebhookEndpoint]:
        self._not_wired()

    async def endpoints_for(self, ctx: Context, event_type: str) -> list[WebhookEndpoint]:
        self._not_wired()

    async def queue_delivery(self, ctx: Context, endpoint_id: EndpointId, event_id: EventId) -> DeliveryId:
        self._not_wired()

    async def record_attempt(self, ctx: Context, delivery: WebhookDelivery) -> None:
        self._not_wired()

    async def due_deliveries(self, *, limit: int = 100) -> list[DueDelivery]:
        self._not_wired()

    async def deliveries(
        self, ctx: Context, endpoint_id: EndpointId, *, limit: int = 100
    ) -> list[WebhookDelivery]:
        self._not_wired()

    async def health(self, ctx: Context, endpoint_id: EndpointId) -> EndpointHealth:
        self._not_wired()
