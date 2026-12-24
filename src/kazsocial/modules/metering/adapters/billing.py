"""Billing providers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.metering.ports import BillingEvent, BillingProviderPort, InvoiceRecord, UsageSnapshot


class StripeBilling(Adapter, BillingProviderPort):
    """Stripe. Stub: every method raises NotWired.

    The Stripe API (customers, subscriptions, meter events, invoices); webhooks verified with the Stripe-
    Signature header.
    """

    option_id = "metering.billing.stripe"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()


class PaddleBilling(Adapter, BillingProviderPort):
    """Paddle. Stub: every method raises NotWired.

    The Paddle Billing API; webhooks verified with the Paddle-Signature header.
    """

    option_id = "metering.billing.paddle"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()


class ManualBilling(Adapter, BillingProviderPort):
    """Manual invoicing. Stub: every method raises NotWired.

    Invoices issued by KazSocial for payment outside it (purchase orders, government procurement); no outside
    provider.
    """

    option_id = "metering.billing.manual"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()


class TapBilling(Adapter, BillingProviderPort):
    """Tap Payments. Stub: every method raises NotWired.

    The Tap Payments API (customers, charges, recurring payments); cards and KNET, mada and Benefit.
    """

    option_id = "metering.billing.tap"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()


class MyFatoorahBilling(Adapter, BillingProviderPort):
    """MyFatoorah. Stub: every method raises NotWired.

    The MyFatoorah API v2 (invoices, recurring payments); KNET and Gulf payment methods.
    """

    option_id = "metering.billing.myfatoorah"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()


class MoyasarBilling(Adapter, BillingProviderPort):
    """Moyasar. Stub: every method raises NotWired.

    The Moyasar API (payments, invoices); mada, Apple Pay and STC Pay.
    """

    option_id = "metering.billing.moyasar"

    async def ensure_customer(self, ctx: Context, *, name: str, email: str) -> str:
        self._not_wired()

    async def start_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def change_subscription(self, ctx: Context, plan_code: str) -> str:
        self._not_wired()

    async def cancel_subscription(self, ctx: Context, *, at_period_end: bool = True) -> None:
        self._not_wired()

    async def report_usage(self, ctx: Context, snapshots: Sequence[UsageSnapshot]) -> None:
        self._not_wired()

    async def issue_invoice(self, ctx: Context, invoice: InvoiceRecord) -> str:
        self._not_wired()

    async def portal_url(self, ctx: Context, *, return_url: str) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> BillingEvent:
        self._not_wired()
