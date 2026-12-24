"""Private conversations every network shares. A stub: every method raises NotWired."""

from __future__ import annotations

from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    Conversation,
    ConversationId,
    ConversationStorePort,
    DraftId,
    NetworkId,
    NetworkPersonId,
    ThreadMessage,
)


class PeopleService:
    """The digest that makes a person the subject of a consent record."""

    def __init__(self, store: ConversationStorePort) -> None:
        self._store = store

    async def subject_digest(
        self, ctx: Context, network: NetworkId, external_user_id: str,
    ) -> bytes:
        """Keyed HMAC of *network* and *external_user_id*. The vault holds the key.

        The account id is not an input, so the same person on two connected
        accounts of one tenant has one digest. The database never sees the key.
        """
        not_wired("conversations.people.subject_digest")


class ThreadService:
    """List, read, archive and block a conversation. Nothing is sent."""

    def __init__(self, store: ConversationStorePort) -> None:
        self._store = store

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[Conversation]:
        """A page of one account's conversations, newest activity first."""
        not_wired("conversations.thread.list")

    async def get(self, ctx: Context, conversation_id: ConversationId) -> Conversation:
        """One conversation."""
        not_wired("conversations.thread.get")

    async def read(
        self, ctx: Context, conversation_id: ConversationId, page: PageRequest,
    ) -> PageOf[ThreadMessage]:
        """A page of the conversation's messages, newest first."""
        not_wired("conversations.thread.read")

    async def archive(self, ctx: Context, conversation_id: ConversationId) -> None:
        """Set the conversation's status to archived."""
        not_wired("conversations.thread.archive")

    async def block(
        self, ctx: Context, conversation_id: ConversationId, blocked: bool = True,
    ) -> None:
        """Set the conversation's status to blocked, or back to open."""
        not_wired("conversations.thread.block")

    async def draft_reply(self, ctx: Context, conversation_id: ConversationId) -> DraftId:
        """Open a draft reply. The stored draft is ``conversations.draft.get``. It does not send."""
        not_wired("conversations.thread.draft_reply")

    async def opt_out(
        self, ctx: Context, account_id: ConnectedAccountId, person_id: NetworkPersonId,
    ) -> None:
        """Stop private messages to this person. The opt-out words are the floor."""
        del account_id
        person = await self._store.get_person(ctx, person_id)
        if "never_reply" in person.tags:
            return
        await self._store.upsert_person(ctx, replace(person, tags=(*person.tags, "never_reply")))


class PrivateTextService:
    """Clears private text whose expiry has passed."""

    def __init__(self, store: ConversationStorePort) -> None:
        self._store = store

    async def clear_expired_private_text(self, ctx: Context) -> int:
        """How many private texts were cleared. A read clears one expired row too."""
        return await self._store.clear_expired_private_text(ctx)

    async def check_deletion_deadline(self, ctx: Context) -> int:
        """Rows still unhandled, or handled more than 24 hours after they were received.

        Every network. The count is from ``conv_network_deletions``.
        """
        not_wired("conversations.job.deletion_deadline")
