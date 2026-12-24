"""Metering: count usage, enforce plan limits, close periods, invoice and bill.

A hard limit refuses before anything is done (``QuotaExceeded``); a soft limit writes
``quota.near_limit`` once per period. Costly calls reserve first and commit what they used.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.metering.ports import (
    BillingEvent,
    BillingProviderPort,
    InvoiceRecord,
    Metric,
    PlanSpec,
    QuotaDecision,
    Reservation,
    UsageFormat,
    UsageMeterPort,
)

logger = logging.getLogger(__name__)


class MeteringService:
    """Usage, quotas, plans, invoices and the billing provider."""

    def __init__(self, meter: UsageMeterPort, billing: BillingProviderPort) -> None:
        self._meter = meter
        self._billing = billing

    async def record(
        self, ctx: Context, metric: Metric, quantity: int, *, source: str, ref: str | None = None
    ) -> None:
        """Count usage (idempotent by *ref* when given)."""
        not_wired("metering.record")

    async def record_post(self, ctx: Context, *, kind: str, account_id: str) -> None:
        """Count one post, reply or message sent on a network."""
        not_wired("metering.usage.posts")

    async def record_model_tokens(
        self, ctx: Context, *, input_tokens: int, output_tokens: int, model: str
    ) -> None:
        """Count a model call's tokens."""
        not_wired("metering.usage.model_tokens")

    async def measure_storage(self, ctx: Context) -> int:
        """Measure the tenant's stored bytes (rows, objects, vectors) and set the gauge."""
        not_wired("metering.usage.storage")

    async def record_api_call(self, ctx: Context, *, route: str) -> None:
        """Count one public API call."""
        not_wired("metering.usage.api_calls")

    async def check_quota(self, ctx: Context, metric: Metric, quantity: int = 1) -> QuotaDecision:
        """Whether *quantity* more fits."""
        not_wired("metering.quota.check")

    async def enforce(self, ctx: Context, metric: Metric, quantity: int = 1) -> None:
        """Raise ``QuotaExceeded`` before anything is done when it does not fit."""
        not_wired("metering.quota.enforce")

    async def warn_near_limit(self, ctx: Context, metric: Metric) -> bool:
        """Write ``quota.near_limit`` once per period when past the soft limit."""
        not_wired("metering.quota.near_limit")

    async def reserve(self, ctx: Context, metric: Metric, quantity: int) -> Reservation:
        """Hold *quantity* before a costly call."""
        not_wired("metering.quota.reserve")

    async def assign_plan(self, ctx: Context, plan: PlanSpec, *, starts_at: datetime) -> None:
        """Put the tenant on *plan*, copying its limits."""
        not_wired("metering.plans.assign")

    async def change_plan(self, ctx: Context, plan_code: str) -> None:
        """Move to another plan, at the provider too; write ``plan.changed``."""
        not_wired("metering.plans.change")

    async def close_period(self, ctx: Context, period_end: datetime) -> InvoiceRecord:
        """Freeze the period's usage and draft its invoice."""
        not_wired("metering.period_close")

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> InvoiceRecord:
        """Number and issue an invoice, at the provider when there is one; write ``invoice.issued``."""
        not_wired("metering.invoices.issue")

    async def submit_e_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        """Clear or report an invoice with the country's e-invoicing system; return its reference."""
        not_wired("metering.e_invoicing")

    async def export_usage(
        self, ctx: Context, start: datetime, end: datetime, fmt: UsageFormat
    ) -> AsyncIterator[bytes]:
        """Usage events between two times, as CSV or JSON lines."""
        not_wired("metering.export")

    async def sync_billing(self, ctx: Context) -> int:
        """Send metered usage to the billing provider; return how many snapshots were sent."""
        not_wired("metering.billing.sync")

    async def handle_billing_event(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        """Verify and apply a billing provider's webhook (the tenant is found through tenant_routes)."""
        not_wired("metering.billing.webhooks")
