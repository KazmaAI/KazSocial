"""The approval desks of each organisation."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from kazsocial.kernel.errors import NotWired, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.conversations.ports import DraftVersion, utf16_units

logger = logging.getLogger(__name__)


class DeskDirectory:
    """The runtime's desks, one per stored chat connection, found by organisation.

    A request belongs to the organisation, not to one desk: it is opened once,
    and its cards go to every eligible reviewer through the connection where
    that reviewer is linked, across every active connection. A desk is chosen
    by the account's workspace only when a request is opened. The connections
    are read from storage on every call, so one added or disabled while
    running takes effect without a restart. No active connection is a readable
    refusal, never silence.
    """

    def __init__(
        self, database, conversations, adapters, opener, executed, *,
        registries=None, effects=None, wake=None,
    ) -> None:
        self._database = database
        self._conversations = conversations
        self._adapters = adapters
        self._opener = opener
        self._executed = executed
        self._registries = registries
        self._effects = effects
        self._wake = wake
        self._cards_changed = None
        self._desks: dict[str, ApprovalDesk] = {}
        self._owners: dict[str, str] = {}

    @property
    def desks(self) -> dict[str, ApprovalDesk]:
        """The desks built so far, by connection id."""
        return self._desks

    def seed(self, connection: ChannelConnection) -> ApprovalDesk:
        """A connection the caller supplied, before storage has it."""
        return self._bind(connection, owner=None)

    async def for_connection(self, ctx, connection: ChannelConnection) -> ApprovalDesk:
        """The desk of one routed connection (its store already read it for this organisation)."""
        return self._bind(connection, owner=str(ctx.tenant_id))

    def set_cards_changed(self, callback) -> None:
        """Every desk, now and later, tells the flow loop that reviewers changed."""
        self._cards_changed = callback
        for desk in self._desks.values():
            desk._cards_changed = callback

    async def _limit(self, ctx, draft_id) -> int | None:
        """The longest text the draft's network says it takes."""
        draft = await self._conversations.get_draft(ctx, draft_id)
        return await self._limit_of(ctx, draft.account_id)

    async def _length(self, ctx, draft_id, text: str) -> int:
        """*text* for this draft's network, in the units of ``_limit``."""
        draft = await self._conversations.get_draft(ctx, draft_id)
        return await self._length_of(ctx, draft.account_id, text)

    async def _network_of(self, ctx, account_id):
        account = await self._conversations.get_account(ctx, account_id)
        return account, self._adapters.network(str(account.network))

    async def _limit_of(self, ctx, account_id) -> int | None:
        account, network = await self._network_of(ctx, account_id)
        return (await network.capabilities(ctx, account.id)).max_text_length

    async def _length_of(self, ctx, account_id, text: str) -> int:
        """The network's own count; UTF-16 units where it gives none."""
        _, network = await self._network_of(ctx, account_id)
        try:
            return await network.text_length(ctx, text)
        except NotWired:
            return utf16_units(text)

    async def _revise(self, ctx, draft_id, expected: int, text: str, member_id) -> int | None:
        """A member's words as the draft's next version; None when it has moved on.

        ``(draft_id, number)`` is unique, so of two edits of one version only one is stored.
        """
        draft = await self._conversations.get_draft(ctx, draft_id)
        if draft.current_version != expected:
            return None
        old = next(
            item for item in await self._conversations.versions(ctx, draft_id)
            if item.number == expected
        )
        await self._conversations.add_version(ctx, DraftVersion(
            id=new_id(), draft_id=draft_id, number=expected + 1, text=text,
            language=old.language, written_at=datetime.now(timezone.utc),
            written_by=member_id, by_agent=False, extras=old.extras,
        ))
        return expected + 1

    def _bind(self, connection: ChannelConnection, owner: str | None) -> ApprovalDesk:
        key = str(connection.id)
        desk = self._desks.get(key)
        if desk is None:
            # The desk asks the adapters when it needs one, so a connection whose
            # adapter is missing fails alone, not every desk with it.
            desk = self._new_desk()
            self._desks[key] = desk
        desk.connection = connection
        if owner is not None:
            self._owners[key] = owner
        return desk

    def _new_desk(self) -> ApprovalDesk:
        desk = ApprovalDesk(
            self._database, None,
            self._opener, self._executed,
            adapters=self._adapters, registries=self._registries,
            effects=self._effects, wake=self._wake, revise=self._revise,
            limit=self._limit, length=self._length,
        )
        desk._cards_changed = self._cards_changed
        return desk

    async def _stored(self, ctx) -> tuple[ApprovalDesk, ...]:
        """This organisation's active connections, read now."""
        from kazsocial.modules.channels.adapters.store_postgres import (
            CONNECTION_COLUMNS,
            connection_from_row,
        )

        transaction = getattr(self._database, "transaction", None)
        if transaction is None:
            return tuple(self._desks.values())

        async def work(session):
            return await session.fetch_all(
                f"select {CONNECTION_COLUMNS} from channel_connections "
                "where tenant_id = %s and status = 'active' order by created_at, id",
                (ctx.tenant_id,),
            )

        rows = await transaction(ctx, work)
        owner = str(ctx.tenant_id)
        found = []
        seen = set()
        for row in rows:
            connection = connection_from_row(row)
            found.append(self._bind(connection, owner))
            seen.add(str(row["id"]))
        for key, held in list(self._owners.items()):
            if held == owner and key not in seen:
                self._owners.pop(key)
                self._desks.pop(key, None)
        return tuple(found)

    async def desk_for(self, ctx, *, account_id=None) -> ApprovalDesk:
        """The one desk that serves this organisation and account, or a refusal.

        Used to open a request. Sending its cards uses every desk
        (:meth:`send_card`): the request names no single connection. A desk
        that is switched off is passed over for the next one that may serve
        the account. When none is on, the first is returned and refuses as
        closed. A desk that cannot be read raises: it is not one that is off.
        """
        desks = {str(desk.connection.id): desk for desk in await self._stored(ctx)}
        workspace = None
        if account_id is not None and self._conversations is not None:
            account = await self._conversations.get_account(ctx, account_id)
            workspace = account.workspace_id
        # The connection whose workspace is the request's own, then one that
        # names no workspace and so serves every one of its organisation. The
        # first stored is the same answer every time.
        exact = [
            desk for desk in desks.values()
            if workspace is not None and desk.connection.workspace_id == workspace
        ]
        general = [desk for desk in desks.values() if desk.connection.workspace_id is None]
        matching = exact + general
        if not matching and workspace is None:
            matching = list(desks.values())
        # With one there is nothing to choose: it refuses for itself.
        if len(matching) > 1:
            for desk in matching:
                if await desk._open(ctx):
                    return desk
        if matching:
            return matching[0]
        raise PolicyRefused(
            "No approval desk serves this request. لا مكتب اعتماد يخدم هذا الطلب.",
            policy_id="approval.desk",
        )

    async def open_request(
        self, ctx, interaction, draft, version, proposed=None, policy_id=None,
    ):
        """Open (or reuse) the request of this proposal once.

        The request is the organisation's. The desk only reaches the governor
        that stores it, so a request names no single connection. The web queue is
        enough: with no chat app on, it is opened without one, after the same stop switch.
        """
        try:
            desk = await self.desk_for(ctx, account_id=interaction.account_id)
        except PolicyRefused:  # no chat app is connected
            desk = None
        if desk is None or not await desk._open(ctx):
            desk = self._new_desk()
        return await desk.open_request(
            ctx, interaction, draft, version, proposed, policy_id,
        )

    async def send_card(self, ctx, interaction, request_id, draft, version):
        """Send each eligible reviewer's card through their own connection.

        Every active connection of the organisation is asked, in stored
        order. A reviewer linked on a connection receives the card there;
        the request-and-link journal key means a second call sends nothing
        twice. A connection that is switched off is passed over, and logged.
        One that is stopped, cannot be read or cannot send does not keep the
        others waiting: they are all asked first, then its fault is raised, so
        the call is made again. A stop of the organisation or of the account
        stops every one. A call that passed one over and reached nobody
        refuses: no reviewer is skipped in silence. With no chat app there is
        no card to send: the request waits in the web queue.
        """
        desks = await self._stored(ctx)
        delivered = []
        failed = []
        off = 0
        for desk in desks:
            try:
                if len(desks) > 1 and not await desk._open(ctx):
                    off += 1
                    logger.warning(
                        "Chat connection %s is switched off and passed over for a card.",
                        desk.connection.id,
                    )
                    continue
                delivered.extend(
                    await desk.send_card(ctx, interaction, request_id, draft, version)
                )
            except Exception as exc:
                logger.warning(
                    "Chat connection %s did not send all its cards: %s.",
                    desk.connection.id, type(exc).__name__,
                )
                failed.append(exc)
        if failed:
            raise failed[0]
        if off and not delivered:
            raise PolicyRefused(
                "The channel is switched off. القناة متوقفة.", policy_id="channels.desk",
            )
        return tuple(delivered)

    async def clear_cards(self, ctx) -> int:
        """Each connection replaces its own cards whose words are gone."""
        cleared = 0
        for desk in await self._stored(ctx):
            cleared += await desk.clear_cards(ctx)
        return cleared

    async def next_card_cleanup_at(self, ctx):
        """When a clean-up is next due on any active connection, or None."""
        moments = [await desk.next_card_cleanup_at(ctx) for desk in await self._stored(ctx)]
        return min((moment for moment in moments if moment is not None), default=None)

    async def mark_sent(self, ctx, request_id) -> None:
        """The decision is executed; no chat connection is needed for it."""
        await self._executed(ctx, request_id)
