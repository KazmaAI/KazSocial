"""Approval cards on a chat channel. The token stays in the vault."""

from __future__ import annotations

from datetime import datetime, timezone

from kazmax.kernel.context import Context
from kazmax.kernel.errors import ConfigError, PolicyRefused
from kazmax.kernel.ids import new_id
from kazmax.kernel.paging import PageRequest
from kazmax.modules.security.ports import parse_secret_uri
from kazmax.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazmax.modules.channels.ports import (
    Button, ChannelConnection, LinkStatus, MessageKind, OutgoingCard,
)
from kazmax.modules.conversations.ports import ProposedAction


class ApprovalDesk:
    """Links a member with a one-time code, sends a card, and accepts it."""

    def __init__(
        self, database, channel, opener, executed, links=None, adapters=None, registries=None,
    ) -> None:
        self._database = database
        self._channel = channel
        self._opener = opener
        self._executed = executed
        self.connection: ChannelConnection | None = None
        self._adapters = adapters
        self._registries = registries
        self._store = links if links is not None else PostgresChannelLinks({"database": database})

    async def issue_code(self, ctx: Context, member_id) -> str:
        """Return a code once. The row keeps only its hash."""
        await self._require_open(ctx)
        connection = self._connection()
        issued = await self._store.issue_code(ctx, member_id, connection.kind, connection.id)
        return issued.code

    async def receive(self, ctx: Context, headers, body: bytes) -> None:
        """A verified webhook links a code or decides a card. A bad secret changes nothing."""
        if not await self._open(ctx):
            return
        connection = self._connection()
        channel = self._adapter(connection)
        secret = await self._webhook_secret(ctx, connection, channel)
        if not secret:
            return
        if not await channel.verify_webhook(headers, body, secret):
            return
        for message in await channel.parse_webhook(headers, body):
            if message.kind is MessageKind.BUTTON_PRESS:
                await self._press(ctx, message)
            elif message.text:
                await self._link(ctx, message)

    async def open_card(self, ctx: Context, interaction, draft, version, decision) -> None:
        """One request, then one card to each linked member."""
        del decision
        await self._require_open(ctx)
        request_id = await self._opener(ctx, ProposedAction(
            action="conversations.reply", account_id=interaction.account_id,
            interaction_id=interaction.id, person_id=interaction.person_id, text=version.text,
        ), draft.id, version.number)
        for link in await self._links(ctx):
            card_id = new_id()
            await self._insert_card(
                ctx, request_id, link, draft.id, version.number, card_id,
            )
            card = OutgoingCard(
                title="Approve the reply", body=version.text,
                buttons=(
                    Button(label="Approve", payload=f"approve:{card_id}"),
                    Button(label="Reject", payload=f"reject:{card_id}"),
                ),
            )
            sent = await self._adapter(self._connection()).send_card(
                ctx, self._connection(), str(link.direct_chat_id), card,
            )
            await self._note(ctx, link, sent.external_id, version.text, request_id)

    async def mark_sent(self, ctx: Context, request_id) -> None:
        await self._executed(ctx, request_id)

    async def _webhook_secret(self, ctx: Context, connection, channel) -> str:
        """The webhook secret, through SecretStorePort.resolve. The store has no reveal."""
        ref = connection.secret_refs.get("webhook_secret", "")
        vault = channel.config.get("secrets")
        if not isinstance(ref, str) or not ref or vault is None:
            return ""
        try:
            parsed = parse_secret_uri(ref)
        except ConfigError:
            return ""
        try:
            value = await vault.resolve(ctx, parsed)
        except ConfigError:
            return ""
        plain = value.reveal()
        if not isinstance(plain, str) or not plain.strip():
            return ""
        return plain

    async def _require_open(self, ctx: Context) -> None:
        if not await self._open(ctx):
            raise PolicyRefused(
                "The channel is switched off. القناة متوقفة.", policy_id="channels.desk",
            )

    async def _open(self, ctx: Context) -> bool:
        """The connection is active and its module and option are on."""
        from kazmax.modules.profiles.ports import module_of, operation_open

        connection = self._connection()
        if connection.enabled is not True or self._database is None:
            return False
        async def read(session):
            return await session.fetch_value(
                "select status from channel_connections where id = %s", (connection.id,),
            )

        try:
            status = await self._database.transaction(ctx, read)
        except Exception:
            return False
        if status != "active":
            return False
        option_id = str(connection.adapter)
        module_id = module_of(self._registries, option_id)
        if self._registries is None or module_id is None:
            return False
        return await operation_open(self._database, ctx, module_id, option_id)

    def _connection(self) -> ChannelConnection:
        if self.connection is None:
            raise RuntimeError("The channel is not connected.")
        return self.connection

    def _adapter(self, connection: ChannelConnection):
        """The connection's own chat app. One injected adapter is the step 9 path."""
        if self._adapters is not None:
            return self._adapters.channel(str(connection.adapter))
        if self._channel is None:
            raise ConfigError("No channel adapter is configured. لا محول قناة.")
        return self._channel

    async def _link(self, ctx: Context, message) -> None:
        connection = self._connection()
        if not await self._store.take_attempt(ctx, connection.kind, message.sender_id):
            return
        link = await self._store.redeem_code(
            ctx, connection.id, message.text, message.sender_id, message.chat_type,
        )
        if link is not None and message.chat_id:
            await self._store.set_direct_chat(ctx, link.id, message.chat_id)

    async def _press(self, ctx: Context, message) -> None:
        payload = message.button_payload or ""
        if ":" not in payload:
            return
        action, card_id = payload.split(":", 1)
        if action not in {"approve", "reject"}:
            return
        status = "accepted" if action == "approve" else "rejected"
        connection = self._connection()

        async def work(session):
            link = await session.fetch_one(
                "select id, member_id from channel_links where connection_id = %s "
                "and external_user_id = %s and verified_at is not null and revoked_at is null",
                (connection.id, message.sender_id),
            )
            if link is None:
                return
            card = await session.fetch_one(
                "select member_id, status, expires_at from channel_approval_cards where id = %s",
                (card_id,),
            )
            same = card is not None and str(card["member_id"]) == str(link["member_id"])
            if not same or card["status"] != "pending":
                return
            expires = card["expires_at"]
            if expires is not None and expires <= datetime.now(timezone.utc):
                await session.execute(
                    "update channel_approval_cards set status = 'expired' where id = %s",
                    (card_id,),
                )
                return
            await session.execute(
                "update channel_approval_cards set status = %s, channel = %s where id = %s",
                (status, connection.adapter, card_id),
            )

        await self._database.transaction(ctx, work)

    async def _links(self, ctx: Context):
        connection = self._connection()
        page = await self._store.list_links(ctx, PageRequest(limit=200), connection.kind)
        return tuple(
            link for link in page.items
            if str(link.connection_id) == str(connection.id) and link.status is LinkStatus.ACTIVE
            and link.direct_chat_id
        )

    async def _insert_card(self, ctx, request_id, link, draft_id, number, card_id) -> None:
        async def work(session):
            channel_id = self._connection().adapter
            await session.execute(
                "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
                "member_id, draft_id, draft_version, channel, expires_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, now() + interval '1 day')",
                (
                    card_id, ctx.tenant_id, request_id, link.id, link.member_id,
                    draft_id, number, channel_id,
                ),
            )

        await self._database.transaction(ctx, work)

    async def _note(self, ctx, link, external_id, text, request_id) -> None:
        connection = self._connection()

        async def work(session):
            await session.execute(
                "insert into channel_messages (id, tenant_id, connection_id, direction, "
                "external_chat_id, external_message_id, member_id, kind, body, "
                "approval_request_id, sent_at) "
                "values (%s, %s, %s, 'outbound', %s, %s, %s, 'card', %s, %s, now())",
                (
                    new_id(), ctx.tenant_id, connection.id, str(link.direct_chat_id),
                    external_id, link.member_id, text, request_id,
                ),
            )

        await self._database.transaction(ctx, work)
