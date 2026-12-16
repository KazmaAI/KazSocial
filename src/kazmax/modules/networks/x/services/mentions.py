"""The mention-to-reply pipeline: receive, read, decide, draft, reply.

A mention is ``conv_interactions`` of kind ``conversations.mention``. This service
does not keep an ``x_mentions`` table.
"""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.behaviour.ports import BehaviourStorePort
from kazmax.modules.conversations.ports import InboxStatus, Interaction, InteractionId
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.networks.x.ports import (
    XAccountId, XAccountRecordsPort, XApiPort, XContentRecordsPort, XConversation, XDraftId, XDraftRecord,
    XIntakeMode, XPost, XSkipReason, XStreamEvent, XWebhookEvent,
)
from kazmax.modules.networks.x.services.drafting import XDraftingService
from kazmax.modules.networks.x.services.publishing import XPublishingService


class XMentionService:
    """Receives mentions by polling, the filtered stream or webhooks, and answers them.

    Every mention is hostile input: it reaches the model inside the data fence and is
    never stored as something the organisation said. A mention is an interaction.
    Polling stores those interactions and moves the intake cursor in one transaction.
    When the post was kept on ``x_posts`` for this account, that row goes in the
    same transaction.
    """

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, accounts: XAccountRecordsPort,
        behaviour: BehaviourStorePort, drafting: XDraftingService, publishing: XPublishingService,
        outbox: OutboxPort,
    ) -> None:
        self._api = api
        self._records = records
        self._accounts = accounts
        self._behaviour = behaviour
        self._drafting = drafting
        self._publishing = publishing
        self._outbox = outbox

    async def poll(self, ctx: Context, account_id: XAccountId) -> int:
        """Read mentions since the cursor and store them with the new cursor; the number new.

        The interactions and the cursor move in one transaction. The cursor does
        not move on its own.
        """
        not_wired("x.workflow.mentions.poll")

    async def backfill(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        """Read mentions from *since*, skipping those already kept."""
        not_wired("x.workflow.mentions.backfill")

    async def ingest(
        self, ctx: Context, account_id: XAccountId, post: XPost, *, via: XIntakeMode,
    ) -> Interaction | None:
        """Keep a mention once as an interaction; None for a repeat or the account's own post.

        When ``x_posts`` holds that post for this account, that row goes in the
        same transaction.
        """
        not_wired("x.workflow.mentions.ingest")

    async def from_stream(self, ctx: Context, event: XStreamEvent) -> Interaction | None:
        """Take a mention from the filtered stream."""
        not_wired("x.workflow.mentions.from_stream")

    async def from_webhook(self, ctx: Context, event: XWebhookEvent) -> Interaction | None:
        """Take a mention from an Account Activity event."""
        not_wired("x.workflow.mentions.from_webhook")

    async def conversation(self, ctx: Context, interaction_id: InteractionId) -> XConversation:
        """The posts around a mention, for the agent to read behind the data fence."""
        not_wired("x.workflow.mentions.conversation")

    async def triage(self, ctx: Context, interaction_id: InteractionId) -> InboxStatus:
        """Apply the reply policy, quiet hours, blocks and limits. The status is the inbox item."""
        not_wired("x.workflow.mentions.triage")

    async def is_summon(self, ctx: Context, interaction_id: InteractionId) -> bool:
        """Whether the mention asks the account to answer someone else's post."""
        not_wired("x.workflow.mentions.summon_detection")

    async def skip(self, ctx: Context, interaction_id: InteractionId, reason: XSkipReason) -> None:
        """Record why the mention gets no reply. The reason is the flow run."""
        not_wired("x.workflow.mentions.skip")

    async def draft_reply(self, ctx: Context, interaction_id: InteractionId) -> XDraftRecord:
        """The agent drafts a reply under the persona and stances."""
        not_wired("x.workflow.mentions.draft_reply")

    async def reply(self, ctx: Context, interaction_id: InteractionId, draft_id: XDraftId) -> EffectResult:
        """Publish the approved reply and close the mention."""
        not_wired("x.workflow.mentions.reply")

    async def mentions(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        statuses: frozenset[InboxStatus] = frozenset(),
    ) -> PageOf[Interaction]:
        """Mentions, newest first. Status, when set, is the inbox item's status."""
        not_wired("x.workflow.mentions.list")
