"""The inbox every network shares, for the staff of one workspace.

Every read and write asks the member's right on the item's account. A private
item also asks ``dm.view``, and reading one writes an audit line without words.
A write names ``seen``, the item's ``updated_at`` as the member read it: a row
that changed since then is not written over. Nothing here sends: an answer is a
draft that goes to the flow's own reply, with its governor and approvals.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, fields
from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotPermitted, NotWired
from kazsocial.kernel.ids import MemberId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.kinds import REPLY, SEND_PRIVATE
from kazsocial.modules.conversations.ports import (
    ConversationId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    InboxFilter,
    InboxItem,
    InboxItemId,
    InboxStatus,
    InteractionId,
    Publication,
    ThreadMessage,
)
from kazsocial.modules.conversations.services import access, exchange
from kazsocial.modules.conversations.services.drafts import DraftRecord, read_records, write_draft

_MOST_PER_PAGE = 200
_MOST_LABELS = 20
_LABEL_LENGTH = 40
_REASON_LENGTH = 500
#: The statuses a member sets by hand. The others have their own methods.
_BY_HAND = (InboxStatus.OPEN, InboxStatus.HANDLED, InboxStatus.IGNORED)

#: How much of the first message a row of the list carries.
_WORDS = 160
#: What a row joins so that one read says who wrote, what and who has it.
_ABOUT = (
    "left join conv_people p on p.tenant_id = n.tenant_id and p.id = i.person_id "
)
#: Words only for a public message that was neither deleted nor erased.
_SHOWN = (
    "n.*, i.visibility, i.deleted_on_network_at, i.source_erased_at, a.network, "
    "a.handle as account_handle, coalesce(nullif(p.display_name, ''), p.handle) as person_name, "
    "p.handle as person_handle, p.deleted_on_network_at as person_deleted, "
    "kazsocial_member_name(n.tenant_id, n.assignee_id) as assignee_name, "
    "case when i.visibility = 'public' and i.deleted_on_network_at is null "
    f"and i.source_erased_at is null then left(i.text, {_WORDS}) else '' end as words"
)

#: ``(ctx, interaction_id, draft_id)``: the flow's reply, with every check it has.
Send = Callable[[Context, InteractionId, DraftId], Awaitable[object]]


@dataclass(frozen=True, slots=True)
class InboxRow(InboxItem):
    """An item as a person chooses it from the list. A private one carries no words."""

    private: bool = False
    network: str = ""
    account_handle: str = ""
    person_name: str = ""
    person_handle: str = ""
    #: The first words of a public message.
    words: str = ""
    #: Why a row has no words: deleted_on_network, erased or removed.
    taken: str = ""
    assignee_name: str = ""


@dataclass(frozen=True, slots=True)
class InboxEntry:
    """One item with the exchange it belongs to and what was written about it."""

    item: InboxItem
    private: bool
    #: Oldest first.
    messages: tuple[ThreadMessage, ...]
    drafts: tuple[DraftRecord, ...]
    publications: tuple[Publication, ...]
    #: The conversation of the interaction, when it has one.
    conversation_id: ConversationId | None = None


def _item(row) -> InboxItem:
    return InboxItem(
        id=row["id"], account_id=row["account_id"], interaction_id=row["interaction_id"],
        status=InboxStatus(row["status"]), received_at=row["received_at"],
        assignee=row["assignee_id"], snoozed_until=row["snoozed_until"],
        labels=tuple(row["labels"] or ()), priority=row["priority"],
        updated_at=row["updated_at"], escalation_reason=row["escalation_reason"],
    )


def _about(row) -> InboxRow:
    item = _item(row)
    private = row["visibility"] == "private"
    words = row.get("words") or ""
    if row.get("deleted_on_network_at") is not None:
        taken = "deleted_on_network"
    elif row.get("source_erased_at") is not None:
        taken = "erased"
    else:
        taken = "" if private or words else "removed"
    named = row.get("person_deleted") is None
    return InboxRow(
        **{f.name: getattr(item, f.name) for f in fields(InboxItem)},
        private=private,
        network=row.get("network") or "",
        account_handle=row.get("account_handle") or "",
        person_name=(row.get("person_name") or "") if named else "",
        person_handle=(row.get("person_handle") or "") if named else "",
        words="" if private or taken else words,
        taken=taken,
        assignee_name=row.get("assignee_name") or "",
    )


def _see(private: bool) -> tuple[str, ...]:
    return ("mention.view", "dm.view") if private else ("mention.view",)


class InboxService:
    """One inbox for every network: assignment, status, snooze, labels and escalation."""

    def __init__(
        self, store: ConversationStorePort, database=None, send: Send | None = None,
        registries: object | None = None,
    ) -> None:
        self._store = store
        self._database = database
        self._send = send
        self._registries = registries

    # -- reading ---------------------------------------------------------------

    async def items(
        self, ctx: Context, workspace_id: WorkspaceId, query: InboxFilter, page: PageRequest,
    ) -> PageOf[InboxRow]:
        """Inbox items of one workspace, newest first, in one read.

        A row says the network, who wrote, who has it and, for a public message
        still there, its first words. A private row carries none.
        """
        database = access.database_of(self._database, "conversations.inbox.list")
        where, params = self._where(ctx, workspace_id, query)
        if page.cursor:
            at, found = exchange.position(page.cursor)
            where += " and (n.received_at, n.id) < (%s, %s)"
            params += [at, found]
        limit = min(max(page.limit, 1), _MOST_PER_PAGE)

        async def work(session):
            return await session.fetch_all(
                f"select {_SHOWN} from conv_inbox_items n "
                + where.replace(" where ", f" {_ABOUT}where ", 1)
                + " order by n.received_at desc, n.id desc limit %s",
                (*params, limit + 1),
            )

        rows = await database.transaction(ctx, work)
        kept = rows[:limit]
        after = None
        if len(rows) > limit:
            after = f"{kept[-1]['received_at'].isoformat()}|{kept[-1]['id']}"
        return PageOf(tuple(_about(row) for row in kept), after)

    async def counts(
        self, ctx: Context, workspace_id: WorkspaceId, query: InboxFilter,
    ) -> Mapping[InboxStatus, int]:
        """How many items of one workspace are in each status."""
        database = access.database_of(self._database, "conversations.inbox.counts")
        where, params = self._where(ctx, workspace_id, query)

        async def work(session):
            return await session.fetch_all(
                "select n.status, count(*) as found from conv_inbox_items n " + where
                + " group by n.status",
                tuple(params),
            )

        rows = await database.transaction(ctx, work)
        found = {InboxStatus(row["status"]): row["found"] for row in rows}
        return {status: found.get(status, 0) for status in InboxStatus}

    def _where(self, ctx: Context, workspace_id, query: InboxFilter) -> tuple[str, list]:
        """The joins and conditions of a list: the rights are asked for every row."""
        member = access.member_of(ctx, "mention.view")
        if ctx.workspace_id is not None and ctx.workspace_id != workspace_id:
            raise NotPermitted("mention.view")
        where = (
            "join conv_accounts a on a.tenant_id = n.tenant_id and a.id = n.account_id "
            "join conv_interactions i on i.tenant_id = n.tenant_id and i.id = n.interaction_id "
            f"where n.tenant_id = %s and a.workspace_id = %s and {access.MAY} "
            f"and (i.visibility = 'public' or {access.MAY})"
        )
        params: list = [
            ctx.tenant_id, workspace_id, member, "mention.view", member, "dm.view",
        ]
        if query.account_ids:
            where += " and n.account_id = any(%s)"
            params.append(list(query.account_ids))
        if query.statuses:
            where += " and n.status = any(%s)"
            params.append(sorted(status.value for status in query.statuses))
        if query.assignee is not None:
            where += " and n.assignee_id = %s"
            params.append(query.assignee)
        if query.label is not None:
            where += " and %s = any(n.labels)"
            params.append(query.label)
        if query.private is not None:
            where += " and i.visibility = %s"
            params.append("private" if query.private else "public")
        return where, params

    async def item(self, ctx: Context, item_id: InboxItemId) -> InboxEntry:
        """One item, its whole exchange and what was drafted and published about it."""
        database = access.database_of(self._database, "conversations.inbox.get")

        async def work(session):
            row = await self._row(session, ctx, item_id)
            private = row["visibility"] == "private"
            workspace = await access.require(
                session, ctx, row["account_id"], "inbox item", _see(private),
            )
            at = await session.fetch_one(
                "select account_id, conversation_id from conv_interactions "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, row["interaction_id"]),
            )
            conversation = None if at is None else at["conversation_id"]
            found = await session.fetch_all(
                "select id from conv_interactions where tenant_id = %s and account_id = %s "
                "and (id = %s or conversation_id = %s) and (visibility = 'public' or %s) "
                "order by occurred_at desc, id desc limit %s",
                (ctx.tenant_id, row["account_id"], row["interaction_id"], conversation,
                 private, exchange.MOST),
            )
            ids = [r["id"] for r in found]
            messages = await exchange.inbound(session, ctx, ids)
            messages += await exchange.outbound(session, ctx, conversation, ids)
            drafts, publications = await read_records(
                session, ctx, conversation, ids, private=private,
            )
            if private:
                await access.audit(
                    session, ctx, workspace, "private.read", "inbox_item", item_id,
                )
            return InboxEntry(
                _about(row), private, tuple(sorted(messages, key=lambda m: (m.at, str(m.id)))),
                drafts, publications, conversation_id=conversation,
            )

        return await database.transaction(ctx, work)

    async def message(self, ctx: Context, interaction_id: InteractionId) -> ThreadMessage:
        """One message, such as the one a draft answers. A private one's reading is audited."""
        database = access.database_of(self._database, "conversations.inbox.message")

        async def work(session):
            found = await self._interaction(session, ctx, interaction_id)
            messages = await exchange.inbound(session, ctx, [interaction_id])
            if found["visibility"] == "private":
                await access.audit(
                    session, ctx, found["workspace_id"], "private.read", "interaction",
                    interaction_id,
                )
            return messages[0]

        return await database.transaction(ctx, work)

    async def person_names(
        self, ctx: Context, interaction_id: InteractionId,
    ) -> tuple[str, ...]:
        """The names the writer of one message goes by, so that they can be taken out of a text."""
        database = access.database_of(self._database, "conversations.inbox.message")

        async def work(session):
            await self._interaction(session, ctx, interaction_id)
            row = await session.fetch_one(
                "select p.display_name, p.handle from conv_interactions i join conv_people p "
                "on p.tenant_id = i.tenant_id and p.id = i.person_id "
                "where i.tenant_id = %s and i.id = %s",
                (ctx.tenant_id, interaction_id),
            )
            if row is None:
                return ()
            return tuple(n for n in (row["display_name"], row["handle"]) if n)

        return await database.transaction(ctx, work)

    async def _row(self, session, ctx: Context, item_id, *, lock: bool = False):
        row = await session.fetch_one(
            f"select {_SHOWN} from conv_inbox_items n "
            "join conv_accounts a on a.tenant_id = n.tenant_id and a.id = n.account_id "
            "join conv_interactions i on i.tenant_id = n.tenant_id and i.id = n.interaction_id "
            f"{_ABOUT}where n.tenant_id = %s and n.id = %s" + (" for update of n" if lock else ""),
            (ctx.tenant_id, item_id),
        )
        if row is None:
            raise access.missing("inbox item")
        return row

    # -- writing ---------------------------------------------------------------

    async def add(self, ctx: Context, item: InboxItem) -> InboxItem:
        """Put one interaction in the inbox. One item for one interaction.

        The kind, the source and the author are the interaction. An
        interaction that already has its item returns that item unchanged.
        """
        database = access.database_of(self._database, "conversations.inbox.add")

        async def work(session):
            found = await self._interaction(session, ctx, item.interaction_id, "mention.manage")
            await session.execute(
                "insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, "
                "status, received_at) values (%s, %s, %s, %s, 'open', %s) "
                "on conflict (tenant_id, interaction_id) do nothing",
                (item.id, ctx.tenant_id, found["account_id"], item.interaction_id,
                 found["received_at"]),
            )
            row = await session.fetch_one(
                "select * from conv_inbox_items where tenant_id = %s and interaction_id = %s",
                (ctx.tenant_id, item.interaction_id),
            )
            await access.audit(
                session, ctx, found["workspace_id"], "inbox.add", "inbox_item", row["id"],
            )
            return _item(row)

        return await database.transaction(ctx, work)

    async def _interaction(self, session, ctx: Context, interaction_id, *need: str) -> dict:
        row = await session.fetch_one(
            "select id, account_id, conversation_id, visibility, received_at, "
            "deleted_on_network_at, source_erased_at from conv_interactions "
            "where tenant_id = %s and id = %s",
            (ctx.tenant_id, interaction_id),
        )
        if row is None:
            raise access.missing("interaction")
        workspace = await access.require(
            session, ctx, row["account_id"], "interaction",
            _see(row["visibility"] == "private"), need,
        )
        return {**row, "workspace_id": workspace}

    async def _locked(self, session, ctx: Context, item_id, seen: datetime, *need: str):
        """The item held for a write, when the member may and nobody wrote since *seen*.

        The interaction is held first: an erasure takes it, then the item.
        """
        await session.execute(
            "select 1 from conv_interactions i join conv_inbox_items n "
            "on n.tenant_id = i.tenant_id and n.interaction_id = i.id "
            "where n.tenant_id = %s and n.id = %s for no key update of i",
            (ctx.tenant_id, item_id),
        )
        row = await self._row(session, ctx, item_id, lock=True)
        workspace = await access.require(
            session, ctx, row["account_id"], "inbox item",
            _see(row["visibility"] == "private"), ("mention.manage", *need),
        )
        if seen is None or row["updated_at"] != seen:
            raise access.changed()
        return row, workspace

    async def _change(
        self, ctx: Context, option_id: str, item_id, seen: datetime, action: str,
        assignments: str, params: tuple, check=None,
    ) -> InboxItem:
        database = access.database_of(self._database, option_id)

        async def work(session):
            row, workspace = await self._locked(session, ctx, item_id, seen)
            if check is not None:
                await check(session, row)
            await session.execute(
                f"update conv_inbox_items set {assignments} where tenant_id = %s and id = %s",
                (*params, ctx.tenant_id, item_id),
            )
            await access.audit(session, ctx, workspace, action, "inbox_item", item_id)
            return _about(await self._row(session, ctx, item_id))

        return await database.transaction(ctx, work)

    async def assign(
        self, ctx: Context, item_id: InboxItemId, member_id: MemberId | None, seen: datetime,
    ) -> InboxItem:
        """Assign the item to a member who may see it, or clear the assignee."""

        async def may_take(session, row):
            if member_id is None:
                return
            for permission in _see(row["visibility"] == "private"):
                held = await session.fetch_value(
                    f"select {access.MAY} from conv_accounts a "
                    "where a.tenant_id = %s and a.id = %s",
                    (member_id, permission, ctx.tenant_id, row["account_id"]),
                )
                if held is not True:
                    raise access.refused(
                        "assignee", "That member may not see this item.",
                        "لا يحق لهذا العضو رؤية هذا العنصر.",
                    )

        status = InboxStatus.OPEN if member_id is None else InboxStatus.ASSIGNED
        return await self._change(
            ctx, "conversations.inbox.assign", item_id, seen, "inbox.assign",
            "assignee_id = %s, status = %s, snoozed_until = null", (member_id, status.value),
            may_take,
        )

    async def set_status(
        self, ctx: Context, item_id: InboxItemId, status: InboxStatus, seen: datetime,
    ) -> InboxItem:
        """Mark the item handled, ignored or open."""
        if status not in _BY_HAND:
            raise access.refused(
                "status", "Set open, handled or ignored here.",
                "يُضبط هنا: مفتوح أو معالَج أو متجاهَل فقط.",
            )
        return await self._change(
            ctx, "conversations.inbox.status", item_id, seen, "inbox.status",
            "status = %s, snoozed_until = null", (status.value,),
        )

    async def snooze(
        self, ctx: Context, item_id: InboxItemId, until: datetime, seen: datetime,
    ) -> InboxItem:
        """Hide the item until *until*. The inbox job brings it back."""
        if until is None or until.tzinfo is None or until <= datetime.now(timezone.utc):
            raise access.refused(
                "time", "Choose a time in the future, with its zone.",
                "اختر وقتاً في المستقبل مع منطقته الزمنية.",
            )
        return await self._change(
            ctx, "conversations.inbox.snooze", item_id, seen, "inbox.snooze",
            "status = 'snoozed', snoozed_until = %s", (until,),
        )

    async def label(
        self, ctx: Context, item_id: InboxItemId, labels: tuple[str, ...], seen: datetime,
    ) -> InboxItem:
        """Replace the item's labels."""
        clean = list(dict.fromkeys(label.strip() for label in labels if label.strip()))
        if len(clean) > _MOST_LABELS or any(len(label) > _LABEL_LENGTH for label in clean):
            raise access.refused(
                "labels", "At most 20 labels of 40 characters.",
                "20 وسماً على الأكثر، كل منها 40 حرفاً.",
            )
        return await self._change(
            ctx, "conversations.inbox.label", item_id, seen, "inbox.label",
            "labels = %s", (clean,),
        )

    async def escalate(
        self, ctx: Context, item_id: InboxItemId, reason: str, seen: datetime,
    ) -> InboxItem:
        """Raise the item to a person. The reason is stored on the item."""
        said = (reason or "").strip()[:_REASON_LENGTH]
        if not said:
            raise access.refused("reason", "Say why.", "اذكر السبب.")
        return await self._change(
            ctx, "conversations.inbox.escalate", item_id, seen, "inbox.escalate",
            "status = 'escalated', snoozed_until = null, priority = greatest(priority, 1), "
            "escalation_reason = %s", (said,),
        )

    async def dismiss(
        self, ctx: Context, interaction_id: InteractionId, seen: datetime | None = None,
    ) -> InboxItem:
        """Dismiss the interaction. Its item becomes ignored, and private text is released.

        Private words with a valid consent stay, by the release's own rule.
        """
        database = access.database_of(self._database, "conversations.inbox.dismiss")

        async def work(session):
            item_id = await session.fetch_value(
                "select id from conv_inbox_items where tenant_id = %s and interaction_id = %s",
                (ctx.tenant_id, interaction_id),
            )
            if item_id is None:
                raise access.missing("inbox item")
            _, workspace = await self._locked(session, ctx, item_id, seen)
            await session.execute(
                "update conv_inbox_items set status = 'ignored', snoozed_until = null "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, item_id),
            )
            await session.execute(
                "select kazsocial_release_interaction_text(%s, %s)",
                (ctx.tenant_id, interaction_id),
            )
            await access.audit(session, ctx, workspace, "inbox.dismiss", "inbox_item", item_id)
            return _about(await self._row(session, ctx, item_id))

        return await database.transaction(ctx, work)

    # -- answering -------------------------------------------------------------

    async def draft_reply(
        self, ctx: Context, interaction_id: InteractionId, *, text: str = "",
        language: str = "und",
    ) -> DraftId:
        """Open a draft that replies to this interaction. Nothing is sent."""
        database = access.database_of(self._database, "conversations.inbox.reply")

        async def work(session):
            return await self._write_reply(session, ctx, interaction_id, text, language)

        return await database.transaction(ctx, work)

    async def _write_reply(self, session, ctx, interaction_id, text: str, language: str, *need):
        found = await self._interaction(session, ctx, interaction_id, "draft.create", *need)
        if found["deleted_on_network_at"] is not None or found["source_erased_at"] is not None:
            raise access.refused(
                "source_gone", "What this would answer is gone.", "ما كان الرد سيجيبه قد أزيل.",
            )
        private = found["visibility"] == "private"
        member = access.member_of(ctx, "draft.create")
        now = datetime.now(timezone.utc)
        draft = Draft(
            id=DraftId(new_id()), account_id=found["account_id"],
            action=SEND_PRIVATE if private else REPLY,
            state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction_id,
            conversation_id=found["conversation_id"], created_by=member,
        )
        first = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=text, language=language,
            written_at=now, written_by=member,
        )
        await write_draft(session, ctx, self._registries, draft, first)
        await access.audit(
            session, ctx, found["workspace_id"], "draft.create", "draft", draft.id,
        )
        return draft.id

    async def answer(
        self, ctx: Context, item_id: InboxItemId, text: str, language: str, seen: datetime,
    ) -> tuple[DraftId, object]:
        """A member's own words, sent only by the flow's reply.

        The item is taken and the draft stored first, so a second member with
        the older ``seen`` is refused. The result is what the flow returned:
        sent, or waiting for approval. What the send raises is raised, and an
        unknown outcome is not tried again.
        """
        if self._send is None:
            raise NotWired("conversations.inbox.answer")
        database = access.database_of(self._database, "conversations.inbox.answer")
        if not (text or "").strip():
            raise access.refused("empty", "Write the answer.", "اكتب الرد.")

        async def work(session):
            row = await self._row(session, ctx, item_id)
            send_right = "dm.send" if row["visibility"] == "private" else "reply.publish"
            _, workspace = await self._locked(session, ctx, item_id, seen, send_right)
            interaction_id = row["interaction_id"]
            busy = await session.fetch_value(
                "select exists (select 1 from conv_drafts d "
                "left join conv_publications p on p.tenant_id = d.tenant_id and p.draft_id = d.id "
                "where d.tenant_id = %s and d.in_reply_to_id = %s "
                "and (d.state in ('submitted', 'approved', 'scheduled') "
                "or p.state in ('pending', 'outcome_unknown')))",
                (ctx.tenant_id, interaction_id),
            )
            if busy:
                raise access.refused(
                    "in_progress",
                    "An answer is already waiting or its outcome is not known.",
                    "يوجد رد ينتظر بالفعل أو لم تُعرف نتيجته.",
                )
            draft_id = await self._write_reply(
                session, ctx, interaction_id, text, language, send_right,
            )
            await session.execute(
                "update conv_inbox_items set status = 'assigned', assignee_id = %s, "
                "snoozed_until = null where tenant_id = %s and id = %s",
                (ctx.actor.id, ctx.tenant_id, item_id),
            )
            await access.audit(session, ctx, workspace, "inbox.answer", "inbox_item", item_id)
            return interaction_id, draft_id

        interaction_id, draft_id = await database.transaction(ctx, work)
        return draft_id, await self._send(ctx, interaction_id, draft_id)
