"""Approval cards on a chat channel. The token stays in the vault."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone

from kazmax.kernel.context import Context
from kazmax.kernel.ids import new_id
from kazmax.modules.channels.ports import Button, ChannelConnection, MessageKind, OutgoingCard
from kazmax.modules.conversations.ports import ProposedAction


class ApprovalDesk:
    """Links a member with a one-time code, sends a card, and accepts it."""

    def __init__(self, database, channel, opener, executed) -> None:
        self._database = database
        self._channel = channel
        self._opener = opener
        self._executed = executed
        self.connection: ChannelConnection | None = None

    async def issue_code(self, ctx: Context, member_id) -> str:
        """Return a code once. The row keeps only its hash."""
        import secrets

        code = secrets.token_hex(4)
        digest = hashlib.sha256(code.encode()).digest()
        link_id = new_id()
        connection = self._connection()

        async def work(session):
            await session.execute(
                "insert into channel_links (id, tenant_id, member_id, connection_id, "
                "external_user_id, verification_code_hash) values (%s, %s, %s, %s, %s, %s)",
                (link_id, ctx.tenant_id, member_id, connection.id, f"pending-{link_id}", digest),
            )

        await self._database.transaction(ctx, work)
        return code

    async def receive(self, ctx: Context, headers, body: bytes) -> None:
        """A verified webhook links a code or decides a card. A bad secret changes nothing."""
        connection = self._connection()
        ref = connection.secret_refs.get("webhook_secret", "")
        vault = self._channel.config.get("secrets")
        if not ref or vault is None:
            return
        secret = await vault.reveal(ref)
        if not isinstance(secret, str) or not secret.strip():
            return
        if not await self._channel.verify_webhook(headers, body, secret):
            return
        for message in await self._channel.parse_webhook(headers, body):
            if message.kind is MessageKind.BUTTON_PRESS:
                await self._press(ctx, message)
            elif message.text:
                await self._link(ctx, message)

    async def open_card(self, ctx: Context, interaction, draft, version, decision) -> None:
        """One request, then one card to each linked member."""
        del decision
        request_id = await self._opener(ctx, ProposedAction(
            action="conversations.reply", account_id=interaction.account_id,
            interaction_id=interaction.id, person_id=interaction.person_id, text=version.text,
        ), draft.id, version.number)
        for link in await self._links(ctx):
            card_id = new_id()
            await self._insert_card(ctx, request_id, link, draft.id, version.number, card_id)
            card = OutgoingCard(
                title="Approve the reply", body=version.text,
                buttons=(
                    Button(label="Approve", payload=f"approve:{card_id}"),
                    Button(label="Reject", payload=f"reject:{card_id}"),
                ),
            )
            sent = await self._channel.send_card(
                ctx, self._connection(), str(link["external_chat_id"]), card,
            )
            await self._note(ctx, link, sent.external_id, version.text, request_id)

    async def mark_sent(self, ctx: Context, request_id) -> None:
        await self._executed(ctx, request_id)

    def _connection(self) -> ChannelConnection:
        if self.connection is None:
            raise RuntimeError("The channel is not connected.")
        return self.connection

    async def _link(self, ctx: Context, message) -> None:
        digest = hashlib.sha256(message.text.strip().encode()).digest()
        connection = self._connection()

        async def work(session):
            rows = await session.fetch_all(
                "select id, verification_code_hash from channel_links "
                "where connection_id = %s and verified_at is null and revoked_at is null",
                (connection.id,),
            )
            for row in rows:
                stored = bytes(row["verification_code_hash"] or b"")
                if stored and hmac.compare_digest(stored, digest):
                    await session.execute(
                        "update channel_links set external_user_id = %s, external_chat_id = %s, "
                        "verified_at = now() where id = %s",
                        (message.sender_id, message.chat_id, row["id"]),
                    )
                    return

        await self._database.transaction(ctx, work)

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

        async def work(session):
            return await session.fetch_all(
                "select id, member_id, external_chat_id from channel_links "
                "where connection_id = %s and verified_at is not null and revoked_at is null",
                (connection.id,),
            )

        return await self._database.transaction(ctx, work)

    async def _insert_card(self, ctx, request_id, link, draft_id, number, card_id) -> None:
        async def work(session):
            channel_id = self._connection().adapter
            await session.execute(
                "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
                "member_id, draft_id, draft_version, channel, expires_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, now() + interval '1 day')",
                (
                    card_id, ctx.tenant_id, request_id, link["id"], link["member_id"],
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
                    new_id(), ctx.tenant_id, connection.id, str(link["external_chat_id"]),
                    external_id, link["member_id"], text, request_id,
                ),
            )

        await self._database.transaction(ctx, work)
