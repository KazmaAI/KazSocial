"""Metering: usage counters per tenant, plans and limits, quotas, invoices and billing.

Usage is counted per tenant and per period (posts, model tokens, storage, API
calls). A plan sets soft and hard limits; a hard limit refuses the action
before anything is done (``QuotaExceeded``), and a soft one raises
``quota.near_limit``. A paid model call reserves its tokens first and commits
what it used, so concurrent calls cannot overspend.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.base import Port, tenantless

ReservationId = NewType("ReservationId", UUID)
InvoiceId = NewType("InvoiceId", UUID)


class Metric(StrEnum):
    POSTS = "posts"
    REPLIES = "replies"
    DIRECT_MESSAGES = "direct_messages"
    NETWORK_READS = "network_reads"
    MODEL_INPUT_TOKENS = "model_input_tokens"
    MODEL_OUTPUT_TOKENS = "model_output_tokens"
    MODEL_COST_MICROS = "model_cost_micros"
    EMBEDDING_TOKENS = "embedding_tokens"
    STORAGE_BYTES = "storage_bytes"
    API_CALLS = "api_calls"
    WEBHOOK_DELIVERIES = "webhook_deliveries"
    MEMBERS = "members"
    WORKSPACES = "workspaces"
    CONNECTED_ACCOUNTS = "connected_accounts"
    KB_DOCUMENTS = "kb_documents"
    AUDIENCE_PEOPLE = "audience_people"


class Period(StrEnum):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"
    TOTAL = "total"  # a gauge, such as members or storage


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    PAID = "paid"
    VOID = "void"
    OVERDUE = "overdue"


class UsageFormat(StrEnum):
    CSV = "csv"
    JSON_LINES = "jsonl"


@dataclass(frozen=True, slots=True)
class Limit:
    metric: Metric
    period: Period
    hard: int | None = None
    soft: int | None = None


@dataclass(frozen=True, slots=True)
class PlanSpec:
    """``plans``: a plan: its limits, price and features."""

    __columns__: ClassVar[dict[str, object]] = {"title": ("name_en", "name_ar")}

    code: str
    title: Bilingual
    limits: tuple[Limit, ...] = ()
    #: In the currency's minor unit (fils, halalas, cents).
    price_minor: int = 0
    currency: str = "USD"
    period: Period = Period.MONTH
    features: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class UsageEvent:
    """``usage_events``: one counted use of a metric."""

    metric: Metric
    quantity: int
    occurred_at: datetime
    source: str
    ref: str | None = None
    #: Recording the same key twice counts once.
    idempotency_key: str | None = None


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    metric: Metric
    period: Period
    period_start: datetime
    used: int
    limit: Limit | None = None


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    allowed: bool
    metric: Metric
    used: int
    hard: int | None = None
    near_limit: bool = False


@dataclass(frozen=True, slots=True)
class Reservation:
    id: ReservationId
    metric: Metric
    quantity: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    metric: Metric | None
    description: Bilingual
    quantity: int
    unit_price_minor: int
    amount_minor: int


@dataclass(frozen=True, slots=True)
class InvoiceRecord:
    """``invoices``: one invoice."""

    id: InvoiceId
    number: str
    status: InvoiceStatus
    period_start: datetime
    period_end: datetime
    currency: str
    total_minor: int
    lines: tuple[InvoiceLine, ...] = ()
    provider_ref: str | None = None


@dataclass(frozen=True, slots=True)
class BillingEvent:
    """A billing provider's webhook, parsed and verified."""

    kind: str
    provider_ref: str
    tenant_ref: str | None = None
    data: Mapping[str, object] = field(default_factory=dict)


class UsageMeterPort(Port):
    """Counts usage and checks it against the tenant's plan."""

    @abstractmethod
    async def record(self, ctx: Context, event: UsageEvent) -> None:
        """Count one usage event."""

    @abstractmethod
    async def record_many(self, ctx: Context, events: Sequence[UsageEvent]) -> int:
        """Count several usage events."""

    @abstractmethod
    async def check(self, ctx: Context, metric: Metric, quantity: int = 1) -> QuotaDecision:
        """Whether *quantity* more fits under the plan's hard limit."""

    @abstractmethod
    async def reserve(
        self, ctx: Context, metric: Metric, quantity: int, *, ttl_s: float = 300.0
    ) -> Reservation:
        """Hold *quantity* before a costly call; refused with ``QuotaExceeded`` when it does not fit."""

    @abstractmethod
    async def commit(self, ctx: Context, reservation: Reservation, actual: int) -> None:
        """Count what the call really used and free the rest."""

    @abstractmethod
    async def release(self, ctx: Context, reservation: Reservation) -> None:
        """Free a reservation the call never used."""

    @abstractmethod
    async def usage(self, ctx: Context, *, at: datetime | None = None) -> list[UsageSnapshot]:
        """Every counter of the current (or a past) period."""

    @abstractmethod
    async def export(
        self, ctx: Context, start: datetime, end: datetime, fmt: UsageFormat
    ) -> AsyncIterator[bytes]:
        """Usage events between two times, as a file."""

    @abstractmethod
    async def set_plan(self, ctx: Context, plan: PlanSpec, *, starts_at: datetime) -> None:
        """Assign a plan; its limits are copied to the tenant so later edits do not move them."""

    @abstractmethod
    async def current_plan(self, ctx: Context) -> PlanSpec | None:
        """The tenant's plan now."""

    @abstractmethod
    async def save_invoice(self, ctx: Context, invoice: InvoiceRecord) -> InvoiceId:
        """Store an invoice."""

    @abstractmethod
    async def invoices(self, ctx: Context, *, limit: int = 24) -> list[InvoiceRecord]:
        """The tenant's invoices, newest first."""


class BillingProviderPort(Port):
    """A payment and billing provider."""

    @abstractmethod
    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        """The provider's customer id for the tenant, created when missing."""

    @abstractmethod
    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        """Subscribe the tenant to a plan; return the provider's subscription id."""

    @abstractmethod
    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        """Move the tenant to another plan."""

    @abstractmethod
    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        """Cancel the subscription."""

    @abstractmethod
    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        """Send metered usage for usage-based prices."""

    @abstractmethod
    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        """Create the invoice at the provider; return its id there."""

    @abstractmethod
    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        """A short-lived address of the provider's self-service page."""

    @tenantless
    @abstractmethod
    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        """Verify and parse the provider's webhook, before the tenant is known."""
