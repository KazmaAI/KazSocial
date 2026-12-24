"""Events: the outbox of domain events, webhooks, and outside event buses.

Every change of state writes one domain event to ``domain_events`` in the
same transaction as the change (the outbox). A dispatcher then hands events
to internal subscribers, signed webhooks and any outside bus. The event types
are declared by the module that writes them and read from ``kazsocial.events.catalog``.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazsocial.kernel.context import Actor, Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.base import Port, tenantless
from kazsocial.modules.security.ports import SecretRef, SignatureAlgorithm
from kazsocial.modules.storage.ports import Session

EventId = NewType("EventId", UUID)
EndpointId = NewType("EndpointId", UUID)
DeliveryId = NewType("DeliveryId", UUID)


class EndpointStatus(StrEnum):
    ACTIVE = "active"
    FAILING = "failing"
    DISABLED = "disabled"  # by a person, or automatically after too many failures


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    RETRYING = "retrying"
    FAILED = "failed"
    UNKNOWN = "unknown"  # sent, no answer: never assumed delivered


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """``domain_events``: one change of state, written in the same transaction (the outbox)."""

    __columns__: ClassVar[dict[str, str]] = {"type": "event_type"}

    id: EventId
    type: str
    tenant_id: TenantId
    occurred_at: datetime
    actor: Actor
    aggregate_type: str
    aggregate_id: str
    payload: Mapping[str, object] = field(default_factory=dict)
    workspace_id: WorkspaceId | None = None
    trace_id: str | None = None
    seq: int | None = None


@dataclass(frozen=True, slots=True)
class WebhookRetryPolicy:
    max_attempts: int = 8
    base_delay_s: float = 10.0
    max_delay_s: float = 6 * 3600.0
    #: Consecutive failures after which the endpoint is disabled and its owner told.
    disable_after_failures: int = 50


@dataclass(frozen=True, slots=True)
class WebhookEndpoint:
    """``webhook_endpoints``: an organisation's outgoing webhook endpoint.

    The whole retry policy is kept in one ``retry`` column.
    """

    __columns__: ClassVar[dict[str, str]] = {"secret": "signing_secret_ref_id"}

    id: EndpointId
    url: str
    event_types: tuple[str, ...]
    secret: SecretRef
    algorithm: SignatureAlgorithm = SignatureAlgorithm.HMAC_SHA256
    status: EndpointStatus = EndpointStatus.ACTIVE
    description: str = ""
    workspace_id: WorkspaceId | None = None
    retry: WebhookRetryPolicy = field(default_factory=WebhookRetryPolicy)


@dataclass(frozen=True, slots=True)
class WebhookDelivery:
    """``webhook_deliveries``: one delivery of one event to one endpoint."""

    id: DeliveryId
    endpoint_id: EndpointId
    event_id: EventId
    attempt: int
    status: DeliveryStatus
    created_at: datetime
    http_status: int | None = None
    elapsed_ms: float | None = None
    next_attempt_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class EndpointHealth:
    endpoint_id: EndpointId
    status: EndpointStatus
    consecutive_failures: int
    success_rate_24h: float | None = None
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DueDelivery:
    tenant_id: TenantId
    delivery_id: DeliveryId


#: An internal subscriber. It receives the event with a context for its tenant.
Handler = Callable[[Context, DomainEvent], Awaitable[None]]


class OutboxPort(Port):
    """The outbox: events written with the change that caused them."""

    @abstractmethod
    async def append(self, ctx: Context, session: Session, event: DomainEvent) -> DomainEvent:
        """Write *event* inside the caller's transaction; it is sent only if that commits."""

    @tenantless
    @abstractmethod
    async def claim(
        self, dispatcher_id: str, *, limit: int = 100, lease_s: float = 30.0
    ) -> list[DomainEvent]:
        """Take undispatched events across tenants, oldest first per tenant."""

    @abstractmethod
    async def mark_dispatched(self, ctx: Context, event_ids: Sequence[EventId]) -> None:
        """Record that every subscriber and endpoint has the events queued."""

    @abstractmethod
    async def mark_failed(
        self, ctx: Context, event_id: EventId, *, error_code: str, retry_after_s: float
    ) -> None:
        """Put an event back for a later dispatch."""

    @abstractmethod
    async def replay(
        self, ctx: Context, *, since_seq: int, types: Sequence[str] = (), limit: int = 1000
    ) -> list[DomainEvent]:
        """Events after *since_seq*, for a subscriber catching up."""

    @abstractmethod
    async def purge(self, ctx: Context, *, before: datetime) -> int:
        """Delete dispatched events older than *before* (retention)."""


class WebhookStorePort(Port):
    """Webhook endpoints and their deliveries."""

    @abstractmethod
    async def create_endpoint(self, ctx: Context, endpoint: WebhookEndpoint) -> EndpointId:
        """Store an endpoint."""

    @abstractmethod
    async def update_endpoint(self, ctx: Context, endpoint: WebhookEndpoint) -> None:
        """Change an endpoint's address, events, secret or status."""

    @abstractmethod
    async def get_endpoint(self, ctx: Context, endpoint_id: EndpointId) -> WebhookEndpoint | None:
        """One endpoint."""

    @abstractmethod
    async def list_endpoints(self, ctx: Context) -> list[WebhookEndpoint]:
        """The tenant's endpoints."""

    @abstractmethod
    async def endpoints_for(self, ctx: Context, event_type: str) -> list[WebhookEndpoint]:
        """Active endpoints subscribed to *event_type*."""

    @abstractmethod
    async def queue_delivery(self, ctx: Context, endpoint_id: EndpointId, event_id: EventId) -> DeliveryId:
        """Queue one delivery."""

    @abstractmethod
    async def record_attempt(self, ctx: Context, delivery: WebhookDelivery) -> None:
        """Store the outcome of one attempt and the next attempt's time."""

    @tenantless
    @abstractmethod
    async def due_deliveries(self, *, limit: int = 100) -> list[DueDelivery]:
        """Deliveries due across tenants."""

    @abstractmethod
    async def deliveries(
        self, ctx: Context, endpoint_id: EndpointId, *, limit: int = 100
    ) -> list[WebhookDelivery]:
        """An endpoint's recent deliveries."""

    @abstractmethod
    async def health(self, ctx: Context, endpoint_id: EndpointId) -> EndpointHealth:
        """An endpoint's failure count and success rate."""


class WebhookSenderPort(Port):
    """Sends one signed webhook through the pinned HTTP client and the effect journal."""

    @abstractmethod
    async def deliver(
        self, ctx: Context, endpoint: WebhookEndpoint, event: DomainEvent, *, attempt: int
    ) -> EffectResult:
        """POST the signed event; a timeout is ``unknown``, never assumed delivered."""

    @abstractmethod
    async def send_test(self, ctx: Context, endpoint: WebhookEndpoint) -> EffectResult:
        """Send a test event to check an endpoint."""


class EventBusPort(Port):
    """A bus that carries domain events: in the process, or to an outside broker."""

    @abstractmethod
    async def publish(self, ctx: Context, event: DomainEvent) -> None:
        """Publish one event of the tenant."""

    @abstractmethod
    async def publish_many(self, ctx: Context, events: Sequence[DomainEvent]) -> int:
        """Publish several events in order."""

    @tenantless
    @abstractmethod
    async def subscribe(self, name: str, types: Sequence[str], handler: Handler) -> str:
        """Register a named subscriber for event types (``*`` patterns allowed)."""

    @tenantless
    @abstractmethod
    async def unsubscribe(self, subscription_id: str) -> None:
        """Remove a subscriber."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the bus answers."""
