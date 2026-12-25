"""Drafts and publications every network shares.

What the staff's inbox needs works: list, read, write, a new version, the
history, withdraw, delete and state. Submitting asks the approval service.
Scheduling, publishing and restoring stay stubs. Nothing here sends.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, PolicyRefused, not_wired
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.adapters.store_sql import _draft, _publication, _version
from kazsocial.modules.conversations.kinds import require_stored_action
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    Publication,
    PublicationId,
    PublicationState,
)
from kazsocial.modules.conversations.services import access

_MOST_PER_PAGE = 200
#: A draft in one of these takes a new version.
_EDITABLE = (DraftState.DRAFTING, DraftState.SUBMITTED, DraftState.APPROVED, DraftState.REJECTED)
#: Whether the draft ``d`` holds words of a private conversation.
_PRIVATE = (
    "(d.action = 'conversations.send_private' or exists (select 1 from conv_interactions i "
    "where i.tenant_id = d.tenant_id and i.id = d.in_reply_to_id and i.visibility = 'private') "
    "or exists (select 1 from conv_threads t where t.tenant_id = d.tenant_id "
    "and t.id = d.conversation_id and t.visibility = 'private'))"
)


@dataclass(frozen=True, slots=True)
class ReadVersion(DraftVersion):
    """A version as read: words that are gone say why."""

    #: erased or removed, or "" when the words are there. Never stored.
    taken: str = ""


@dataclass(frozen=True, slots=True)
class DraftRecord:
    """A draft with its versions, oldest first."""

    draft: Draft
    versions: tuple[ReadVersion, ...]


def _marked(row, erased: bool) -> ReadVersion:
    """A version with no words says they were taken."""
    version = _version(row)
    taken = "" if version.text else ("erased" if erased else "removed")
    return ReadVersion(
        **{field.name: getattr(version, field.name) for field in fields(version)}, taken=taken,
    )


async def read_records(
    session, ctx: Context, conversation_id, ids: list, *, private: bool,
) -> tuple[tuple[DraftRecord, ...], tuple[Publication, ...]]:
    """What was drafted and published in a conversation or in reply to *ids*.

    The caller has checked the right. Private drafts come only with *private*.
    """
    rows = await session.fetch_all(
        f"select d.*, {_PRIVATE} as private from conv_drafts d where d.tenant_id = %s "
        "and (d.conversation_id = %s or d.in_reply_to_id = any(%s::uuid[])) "
        "order by d.created_at, d.id limit %s",
        (ctx.tenant_id, conversation_id, ids, _MOST_PER_PAGE),
    )
    rows = [row for row in rows if private or not row["private"]]
    if not rows:
        return (), ()
    found = [row["id"] for row in rows]
    versions = await session.fetch_all(
        "select * from conv_draft_versions where tenant_id = %s and draft_id = any(%s) "
        "order by draft_id, number",
        (ctx.tenant_id, found),
    )
    publications = await session.fetch_all(
        "select * from conv_publications where tenant_id = %s and draft_id = any(%s) "
        "order by created_at, id",
        (ctx.tenant_id, found),
    )
    records = tuple(
        DraftRecord(_draft(row), tuple(
            _marked(v, row["source_erased_at"] is not None)
            for v in versions if v["draft_id"] == row["id"]
        ))
        for row in rows
    )
    return records, tuple(_publication(row) for row in publications)


async def _insert_version(session, ctx: Context, version: DraftVersion) -> None:
    await session.execute(
        "insert into conv_draft_versions (id, tenant_id, draft_id, number, text, language, "
        "written_at, written_by, by_agent, extras, note, source_revision) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
        (version.id, ctx.tenant_id, version.draft_id, version.number, version.text,
         version.language, version.written_at, version.written_by, version.by_agent,
         json.dumps(dict(version.extras)), version.note, version.source_revision),
    )


async def write_draft(
    session, ctx: Context, registries, draft: Draft, first: DraftVersion,
) -> None:
    """A new draft and its first version, in the caller's transaction."""
    require_stored_action(registries, draft)
    await session.execute(
        "insert into conv_drafts (id, tenant_id, account_id, action, state, current_version, "
        "in_reply_to_id, conversation_id, created_by, created_at) "
        "values (%s, %s, %s, %s, 'drafting', 1, %s, %s, %s, %s)",
        (draft.id, ctx.tenant_id, draft.account_id, draft.action, draft.in_reply_to,
         draft.conversation_id, draft.created_by, draft.created_at),
    )
    await _insert_version(session, ctx, first)


class DraftService:
    """List, read, write, revise, withdraw and delete a draft. The network sends it."""

    def __init__(
        self, store: ConversationStorePort, registries: object | None = None, database=None,
        approvals=None, flows=None,
    ) -> None:
        self._store = store
        self._registries = registries
        self._database = database
        #: The approval service: ``request(ctx, action, "draft", id, summary, risk, account)``.
        self._approvals = approvals
        #: ``FlowService``: what sends an approved draft. None in a setup without it.
        self._flows = flows

    async def _row(
        self, session, ctx: Context, draft_id, *need: str, lock: bool = False,
    ) -> tuple[dict, object]:
        """The draft and its workspace, when the member may see it and holds *need*."""
        row = await session.fetch_one(
            f"select d.*, {_PRIVATE} as private from conv_drafts d "
            "where d.tenant_id = %s and d.id = %s" + (" for update of d" if lock else ""),
            (ctx.tenant_id, draft_id),
        )
        if row is None:
            raise access.missing("draft")
        see = ("draft.view", "dm.view") if row["private"] else ("draft.view",)
        workspace = await access.require(session, ctx, row["account_id"], "draft", see, need)
        return row, workspace

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, *,
        states: frozenset[DraftState] = frozenset(),
    ) -> PageOf[Draft]:
        """Drafts, newest first, without words. Private ones only with ``dm.view``."""
        database = access.database_of(self._database, "conversations.draft.list")
        limit = min(max(page.limit, 1), _MOST_PER_PAGE)

        async def work(session):
            member = access.member_of(ctx, "draft.view")
            await access.require(session, ctx, account_id, "account", ("draft.view",))
            where = (
                "from conv_drafts d join conv_accounts a on a.tenant_id = d.tenant_id "
                "and a.id = d.account_id where d.tenant_id = %s and d.account_id = %s "
                f"and (not {_PRIVATE} or {access.MAY})"
            )
            params: list = [ctx.tenant_id, account_id, member, "dm.view"]
            if states:
                where += " and d.state = any(%s)"
                params.append(sorted(state.value for state in states))
            if page.cursor:
                at, _, found = page.cursor.partition("|")
                where += " and (d.created_at, d.id) < (%s, %s)"
                params += [datetime.fromisoformat(at), found]
            return await session.fetch_all(
                f"select d.* {where} order by d.created_at desc, d.id desc limit %s",
                (*params, limit + 1),
            )

        rows = await database.transaction(ctx, work)
        kept = rows[:limit]
        after = None
        if len(rows) > limit:
            after = f"{kept[-1]['created_at'].isoformat()}|{kept[-1]['id']}"
        return PageOf(tuple(_draft(row) for row in kept), after)

    async def get(self, ctx: Context, draft_id: DraftId) -> Draft:
        """One draft, without words."""
        database = access.database_of(self._database, "conversations.draft.get")

        async def work(session):
            row, _ = await self._row(session, ctx, draft_id)
            return _draft(row)

        return await database.transaction(ctx, work)

    async def create(self, ctx: Context, draft: Draft, first: DraftVersion) -> Draft:
        """A new draft and its first version, written by this member.

        The account, the action, what it answers and the wording are taken from
        the arguments. The state, the author and the number are set here.
        """
        require_stored_action(self._registries, draft)
        database = access.database_of(self._database, "conversations.draft.create")

        async def work(session):
            member = access.member_of(ctx, "draft.create")
            private = draft.action == "conversations.send_private"
            for table, ref in (("conv_interactions", draft.in_reply_to),
                               ("conv_threads", draft.conversation_id)):
                if ref is None:
                    continue
                found = await session.fetch_one(
                    f"select account_id, visibility from {table} "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, ref),
                )
                if found is None or found["account_id"] != draft.account_id:
                    raise access.missing("conversation")
                private = private or found["visibility"] == "private"
            see = ("draft.view", "dm.view") if private else ("draft.view",)
            workspace = await access.require(
                session, ctx, draft.account_id, "account", see, ("draft.create",),
            )
            now = datetime.now(timezone.utc)
            stored = replace(
                draft, state=DraftState.DRAFTING, current_version=1, created_by=member,
                created_at=now,
            )
            version = replace(
                first, draft_id=draft.id, number=1, written_at=now, written_by=member,
                by_agent=False, source_revision=None,
            )
            await write_draft(session, ctx, self._registries, stored, version)
            await access.audit(session, ctx, workspace, "draft.create", "draft", draft.id)
            return stored

        return await database.transaction(ctx, work)

    async def edit(self, ctx: Context, version: DraftVersion) -> DraftVersion:
        """A new version. Its number is the one after the version the member read.

        A different number is refused, so a later writer does not replace an
        earlier one. Approvals of the old words end by the database's own rule.
        """
        database = access.database_of(self._database, "conversations.draft.edit")

        async def work(session):
            row, workspace = await self._row(
                session, ctx, version.draft_id, "draft.edit", lock=True,
            )
            if version.number != row["current_version"] + 1:
                raise access.changed()
            if DraftState(row["state"]) not in _EDITABLE or row["source_erased_at"] is not None:
                raise access.refused(
                    "state", "This draft takes no new version.", "هذه المسودة لا تقبل نسخة جديدة.",
                )
            stored = replace(
                version, written_at=datetime.now(timezone.utc), written_by=ctx.actor.id,
                by_agent=False, source_revision=None,
            )
            await _insert_version(session, ctx, stored)
            await session.execute(
                "update conv_drafts set current_version = %s, state = 'drafting' "
                "where tenant_id = %s and id = %s",
                (stored.number, ctx.tenant_id, stored.draft_id),
            )
            await access.audit(session, ctx, workspace, "draft.edit", "draft", stored.draft_id)
            return stored

        return await database.transaction(ctx, work)

    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[ReadVersion, ...]:
        """Every version, oldest first. A private draft's reading is audited."""
        database = access.database_of(self._database, "conversations.draft.versions")

        async def work(session):
            row, workspace = await self._row(session, ctx, draft_id)
            found = await session.fetch_all(
                "select * from conv_draft_versions where tenant_id = %s and draft_id = %s "
                "order by number",
                (ctx.tenant_id, draft_id),
            )
            if row["private"]:
                await access.audit(session, ctx, workspace, "private.read", "draft", draft_id)
            return tuple(_marked(v, row["source_erased_at"] is not None) for v in found)

        return await database.transaction(ctx, work)

    async def restore(self, ctx: Context, draft_id: DraftId, number: int) -> DraftVersion:
        """Copy an earlier version in as the newest version."""
        not_wired("conversations.draft.restore")

    async def submit(
        self, ctx: Context, draft_id: DraftId, send_at: datetime | None = None,
    ) -> UUID:
        """Send the draft for approval. The result is the approval request id.

        With ``flows`` a reply goes by the flows' own send path: the card, the
        send after approval, not before *send_at*, and the telling. Without it
        only a request is opened, and no time can be chosen. What either raises
        leaves the draft as it was.
        """
        if self._approvals is None or (send_at is not None and self._flows is None):
            raise NotWired("conversations.draft.submit")
        database = access.database_of(self._database, "conversations.draft.submit")

        async def check(session):
            row, workspace = await self._row(session, ctx, draft_id, "draft.edit")
            words = await session.fetch_value(
                "select text from conv_draft_versions where tenant_id = %s and draft_id = %s "
                "and number = %s",
                (ctx.tenant_id, draft_id, row["current_version"]),
            )
            if (row["state"] not in ("drafting", "rejected")
                    or row["source_erased_at"] is not None or not (words or "").strip()):
                raise access.refused(
                    "state", "This draft cannot be submitted.",
                    "لا يمكن إرسال هذه المسودة للموافقة.",
                )
            return row, workspace

        row, workspace = await database.transaction(ctx, check)
        summary = "A private reply is waiting." if row["private"] else "A draft is waiting."
        if self._flows is not None:
            request_id = await self._flows.submit_reply(ctx, draft_id, send_at)
        else:
            request_id = (await self._approvals.request(
                ctx, row["action"], "draft", draft_id, summary, "high", row["account_id"],
            )).id

        async def mark(session):
            # A version written meanwhile has ended the request already.
            await session.execute(
                "update conv_drafts set state = 'submitted' where tenant_id = %s and id = %s "
                "and current_version = %s and state in ('drafting', 'rejected')",
                (ctx.tenant_id, draft_id, row["current_version"]),
            )
            await access.audit(session, ctx, workspace, "draft.submit", "draft", draft_id)

        await database.transaction(ctx, mark)
        return request_id

    async def schedule(self, ctx: Context, draft_id: DraftId, at: datetime) -> None:
        """Change the time of a submitted reply, until it begins."""
        if self._flows is None:
            raise NotWired("conversations.draft.schedule")
        await self._edit_right(ctx, draft_id, "draft.schedule")
        await self._flows.set_send_time(ctx, draft_id, at)

    async def unschedule(self, ctx: Context, draft_id: DraftId) -> None:
        """Take a submitted reply back before its time: nothing is sent."""
        if self._flows is None:
            raise NotWired("conversations.draft.unschedule")
        await self._edit_right(ctx, draft_id, "draft.unschedule")
        await self._flows.take_back(ctx, draft_id)

        async def work(session):
            await session.execute(
                "update conv_drafts set state = 'drafting' "
                "where tenant_id = %s and id = %s and state = 'submitted'",
                (ctx.tenant_id, draft_id),
            )

        await access.database_of(self._database, "conversations.draft.unschedule").transaction(
            ctx, work)

    async def _edit_right(self, ctx: Context, draft_id, what: str) -> None:
        database = access.database_of(self._database, f"conversations.{what}")

        async def work(session):
            _, workspace = await self._row(session, ctx, draft_id, "draft.edit")
            await access.audit(session, ctx, workspace, what, "draft", draft_id)

        await database.transaction(ctx, work)

    async def _not_leaving(self, session, ctx: Context, draft_id) -> None:
        """Refuse while a send of this draft is under way or its outcome is unknown."""
        if await session.fetch_value(
            "select exists (select 1 from conv_publications where tenant_id = %s "
            "and draft_id = %s and state in ('pending', 'outcome_unknown'))",
            (ctx.tenant_id, draft_id),
        ):
            raise access.refused(
                "in_progress", "A send of this draft is not finished.",
                "لم يكتمل إرسال هذه المسودة.",
            )

    async def withdraw(self, ctx: Context, draft_id: DraftId) -> None:
        """Stop the draft. The row stays, with state discarded.

        ``superseded_at`` ends its approval requests that no send has claimed.
        """
        database = access.database_of(self._database, "conversations.draft.withdraw")

        async def work(session):
            row, workspace = await self._row(session, ctx, draft_id, "draft.edit", lock=True)
            if row["state"] == "published":
                raise access.refused("state", "It was already published.", "سبق نشرها.")
            await self._not_leaving(session, ctx, draft_id)
            await session.execute(
                "update conv_drafts set state = 'discarded', "
                "superseded_at = coalesce(superseded_at, now()) where tenant_id = %s and id = %s",
                (ctx.tenant_id, draft_id),
            )
            await access.audit(session, ctx, workspace, "draft.withdraw", "draft", draft_id)

        await database.transaction(ctx, work)

    async def delete(self, ctx: Context, draft_id: DraftId) -> None:
        """Remove the draft and its versions. Its publication and its agent run stay."""
        database = access.database_of(self._database, "conversations.draft.delete")

        async def work(session):
            _, workspace = await self._row(session, ctx, draft_id, "draft.delete", lock=True)
            await self._not_leaving(session, ctx, draft_id)
            if await session.fetch_value(
                "select kazsocial_legal_hold_keeps(%s, 'drafts', "
                "kazsocial_draft_subject_digest(%s, %s))",
                (ctx.tenant_id, ctx.tenant_id, draft_id),
            ):
                raise access.refused(
                    "legal_hold", "A legal hold keeps this draft.", "حجز قانوني يُبقي هذه المسودة.",
                )
            # First: an open approval request lets go of a superseded draft only.
            await session.execute(
                "update conv_drafts set superseded_at = coalesce(superseded_at, now()) "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, draft_id),
            )
            await session.execute(
                "delete from conv_drafts where tenant_id = %s and id = %s",
                (ctx.tenant_id, draft_id),
            )
            await access.audit(session, ctx, workspace, "draft.delete", "draft", draft_id)

        await database.transaction(ctx, work)

    async def publish(self, ctx: Context, draft_id: DraftId) -> PublicationId:
        """Record the publication. The network sends it after a permit."""
        not_wired("conversations.draft.publish")

    async def set_state(self, ctx: Context, draft_id: DraftId, state: DraftState) -> None:
        """The two moves a member makes by hand: discard, or reopen a rejected draft.

        Submitted, approved, scheduled and published are what the approval, the
        schedule and the send say, never a member's word.
        """
        database = access.database_of(self._database, "conversations.draft.state")
        if state is DraftState.DISCARDED:
            await self.withdraw(ctx, draft_id)
            return
        if state is not DraftState.DRAFTING:
            raise PolicyRefused(
                "A member does not set this state. لا يضبط العضو هذه الحالة.",
                policy_id="conversations.draft.state",
            )

        async def work(session):
            row, workspace = await self._row(session, ctx, draft_id, "draft.edit", lock=True)
            if row["state"] != "rejected":
                raise access.refused(
                    "state", "Only a rejected draft is reopened.", "يُعاد فتح المرفوضة فقط.",
                )
            await session.execute(
                "update conv_drafts set state = 'drafting' where tenant_id = %s and id = %s",
                (ctx.tenant_id, draft_id),
            )
            await access.audit(session, ctx, workspace, "draft.state", "draft", draft_id)

        await database.transaction(ctx, work)

    async def publication(self, ctx: Context, publication_id: PublicationId) -> Publication:
        """One publication, when the member sees the account's posts."""
        database = access.database_of(self._database, "conversations.publication.get")

        async def work(session):
            row = await session.fetch_one(
                "select * from conv_publications where tenant_id = %s and id = %s",
                (ctx.tenant_id, publication_id),
            )
            if row is None:
                raise access.missing("publication")
            await access.require(session, ctx, row["account_id"], "publication", ("post.view",))
            return _publication(row)

        return await database.transaction(ctx, work)

    async def publications(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, *,
        states: frozenset[PublicationState] = frozenset(),
    ) -> PageOf[Publication]:
        """Publications, newest first. Every state when *states* is empty."""
        database = access.database_of(self._database, "conversations.publication.list")
        limit = min(max(page.limit, 1), _MOST_PER_PAGE)

        async def work(session):
            await access.require(session, ctx, account_id, "account", ("post.view",))
            where, params = "where tenant_id = %s and account_id = %s", [ctx.tenant_id, account_id]
            if states:
                where += " and state = any(%s)"
                params.append(sorted(state.value for state in states))
            if page.cursor:
                at, _, found = page.cursor.partition("|")
                where += " and (created_at, id) < (%s, %s)"
                params += [datetime.fromisoformat(at), found]
            return await session.fetch_all(
                f"select * from conv_publications {where} "
                "order by created_at desc, id desc limit %s",
                (*params, limit + 1),
            )

        rows = await database.transaction(ctx, work)
        kept = rows[:limit]
        after = None
        if len(rows) > limit:
            after = f"{kept[-1]['created_at'].isoformat()}|{kept[-1]['id']}"
        return PageOf(tuple(_publication(row) for row in kept), after)
