"""Webhooks: Account Activity, X Activity subscriptions and the CRC challenge."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.networks.x.ports import (
    XAccountId, XActivitySubscription, XActivitySubscriptionRef, XAppId, XUserRef, XWebhookEvent,
    XWebhookInfo, XWebhookPort, XWebhookRef,
)


class AccountActivityWebhooks(Adapter, XWebhookPort):
    """X API v2 webhooks and activity subscriptions. Stub: every method raises NotWired.

    /2/webhooks, /2/account_activity and /2/activity/subscriptions. The CRC answer is
    HMAC-SHA256 of the token with the app's consumer secret, base64-encoded, sent
    as ``sha256=...``.
    """

    option_id = "x.api.webhooks.account_activity"

    # -- XWebhookPort ------------------------------------------------------

    @tenantless
    async def answer_crc(self, app_id: XAppId, crc_token: str) -> str:
        self._not_wired()

    @tenantless
    async def verify_signature(self, app_id: XAppId, headers: Mapping[str, str], body: bytes) -> bool:
        self._not_wired()

    @tenantless
    async def parse_events(
        self, app_id: XAppId, headers: Mapping[str, str], body: bytes,
    ) -> tuple[XWebhookEvent, ...]:
        self._not_wired()

    async def register_webhook(self, ctx: Context, account_id: XAccountId, url: str) -> XWebhookInfo:
        self._not_wired()

    async def webhooks(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookInfo, ...]:
        self._not_wired()

    async def revalidate_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> bool:
        self._not_wired()

    async def delete_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def replay_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, start: datetime, end: datetime,
    ) -> str:
        self._not_wired()

    async def subscribe_account(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def account_subscribed(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> bool:
        self._not_wired()

    async def subscribed_accounts(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> tuple[XUserRef, ...]:
        self._not_wired()

    async def subscription_count(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()

    async def unsubscribe_account(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, user: XUserRef,
    ) -> None:
        self._not_wired()

    async def activity_subscriptions(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XActivitySubscription, ...]:
        self._not_wired()

    async def create_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def update_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def delete_activity_subscriptions(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XActivitySubscriptionRef],
    ) -> None:
        self._not_wired()
