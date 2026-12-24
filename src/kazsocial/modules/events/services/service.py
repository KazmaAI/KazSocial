"""The outbox: events are written with their change, then dispatched.

:meth:`EventService.emit` writes the event inside the caller's transaction, so an event exists exactly
when its change does. The dispatcher (on the leader) claims events across tenants and hands each to
internal subscribers, webhook endpoints and any outside bus, under the event's own tenant.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.events.ports import DomainEvent, EventBusPort, Handler, OutboxPort, WebhookStorePort
from kazsocial.modules.storage.ports import Session

logger = logging.getLogger(__name__)


class EventService:
    """Emits, dispatches and replays domain events."""

    def __init__(self, outbox: OutboxPort, buses: Sequence[EventBusPort], webhooks: WebhookStorePort) -> None:
        self._outbox = outbox
        self._buses = buses
        self._webhooks = webhooks

    async def emit(
        self,
        ctx: Context,
        session: Session,
        event_type: str,
        *,
        aggregate_type: str,
        aggregate_id: str,
        payload: Mapping[str, object],
    ) -> DomainEvent:
        """Write one event in the caller's transaction; refused when *event_type* is not catalogued."""
        not_wired("events.emit")

    async def dispatch(self, dispatcher_id: str, *, limit: int = 100) -> int:
        """Claim pending events across tenants and deliver each under its own tenant."""
        not_wired("events.dispatch")

    async def subscribe(self, name: str, types: Sequence[str], handler: Handler) -> str:
        """Register an internal subscriber (notifications, analytics, the audit log)."""
        not_wired("events.subscribe")

    async def replay(self, ctx: Context, *, since_seq: int, types: Sequence[str] = ()) -> list[DomainEvent]:
        """Events after *since_seq*, for a subscriber or an endpoint catching up."""
        not_wired("events.replay")
