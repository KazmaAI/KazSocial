"""The usage meter in Postgres."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.metering.ports import (
    InvoiceId,
    InvoiceRecord,
    Metric,
    PlanSpec,
    QuotaDecision,
    Reservation,
    UsageEvent,
    UsageFormat,
    UsageMeterPort,
    UsageSnapshot,
)


class PostgresUsageMeter(Adapter, UsageMeterPort):
    """Usage meter in Postgres. Stub: every method raises NotWired.

    usage_events appended and usage_counters upserted in the same transaction; reservations held against
    the counter until committed or expired.
    """

    option_id = "metering.usage.postgres"

    async def record(self, ctx: Context, event: UsageEvent) -> None:
        self._not_wired()

    async def record_many(self, ctx: Context, events: Sequence[UsageEvent]) -> int:
        self._not_wired()

    async def check(self, ctx: Context, metric: Metric, quantity: int = 1) -> QuotaDecision:
        self._not_wired()

    async def reserve(
        self, ctx: Context, metric: Metric, quantity: int, *, ttl_s: float = 300.0
    ) -> Reservation:
        self._not_wired()

    async def commit(self, ctx: Context, reservation: Reservation, actual: int) -> None:
        self._not_wired()

    async def release(self, ctx: Context, reservation: Reservation) -> None:
        self._not_wired()

    async def usage(self, ctx: Context, *, at: datetime | None = None) -> list[UsageSnapshot]:
        self._not_wired()

    async def export(
        self, ctx: Context, start: datetime, end: datetime, fmt: UsageFormat
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def set_plan(self, ctx: Context, plan: PlanSpec, *, starts_at: datetime) -> None:
        self._not_wired()

    async def current_plan(self, ctx: Context) -> PlanSpec | None:
        self._not_wired()

    async def save_invoice(self, ctx: Context, invoice: InvoiceRecord) -> InvoiceId:
        self._not_wired()

    async def invoices(self, ctx: Context, *, limit: int = 24) -> list[InvoiceRecord]:
        self._not_wired()
