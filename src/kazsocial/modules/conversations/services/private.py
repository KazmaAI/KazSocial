"""Private conversations every network shares, and the digest of a person."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.adapters.store_sql import _conversation
from kazsocial.modules.conversations.kinds import SEND_PRIVATE
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    Conversation,
    ConversationId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    NetworkId,
    NetworkPersonId,
    ThreadMessage,
)
from kazsocial.modules.conversations.services import access, exchange
from kazsocial.modules.conversations.services.drafts import write_draft


def _stored(row) -> Conversation:
    return replace(_conversation(row), read_at=row.get("read_at"))


#: Who the other side is: the newest message's writer, unless deleted on the network.
_WHO = (
    "left join lateral (select coalesce(nullif(p.display_name, ''), p.handle) as person_name, "
    "p.handle as person_handle from conv_interactions i "
    "join conv_people p on p.tenant_id = i.tenant_id and p.id = i.person_id "
    "where i.tenant_id = t.tenant_id and i.conversation_id = t.id "
    "and p.deleted_on_network_at is null "
    "order by i.occurred_at desc, i.id desc limit 1) who on true "
)


@dataclass(frozen=True, slots=True)
class ThreadRow(Conversation):
    """A private conversation as it is chosen from the list: with who it is with."""

    person_name: str = ""
    person_handle: str = ""


def _named(row) -> ThreadRow:
    found = _stored(row)
    return ThreadRow(
        **{f.name: getattr(found, f.name) for f in fields(Conversation)},
        person_name=row.get("person_name") or "", person_handle=row.get("person_handle") or "",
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
    """Private conversations for staff: list, read, mark, archive, block, draft.

    Each asks ``dm.view`` on the account. Each reading of words writes an audit
    line without them. Nothing is sent.
    """

    def __init__(
        self, store: ConversationStorePort, database=None, registries: object | None = None,
    ) -> None:
        self._store = store
        self._database = database
        self._registries = registries

    async def _thread(
        self, session, ctx: Context, conversation_id, *need: str, lock: bool = False,
    ) -> tuple[dict, object]:
        """A private conversation and its workspace, when the member may."""
        row = await session.fetch_one(
            "select * from conv_threads where tenant_id = %s and id = %s "
            "and visibility = 'private'" + (" for update" if lock else ""),
            (ctx.tenant_id, conversation_id),
        )
        if row is None:
            raise access.missing("conversation")
        workspace = await access.require(
            session, ctx, row["account_id"], "conversation", ("dm.view",), need,
        )
        return row, workspace

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[ThreadRow]:
        """A page of one account's private conversations, newest activity first."""
        database = access.database_of(self._database, "conversations.thread.list")
        limit = min(max(page.limit, 1), exchange.MOST)

        async def work(session):
            await access.require(session, ctx, account_id, "account", ("dm.view",))
            cut, params = "", [ctx.tenant_id, account_id]
            if page.cursor:
                cut = "and (t.last_activity_at, t.id) < (%s, %s) "
                params += list(exchange.position(page.cursor))
            return await session.fetch_all(
                "select t.*, who.person_name, who.person_handle from conv_threads t " + _WHO
                + "where t.tenant_id = %s and t.account_id = %s and t.visibility = 'private' "
                + cut + "order by t.last_activity_at desc, t.id desc limit %s",
                (*params, limit + 1),
            )

        rows = await database.transaction(ctx, work)
        kept = rows[:limit]
        after = None
        if len(rows) > limit:
            after = f"{kept[-1]['last_activity_at'].isoformat()}|{kept[-1]['id']}"
        return PageOf(tuple(_named(row) for row in kept), after)

    async def get(self, ctx: Context, conversation_id: ConversationId) -> Conversation:
        """One private conversation, without words."""
        database = access.database_of(self._database, "conversations.thread.get")

        async def work(session):
            row, _ = await self._thread(session, ctx, conversation_id)
            return _stored(row)

        return await database.transaction(ctx, work)

    async def read(
        self, ctx: Context, conversation_id: ConversationId, page: PageRequest,
    ) -> PageOf[ThreadMessage]:
        """A page of the conversation's messages, newest first. Audited.

        A message whose words are gone says why in ``taken``.
        """
        database = access.database_of(self._database, "conversations.thread.read")
        limit = min(max(page.limit, 1), exchange.MOST)
        before = exchange.position(page.cursor) if page.cursor else None

        async def work(session):
            _, workspace = await self._thread(session, ctx, conversation_id)
            cut = "" if before is None else "and (occurred_at, id) < (%s, %s) "
            found = await session.fetch_all(
                "select id from conv_interactions where tenant_id = %s "
                "and conversation_id = %s " + cut
                + "order by occurred_at desc, id desc limit %s",
                (ctx.tenant_id, conversation_id, *(before or ()), limit + 1),
            )
            messages = await exchange.inbound(session, ctx, [r["id"] for r in found])
            messages += await exchange.outbound(
                session, ctx, conversation_id, [], before, limit + 1,
            )
            await access.audit(
                session, ctx, workspace, "private.read", "conversation", conversation_id,
            )
            return sorted(messages, key=lambda m: (m.at, str(m.id)), reverse=True)

        messages = await database.transaction(ctx, work)
        kept = messages[:limit]
        after = None
        if len(messages) > limit:
            after = f"{kept[-1].at.isoformat()}|{kept[-1].id}"
        return PageOf(tuple(kept), after)

    async def _set(
        self, ctx: Context, option_id: str, conversation_id, action: str, assignment: str,
        params: tuple, *need: str, allowed: tuple[str, ...] = (),
    ) -> None:
        database = access.database_of(self._database, option_id)

        async def work(session):
            row, workspace = await self._thread(
                session, ctx, conversation_id, *need, lock=True,
            )
            if allowed and row["status"] not in allowed:
                raise access.changed()
            await session.execute(
                f"update conv_threads set {assignment} where tenant_id = %s and id = %s",
                (*params, ctx.tenant_id, conversation_id),
            )
            await access.audit(
                session, ctx, workspace, action, "conversation", conversation_id,
            )

        await database.transaction(ctx, work)

    async def mark_read(self, ctx: Context, conversation_id: ConversationId) -> None:
        """Record that the conversation was read up to now."""
        await self._set(
            ctx, "conversations.thread.mark_read", conversation_id, "private.mark_read",
            "read_at = now()", (),
        )

    async def archive(self, ctx: Context, conversation_id: ConversationId) -> None:
        """Set the conversation's status to archived. A blocked one stays blocked."""
        await self._set(
            ctx, "conversations.thread.archive", conversation_id, "private.archive",
            "status = 'archived'", (), "mention.manage", allowed=("open", "archived"),
        )

    async def block(
        self, ctx: Context, conversation_id: ConversationId, blocked: bool = True,
    ) -> None:
        """Set the conversation's status to blocked, or back to open."""
        await self._set(
            ctx, "conversations.thread.block", conversation_id,
            "private.block" if blocked else "private.unblock",
            "status = %s", ("blocked" if blocked else "open",), "block.manage",
        )

    async def allow_turns(self, ctx: Context, conversation_id: ConversationId) -> None:
        """A person looked and lets this conversation go on, public or private.

        The bound of answers to one sender counts again from now, for this
        conversation. A message already held stays with the person.
        """
        database = access.database_of(self._database, "conversations.thread.allow_turns")

        async def work(session):
            row = await session.fetch_one(
                "select account_id, visibility from conv_threads "
                "where tenant_id = %s and id = %s for update",
                (ctx.tenant_id, conversation_id),
            )
            if row is None:
                raise access.missing("conversation")
            see = "dm.view" if row["visibility"] == "private" else "mention.view"
            workspace = await access.require(
                session, ctx, row["account_id"], "conversation", (see,), ("mention.manage",),
            )
            await session.execute(
                "update conv_threads set turns_allowed_at = now() "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, conversation_id),
            )
            await access.audit(
                session, ctx, workspace, "conversation.allow_turns", "conversation",
                conversation_id,
            )

        await database.transaction(ctx, work)

    async def draft_reply(
        self, ctx: Context, conversation_id: ConversationId, *, text: str = "",
        language: str = "und",
    ) -> DraftId:
        """Open a draft reply to the newest message received. It does not send."""
        database = access.database_of(self._database, "conversations.thread.draft_reply")

        async def work(session):
            row, workspace = await self._thread(
                session, ctx, conversation_id, "dm.send", "draft.create",
            )
            if row["status"] == "blocked":
                raise access.refused("blocked", "It is blocked.", "المحادثة محظورة.")
            newest = await session.fetch_value(
                "select id from conv_interactions where tenant_id = %s "
                "and conversation_id = %s and deleted_on_network_at is null "
                "and source_erased_at is null order by occurred_at desc, id desc limit 1",
                (ctx.tenant_id, conversation_id),
            )
            if newest is None:
                raise access.refused(
                    "no_message", "There is no message to answer.", "لا توجد رسالة للرد عليها.",
                )
            member = access.member_of(ctx, "draft.create")
            now = datetime.now(timezone.utc)
            draft = Draft(
                id=DraftId(new_id()), account_id=row["account_id"],
                action=SEND_PRIVATE, state=DraftState.DRAFTING,
                created_at=now, in_reply_to=newest, conversation_id=conversation_id,
                created_by=member,
            )
            first = DraftVersion(
                id=new_id(), draft_id=draft.id, number=1, text=text, language=language,
                written_at=now, written_by=member,
            )
            await write_draft(session, ctx, self._registries, draft, first)
            await access.audit(session, ctx, workspace, "draft.create", "draft", draft.id)
            return draft.id

        return await database.transaction(ctx, work)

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
