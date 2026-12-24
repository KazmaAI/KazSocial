"""The mention-to-reply pipeline: receive, read, decide, draft, reply.

A mention is ``conv_interactions`` of kind ``conversations.mention``. This service
does not keep an ``x_mentions`` table.
"""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.behaviour.ports import BehaviourStorePort
from kazsocial.modules.conversations.ports import (
    ConversationStorePort,
    InboxStatus,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    NetworkPerson,
    Visibility,
    require_open,
)
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAccountRecordsPort, XApiPort, XContentRecordsPort, XConversation, XDraftId, XDraftRecord,
    XIntakeMode, XPost, XPostRef, XReadOptions, XSkipReason, XStreamEvent, XUserRef, XWebhookEvent,
)
from kazsocial.modules.networks.x.services.drafting import XDraftingService
from kazsocial.modules.networks.x.services.publishing import XPublishingService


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
        outbox: OutboxPort, conversations: ConversationStorePort | None = None,
    ) -> None:
        self._api = api
        self._records = records
        self._accounts = accounts
        self._behaviour = behaviour
        self._drafting = drafting
        self._publishing = publishing
        self._outbox = outbox
        self._conversations = conversations

    async def poll(self, ctx: Context, account_id: XAccountId) -> int:
        """Read mentions since the cursor and store them with the new cursor; the number new.

        The interactions and the cursor move in one transaction. The cursor does
        not move on its own.
        """
        store = self._conversations
        account = await store.get_account(ctx, account_id)
        require_open(account)
        current = await store.intake_cursor(ctx, account.id, "mentions")
        since = None if current is None or not current.cursor else XPostRef(current.cursor)
        page = await self._api.mentions(
            ctx, account_id, XUserRef(account.external_id), opts=XReadOptions(since_id=since),
        )
        interactions = []
        last = None if current is None else current.cursor
        now = datetime.now(timezone.utc)
        for post in page.items:
            person_id = await _person(
                store, ctx, account, str(post.author), str(post.raw.get("handle", "")),
            )
            kind = "conversations.summon" if post.referenced else "conversations.mention"
            reply_to = str(post.referenced[0].post) if post.referenced else None
            interactions.append(Interaction(
                id=InteractionId(new_id()), account_id=account.id, network=account.network,
                kind=kind, external_id=str(post.id), visibility=Visibility.PUBLIC,
                occurred_at=post.created_at or now, received_at=now, person_id=person_id,
                text=post.text, language=post.lang, in_reply_to_external_id=reply_to,
            ))
            last = str(post.id)
        cursor = IntakeCursor(
            id=current.id if current else new_id(), account_id=account.id, stream="mentions",
            receive_via=IntakeReceive.POLLING, cursor=last, last_polled_at=now,
        )
        await store.advance_intake(ctx, cursor, tuple(interactions))
        return len(interactions)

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
        item = await self._conversations.get_interaction(ctx, interaction_id)
        return item.kind == "conversations.summon"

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


async def _person(store, ctx, account, external_user_id: str, handle: str):
    """The person who wrote, created once and updated when they write again."""
    found = await store.find_person(ctx, account.id, external_user_id)
    now = datetime.now(timezone.utc)
    person = NetworkPerson(
        id=found.id if found else new_id(),
        account_id=account.id,
        network=account.network,
        external_user_id=external_user_id,
        handle=handle or external_user_id,
        first_seen=found.first_seen if found else now,
        last_seen=now,
        tags=found.tags if found else (),
        display_name=found.display_name if found else handle,
    )
    return await store.upsert_person(ctx, person)
