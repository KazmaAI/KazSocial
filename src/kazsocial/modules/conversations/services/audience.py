"""The people an account knows, for staff: found by name or handle, and one person.

What is shown is what the network and the person's own messages say. Nothing is
inferred and nobody is scored. A private message is never read here: only that
there is a private conversation, which is read, and audited, on its own screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotPermitted
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    NetworkPersonId,
    ThreadMessage,
)
from kazsocial.modules.conversations.services import access, exchange

#: How many names are folded at a time.
_BATCH = 500
#: How many of a person's public messages and private conversations are shown.
_SHOWN = 20


@dataclass(frozen=True, slots=True)
class PersonRow:
    id: NetworkPersonId
    network: str
    handle: str
    display_name: str
    last_seen: datetime
    blocked_us: bool
    restricted: bool


@dataclass(frozen=True, slots=True)
class PrivateRef:
    id: str
    status: str
    last_activity_at: datetime


@dataclass(frozen=True, slots=True)
class PersonView:
    person: PersonRow
    account_id: ConnectedAccountId
    external_user_id: str
    language: str | None
    first_seen: datetime
    #: The person asked for private messages to stop.
    opted_out: bool
    #: None when the member may not see them.
    messages: tuple[ThreadMessage, ...] | None
    conversations: tuple[PrivateRef, ...] | None


async def _fold_names(session, ctx: Context, account_id) -> None:
    """Folds the names written since the last search. A change of name clears the folded
    words, so the one normaliser is the only thing that writes them."""
    while True:
        rows = await session.fetch_all(
            "select id, handle, display_name from conv_people where tenant_id = %s "
            "and account_id = %s and search_folded is null limit %s",
            (ctx.tenant_id, account_id, _BATCH))
        for row in rows:
            name = row["display_name"] or ""
            await session.execute(
                "update conv_people set search_folded = %s where tenant_id = %s and id = %s "
                "and handle = %s and coalesce(display_name, '') = %s",
                (f"{fold(row['handle'])}\n{fold(name)}", ctx.tenant_id, row["id"],
                 row["handle"], name))
        if len(rows) < _BATCH:
            return


def _row(row) -> PersonRow:
    return PersonRow(
        NetworkPersonId(row["id"]), str(row["network"]), str(row["handle"]),
        str(row["display_name"] or ""), row["last_seen"], bool(row["blocked_us"]),
        bool(row["restricted"]))


class AudienceService:
    """Each method asks ``audience.view`` on the person's account."""

    def __init__(self, database=None) -> None:
        self._database = database

    async def may_open(self, ctx: Context) -> None:
        """Refused to who holds ``audience.view`` on no account: the menu asks this."""
        database = access.database_of(self._database, "conversations.people.list")
        member = access.member_of(ctx, "audience.view")

        async def work(session):
            return await session.fetch_value(
                f"select exists (select 1 from conv_accounts a where a.tenant_id = %s "
                f"and {access.MAY})", (ctx.tenant_id, member, "audience.view"))

        if await database.transaction(ctx, work) is not True:
            raise NotPermitted("audience.view")

    async def list(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, query: str = "",
    ) -> PageOf[PersonRow]:
        """One account's people, newest first; with *query*, those whose name or handle holds it."""
        database = access.database_of(self._database, "conversations.people.list")
        limit = min(max(page.limit, 1), exchange.MOST)
        start = int(page.cursor) if (page.cursor or "").isdigit() else 0
        wanted = fold(query.strip().lstrip("@"))
        literal = wanted.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

        async def work(session):
            await access.require(session, ctx, account_id, "account", ("audience.view",))
            if wanted:
                await _fold_names(session, ctx, account_id)
            return await session.fetch_all(
                "select id, network, handle, display_name, last_seen, blocked_us, restricted "
                "from conv_people where tenant_id = %s and account_id = %s "
                "and deleted_on_network_at is null "
                + ("and search_folded like %s " if wanted else "")
                + "order by last_seen desc, id limit %s offset %s",
                (ctx.tenant_id, account_id, *((f"%{literal}%",) if wanted else ()),
                 limit + 1, start),
            )

        rows = await database.transaction(ctx, work)
        after = str(start + limit) if len(rows) > limit else None
        return PageOf(tuple(_row(r) for r in rows[:limit]), after)

    async def person(self, ctx: Context, person_id: NetworkPersonId) -> PersonView:
        """One person, with what the member may see of their messages."""
        database = access.database_of(self._database, "conversations.people.get")

        async def work(session):
            row = await session.fetch_one(
                "select * from conv_people where tenant_id = %s and id = %s "
                "and deleted_on_network_at is null", (ctx.tenant_id, person_id))
            if row is None:
                raise access.missing("person")
            account = row["account_id"]
            await access.require(session, ctx, account, "person", ("audience.view",))
            opted_out = await session.fetch_value(
                "select kazsocial_person_opted_out(%s, %s)", (ctx.tenant_id, person_id))
            member = access.member_of(ctx, "audience.view")
            may = await session.fetch_one(
                f"select {access.MAY} as public, {access.MAY} as private from conv_accounts a "
                "where a.tenant_id = %s and a.id = %s",
                (member, "mention.view", member, "dm.view", ctx.tenant_id, account))
            messages = conversations = None
            # A restricted person's words are kept and not used.
            if may["public"] is True and not row["restricted"]:
                found = await session.fetch_all(
                    "select id from conv_interactions where tenant_id = %s and person_id = %s "
                    "and visibility <> 'private' order by occurred_at desc, id desc limit %s",
                    (ctx.tenant_id, person_id, _SHOWN))
                messages = await exchange.inbound(session, ctx, [r["id"] for r in found])
                messages = tuple(sorted(messages, key=lambda m: (m.at, str(m.id)), reverse=True))
            if may["private"] is True:
                threads = await session.fetch_all(
                    "select t.id, t.status, t.last_activity_at from conv_threads t "
                    "where t.tenant_id = %s and t.visibility = 'private' and exists ("
                    "select 1 from conv_interactions i where i.tenant_id = t.tenant_id "
                    "and i.conversation_id = t.id and i.person_id = %s) "
                    "order by t.last_activity_at desc, t.id desc limit %s",
                    (ctx.tenant_id, person_id, _SHOWN))
                conversations = tuple(
                    PrivateRef(str(t["id"]), str(t["status"]), t["last_activity_at"])
                    for t in threads)
            return PersonView(
                _row(row), ConnectedAccountId(account), str(row["external_user_id"]),
                row["language"], row["first_seen"], bool(opted_out), messages, conversations)

        return await database.transaction(ctx, work)
