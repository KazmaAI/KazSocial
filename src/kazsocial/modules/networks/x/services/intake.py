"""How mentions, messages and events reach KazSocial: polling, streams or webhooks."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.networks.x.ports import (
    XAccountHealth, XAccountId, XAccountRecordsPort, XActivitySubscription, XApiPort, XAppId, XIntakeMode,
    XIntegrationRecordsPort, XStreamPort, XWebhookEvent, XWebhookPort, XWebhookSubscriptionRecord,
)
from kazsocial.modules.networks.x.services.chat import XChatService
from kazsocial.modules.networks.x.services.compliance import XComplianceService
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.networks.x.services.messages import XDirectMessageService


class XIntakeService:
    """Chooses and runs each account's intake, and recovers what was missed during downtime."""

    def __init__(
        self, api: XApiPort, streams: XStreamPort, webhooks: XWebhookPort, accounts: XAccountRecordsPort,
        integration: XIntegrationRecordsPort, mentions: XMentionService, messages: XDirectMessageService,
        chat: XChatService, compliance: XComplianceService,
    ) -> None:
        self._api = api
        self._streams = streams
        self._webhooks = webhooks
        self._accounts = accounts
        self._integration = integration
        self._mentions = mentions
        self._messages = messages
        self._chat = chat
        self._compliance = compliance

    async def set_mode(self, ctx: Context, account_id: XAccountId, mode: XIntakeMode) -> None:
        """Polling, the filtered stream or webhooks, as the plan allows."""
        not_wired("x.workflow.intake.mode")

    async def start(self, ctx: Context, account_id: XAccountId) -> None:
        """Start the account's intake under its organisation."""
        not_wired("x.workflow.intake.start")

    async def stop(self, ctx: Context, account_id: XAccountId) -> None:
        """Stop the account's intake."""
        not_wired("x.workflow.intake.stop")

    async def register_webhook(self, ctx: Context, app_id: XAppId, url: str) -> XWebhookSubscriptionRecord:
        """Register the app's webhook URL and pass X's CRC check."""
        not_wired("x.workflow.intake.webhook_register")

    async def subscribe_account(self, ctx: Context, account_id: XAccountId) -> XWebhookSubscriptionRecord:
        """Subscribe the account to Account Activity."""
        not_wired("x.workflow.intake.webhook_subscribe")

    async def receive(self, ctx: Context, events: Sequence[XWebhookEvent]) -> int:
        """Keep routed events once; the number new."""
        not_wired("x.workflow.intake.webhook_receive")

    async def process_pending(self, ctx: Context) -> int:
        """Hand kept events to mentions, DMs and compliance."""
        not_wired("x.workflow.intake.process")

    async def run_stream(self, ctx: Context, app_id: XAppId) -> None:
        """Run the stream with reconnection and backfill."""
        not_wired("x.workflow.intake.stream")

    async def recover_gap(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        """Webhook replay, stream backfill or polling from *since*."""
        not_wired("x.workflow.intake.recover")

    async def health(self, ctx: Context, account_id: XAccountId) -> XAccountHealth:
        """Lag and errors of the account's intake."""
        not_wired("x.workflow.intake.health")

    async def activity_subscribe(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        """Create an X Activity subscription."""
        not_wired("x.workflow.intake.activity_subscribe")
