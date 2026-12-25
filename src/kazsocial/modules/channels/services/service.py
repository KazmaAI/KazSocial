"""Receiving from and sending to chat apps.

A webhook is verified, routed to its organisation by the connection it came
in on, recorded once (a replayed webhook is dropped), and only then read. A
member is answered only from a linked identity; in groups only when the bot
is mentioned. Every send goes through the outbox and the effect journal, and
an unknown outcome is shown to a person, never resent blindly.
"""

from __future__ import annotations

import hashlib
import logging
import secrets as random_secrets
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context, bind_log
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError,
    KillSwitchEngaged,
    NotWired,
    PolicyRefused,
    RefusedBeforeEffect,
    UnknownOutcome,
    not_wired,
)
from kazsocial.kernel.ids import MemberId, new_id
from kazsocial.kernel.webhooks import DeliveryAnswer, address_of
from kazsocial.modules.channels.ports import (
    ChannelConnection,
    ChannelConnectionId,
    Capability,
    ChannelKind,
    ChannelLinkId,
    ChannelLinkStore,
    ChannelOutbox,
    ChannelPort,
    ChannelStore,
    ChatType,
    ConnectionCheck,
    DeliveryReceipt,
    DeliveryState,
    IncomingMessage,
    LinkCode,
    LinkStatus,
    OutboxId,
    OutboxItem,
    OutgoingCard,
    OutgoingMessage,
    WebhookReply,
)
from kazsocial.modules.channels.services.commands import Commands
from kazsocial.modules.channels.services.desk import channel_capabilities, link_code
from kazsocial.modules.effects.ports import EffectIntent
from kazsocial.modules.security.ports import SecretValue, addressed_as, parse_secret_uri


logger = logging.getLogger(__name__)

#: A send the app refused before acting is tried again, this many times in all.
_ATTEMPTS = 5
_DONE = (DeliveryState.SENT, DeliveryState.DELIVERED, DeliveryState.READ)


#: The one answer for an unknown key, a bad signature and a stale timestamp.
_REFUSED = WebhookReply(status=401, body=b"refused")


class ChannelService:
    """The one way messages come in from and go out to chat apps."""

    def __init__(
        self,
        store: ChannelStore,
        links: ChannelLinkStore,
        outbox: ChannelOutbox,
        channels: Mapping[str, ChannelPort],
        desks: object | None = None,
        webhook_url: str | None = None,
        secrets: object | None = None,
        effects: object | None = None,
        may: object | None = None,
        registries: object | None = None,
    ) -> None:
        self.store = store
        self.links = links
        self.outbox = outbox
        #: Channel adapters by option id, as the wiring chose them.
        self.channels = channels
        #: The desks, one per connection, with ``for_connection``: a webhook
        #: is handled by the desk of the connection its key routed to.
        self.desks = desks
        #: The public address of a chat webhook, with ``{key}``, for an app
        #: that signs it.
        self.webhook_url = webhook_url
        #: The secret store, and the journal every call that changes a bot goes through.
        self.secrets = secrets
        self.effects = effects
        #: ``(ctx, member_id, permission, workspace_id) -> bool``, the governor's own answer.
        self.may = may
        self.registries = registries

    async def _require_manage(self, ctx: Context, *workspaces) -> None:
        """A member holding ``channel.manage``. With nothing to ask, nobody does."""
        allowed = ctx.actor.kind is ActorKind.MEMBER and self.may is not None
        for workspace_id in dict.fromkeys(workspaces or (None,)):
            allowed = allowed and await self.may(ctx, ctx.actor.id, "channel.manage", workspace_id)
        if not allowed:
            raise PolicyRefused(
                "You may not manage chat connections. لا يحق لك إدارة اتصالات المحادثة.",
                policy_id="channel.manage",
            )

    def _adapter(self, connection: ChannelConnection) -> ChannelPort:
        found = self.channels.get(str(connection.adapter))
        if found is None:
            raise ConfigError("No adapter is installed for this channel. لا محول لهذه القناة.")
        return found

    async def _outward(
        self, ctx: Context, connection: ChannelConnection, kind: str, key: str, call,
    ) -> EffectResult:
        """One journaled call that changes the bot. The stop switch is asked first."""
        if self.effects is None:
            raise ConfigError("The channel service has no journal. خدمة القنوات بلا سجل.")

        async def act(record):
            await call()
            return EffectResult(Outcome.DONE, record.id)

        return await self.effects.perform(ctx, EffectIntent(
            kind=kind, target=str(connection.id), idempotency_key=key,
            request_digest=hashlib.sha256(key.encode()).hexdigest(),
            summary="A change to a chat bot.", workspace_id=connection.workspace_id,
        ), act, autonomous=False)

    @staticmethod
    def _require_done(result: EffectResult) -> None:
        if result.outcome is Outcome.UNKNOWN:
            raise UnknownOutcome(
                "The chat app may or may not have taken the change. Check the connection. "
                "قد يكون تطبيق المحادثة قبل التغيير أو لم يقبله. افحص الاتصال.",
                effect_id=str(result.effect_id),
            )
        if result.outcome is Outcome.REFUSED:
            raise RefusedBeforeEffect(
                result.detail or "The chat app refused. رفض تطبيق المحادثة.",
                reason="app_refused",
            )

    def _capabilities(self, connection: ChannelConnection) -> frozenset:
        return channel_capabilities(connection.kind, self.registries, str(connection.adapter))

    def _fitted(self, connection: ChannelConnection, card: OutgoingCard) -> OutgoingCard:
        """Without buttons where the app has none; the card's text commands stay."""
        if Capability.BUTTONS in self._capabilities(connection):
            return card
        return replace(card, buttons=())

    async def _queue(
        self, ctx, connection, chat_id, *, member_id=None, message=None, card=None, once=None,
        request_id=None,
    ) -> EffectResult:
        """Store the send, then make it now. What cannot be made now waits for deliver_due."""
        item = OutboxItem(
            id=once or new_id(), connection_id=connection.id, chat_id=str(chat_id),
            state=DeliveryState.QUEUED, created_at=datetime.now(timezone.utc),
            message=message, card=card, member_id=member_id,
            approval_request_id=request_id,
        )
        await self.outbox.enqueue(ctx, item)
        claimed = await self.outbox.claim(ctx, item.id)
        if claimed is not None:
            return await self._deliver(ctx, claimed)
        stored = await self.outbox.get_item(ctx, item.id)
        outcome = (
            Outcome.DONE if stored.state in _DONE
            else Outcome.REFUSED if stored.state is DeliveryState.FAILED
            else Outcome.UNKNOWN
        )
        return EffectResult(outcome, stored.effect_id or item.id, stored.external_id, stored.detail)

    async def _deliver(self, ctx: Context, item: OutboxItem) -> EffectResult:
        """One leased send, through the journal. An unknown outcome is never sent again."""
        if self.effects is None:
            raise ConfigError("The channel service has no journal. خدمة القنوات بلا سجل.")
        connection = await self.store.get_connection(ctx, item.connection_id)
        desk = await self.desks.for_connection(ctx, connection)
        if not await desk.may_send(ctx):
            await self.outbox.mark_failed(ctx, item.id, "the channel is off", None)
            return EffectResult(
                Outcome.REFUSED, item.id, detail="The channel is switched off. القناة متوقفة.",
            )
        adapter = self._adapter(connection)

        async def act(record):
            await self.outbox.note_effect(ctx, item.id, record.id)
            try:
                if item.card is not None:
                    sent = await adapter.send_card(ctx, connection, item.chat_id, item.card)
                else:
                    sent = await adapter.send_message(ctx, connection, item.chat_id, item.message)
            except NotWired as exc:
                raise RefusedBeforeEffect(
                    "This chat app cannot do that. لا يستطيع هذا التطبيق ذلك.", reason="not_wired",
                ) from exc
            return EffectResult(Outcome.DONE, record.id, sent.external_id)

        key = f"outbox:{item.id}"
        try:
            result = await self.effects.perform(ctx, EffectIntent(
                kind="channel.send", target=str(connection.id), idempotency_key=key,
                request_digest=hashlib.sha256(key.encode()).hexdigest(),
                summary="A message to a chat.", workspace_id=connection.workspace_id,
            ), act, autonomous=True, retry_refused=True)
        except KillSwitchEngaged:
            await self.outbox.mark_failed(
                ctx, item.id, "stopped", datetime.now(timezone.utc) + timedelta(minutes=5),
            )
            raise
        if result.outcome is Outcome.DONE:
            await self.outbox.mark_sent(ctx, item.id, result.external_id or "")
        elif result.outcome is Outcome.REFUSED:
            again = None
            if item.attempts < _ATTEMPTS:
                again = datetime.now(timezone.utc) + timedelta(minutes=2 ** item.attempts)
            await self.outbox.mark_failed(ctx, item.id, result.detail, again)
        else:
            await self.outbox.mark_unknown(ctx, item.id, result.detail)
        return result

    async def connect(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        """Connect a bot or app: check it, register its webhook and command menu."""
        await self._require_manage(ctx, connection.workspace_id)
        adapter = self._adapter(connection)
        stored = next(
            (item for item in await self.store.list_connections(ctx)
             if str(item.id) == str(connection.id)), None,
        )
        if stored is not None:  # moving it needs the right where it is now, too
            await self._require_manage(ctx, stored.workspace_id)
        refs = {**(stored.secret_refs if stored else {}), **connection.secret_refs}
        if str(connection.kind) == ChannelKind.TELEGRAM and not refs.get("webhook_secret"):
            # Telegram takes a secret of our making; other apps issue their own.
            if self.secrets is None:
                raise ConfigError("No secret store is configured. لا متجر أسرار معدّا.")
            ref = await self.secrets.put(
                ctx, f"channel/{connection.id}/webhook_secret/{new_id()}",
                SecretValue(random_secrets.token_urlsafe(32)), purpose="channel.webhook_secret",
            )
            refs["webhook_secret"] = ref.uri()
        # A new key each time: only its digest was kept, so an old one cannot be told.
        key = random_secrets.token_urlsafe(32)
        draft = replace(
            connection, secret_refs=refs, enabled=False,
            settings={**connection.settings, "webhook_key": key},
        )
        save = self.store.create_connection if stored is None else self.store.update_connection
        saved = await save(ctx, draft)
        checks: list[ConnectionCheck] = []

        async def register():
            check = await adapter.connect(ctx, saved, address_of(self.webhook_url, key))
            checks.append(check)
            if not check.ok:
                raise RefusedBeforeEffect(
                    "; ".join(check.problems) or "The chat app refused. رفض تطبيق المحادثة.",
                    reason="app_refused",
                )

        result = await self._outward(
            ctx, saved, "channel.connect", f"channel.connect:{saved.id}:{new_id()}", register,
        )
        if result.outcome is Outcome.UNKNOWN:
            self._require_done(result)
        if result.outcome is Outcome.REFUSED:
            await self._drop_secrets(ctx, saved, stored)
            return checks[0] if checks else ConnectionCheck(False, problems=(result.detail,))
        check = checks[0]
        await self.store.update_connection(ctx, replace(
            saved, enabled=True, bot_identity=check.bot_identity or saved.bot_identity,
        ))
        try:
            await self._publish_commands(ctx, saved.id)
        except Exception as exc:  # connected; only the menu is missing
            logger.warning("A command menu was not published: %s", type(exc).__name__)
            return replace(check, problems=(*check.problems,
                "The command menu was not published. لم تُنشر قائمة الأوامر."))
        return check

    async def _drop_secrets(self, ctx: Context, saved, stored) -> None:
        """A refused connection keeps no new secret: the vault destroys each one.

        What the connection held before stays. An unknown outcome keeps them
        all, since the app may hold the new ones.
        """
        kept = dict(stored.secret_refs) if stored is not None else {}
        new = [ref for ref in saved.secret_refs.values() if ref not in kept.values()]
        if not new or self.secrets is None:
            return
        await self.store.update_connection(ctx, replace(saved, secret_refs=kept))
        for ref in new:
            await self.secrets.delete(ctx, parse_secret_uri(ref))

    async def disconnect(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Disconnect a bot; its pending sends fail as refused, before anything is sent."""
        connection = await self.store.get_connection(ctx, connection_id)
        await self._require_manage(ctx, connection.workspace_id)
        adapter = self._adapter(connection)
        # Off here first: whatever the app answers, nothing more is taken or sent.
        await self.store.update_connection(ctx, replace(connection, enabled=False))
        self._require_done(await self._outward(
            ctx, connection, "channel.disconnect",
            f"channel.disconnect:{connection.id}:{new_id()}",
            lambda: adapter.disconnect(ctx, connection),
        ))

    async def check_health(self, ctx: Context, connection_id: ChannelConnectionId) -> ConnectionCheck:
        """Whether a connection works now (a test message to the admin when asked)."""
        connection = await self.store.get_connection(ctx, connection_id)
        await self._require_manage(ctx, connection.workspace_id)
        check = await self._adapter(connection).health(ctx, connection)
        await self.store.record_health(
            ctx, connection.id, None if check.ok else "health_failed",
        )
        return check

    async def receive_webhook(
        self, webhook_key: str, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply:
        """Take a raw webhook: route it, answer a handshake, verify it, then hand it on.

        The key is resolved to its organisation and connection by the store.
        An unknown key, a bad signature and a stale timestamp get the same
        refusal, and nothing is stored. A challenge with a body is verified like
        every other body before it is answered; one that is only a query has
        nothing to sign. A database fault raises, so the platform sends the
        message again.
        """
        routed = await self.store.route(webhook_key)
        if routed is None:
            return _REFUSED
        tenant_id, connection = routed
        if self.desks is None:
            raise ConfigError(
                "Receiving a webhook needs the desks. استقبال خطاف ويب يحتاج المكاتب.",
            )
        ctx = Context(
            tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id=f"channel-webhook-{new_id()}",
        )
        bind_log(ctx)
        desk = await self.desks.for_connection(ctx, connection)
        with addressed_as(address_of(self.webhook_url, webhook_key)):
            if body and not await desk.verified(ctx, headers, body):
                return _REFUSED
            answer = await desk.handshake(headers, query, body)
            if answer is not None:
                return answer
            declared = getattr(desk, "delivery_answer", None)
            words = None if declared is None else declared()
            if not isinstance(words, DeliveryAnswer | None):
                return _REFUSED
            if not await desk.receive(ctx, headers, body):
                return _REFUSED
        if words is None:
            return WebhookReply(status=200)
        return WebhookReply(
            status=200, body=words.words.encode(),
            headers={"content-type": words.content_type},
        )

    async def handle_incoming(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> None:
        """Act on one incoming message: a link code, a command, a button, a file or a question."""
        not_wired("channel.incoming")

    async def sender_allowed(
        self, ctx: Context, connection: ChannelConnection, message: IncomingMessage
    ) -> bool:
        """Whether the sender is a linked, active member; everyone else is told how to link, once."""
        not_wired("channel.sender_rule")

    async def mention_gate(
        self, ctx: Context, connection: ChannelConnection, message: IncomingMessage
    ) -> bool:
        """Whether a group message is for the bot (it mentions or replies to it)."""
        return (
            message.chat_type is ChatType.DIRECT
            or not connection.mention_gated or message.mentions_bot
        )

    async def group_allowed(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> bool:
        """Whether the bot may stay in a group; it leaves groups the organisation did not allow."""
        not_wired("channel.groups")

    async def issue_link_code(self, ctx: Context, member_id: MemberId, kind: ChannelKind) -> LinkCode:
        """A one-time code, shown on the member's own page, to type to the bot in a direct chat."""
        if ctx.actor.kind is not ActorKind.MEMBER or str(ctx.actor.id) != str(member_id):
            raise PolicyRefused(
                "A link code is made only by the member it is for. "
                "رمز الربط لا ينشئه إلا العضو الذي هو له.",
                policy_id="channels.links",
            )
        found = [item for item in await self.store.list_connections(ctx, kind) if item.enabled]
        if len(found) != 1:
            raise ConfigError(
                "A code needs exactly one active bot of this app. "
                "يحتاج الرمز إلى بوت نشط واحد بالضبط لهذا التطبيق."
            )
        desk = await self.desks.for_connection(ctx, found[0])
        return await desk.issue_link(ctx, member_id)

    async def redeem_link_code(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> bool:
        """Link the sender when the code is right, unused, for this app and typed in a direct chat."""
        connection = await self.store.get_connection(ctx, connection_id)
        desk = await self.desks.for_connection(ctx, connection)
        return await desk.redeem(ctx, message)

    async def unlink(self, ctx: Context, link_id: ChannelLinkId) -> None:
        """Unlink a chat identity; cards waiting for it are withdrawn."""
        own = ctx.actor.kind is ActorKind.MEMBER and any(
            str(item.id) == str(link_id)
            for item in await self.links.links_of(ctx, MemberId(ctx.actor.id))
        )
        if not own:
            await self._require_manage(ctx)
        await self.links.unlink(ctx, link_id)

    async def send_to_member(
        self, ctx: Context, member_id: MemberId, message: OutgoingMessage, *,
        once: UUID | None = None, request_id: UUID | None = None,
    ) -> EffectResult:
        """Send a message to a member's linked chat, through the outbox, in their language.

        With ``once``, the same id again reports the first send and sends nothing.
        ``request_id`` names the approval request whose words the message carries.
        """
        for link in await self.links.links_of(ctx, member_id):
            if link.status is not LinkStatus.ACTIVE or not link.direct_chat_id:
                continue
            connection = await self.store.get_connection(ctx, link.connection_id)
            if connection.enabled:
                return await self._queue(
                    ctx, connection, link.direct_chat_id, member_id=member_id,
                    message=message, once=once, request_id=request_id,
                )
        raise PolicyRefused(
            "The member has no linked chat that is on. ليس للعضو محادثة مرتبطة تعمل.",
            policy_id="channels.send",
        )

    async def send_card_to_member(
        self, ctx: Context, member_id: MemberId, card: OutgoingCard, *, request_id: UUID
    ) -> EffectResult:
        """Send an approval card to a member's own direct chat.

        Apps without buttons get the card's text commands instead.
        """
        for link in await self.links.links_of(ctx, member_id):
            if link.status is not LinkStatus.ACTIVE or not link.direct_chat_id:
                continue
            connection = await self.store.get_connection(ctx, link.connection_id)
            if connection.enabled:
                return await self._queue(
                    ctx, connection, link.direct_chat_id, member_id=member_id,
                    card=self._fitted(connection, card), request_id=request_id,
                )
        raise PolicyRefused(
            "The member has no linked chat that is on. ليس للعضو محادثة مرتبطة تعمل.",
            policy_id="channels.send",
        )

    async def send_card_to_chat(
        self, ctx: Context, connection_id: ChannelConnectionId, chat_id: str, card: OutgoingCard,
        *, request_id: UUID,
    ) -> EffectResult:
        """Post a card in a team chat; only members who may decide can press its buttons."""
        connection = await self.store.get_connection(ctx, connection_id)
        if not connection.enabled or not connection.groups_allowed:
            raise PolicyRefused(
                "This bot posts in no group. هذا البوت لا ينشر في المجموعات.",
                policy_id="channels.send",
            )
        return await self._queue(
            ctx, connection, chat_id, card=self._fitted(connection, card), request_id=request_id)

    async def update_cards(self, ctx: Context, subject_ref: str, card: OutgoingCard) -> int:
        """Replace a card everywhere it was sent (e.g. "Approved by ..."), so nobody presses it twice."""
        try:
            request_id = UUID(str(subject_ref))
        except ValueError:
            return 0
        count = 0
        for row, connection_id, chat, message_id in await self.store.card_messages(ctx, request_id):
            connection = await self.store.get_connection(ctx, connection_id)
            if Capability.EDITS not in self._capabilities(connection):
                continue
            desk = await self.desks.for_connection(ctx, connection)
            if not await desk.may_send(ctx):
                continue
            adapter = self._adapter(connection)
            key = hashlib.sha256(f"{card.title}\0{card.body}".encode()).hexdigest()[:16]
            fitted = self._fitted(connection, card)
            result = await self._outward(
                ctx, connection, "channel.card_update", f"card-update:{row}:{key}",
                lambda: adapter.update_card(ctx, connection, chat, message_id, fitted),
            )
            count += result.outcome is Outcome.DONE
        return count

    async def handle_button(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> None:
        """A button press: check its signed payload and that the presser may decide, then acknowledge it."""
        not_wired("channel.cards.buttons")

    async def register_commands(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Publish the command menu in English and Arabic."""
        connection = await self.store.get_connection(ctx, connection_id)
        await self._require_manage(ctx, connection.workspace_id)
        await self._publish_commands(ctx, connection_id)

    async def _publish_commands(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        connection = await self.store.get_connection(ctx, connection_id)
        adapter = self._adapter(connection)
        # Only the commands the desk answers when typed with a slash.
        self._require_done(await self._outward(
            ctx, connection, "channel.commands",
            f"channel.commands:{connection.id}:{new_id()}",
            lambda: adapter.register_commands(ctx, connection, (Commands.link, Commands.help)),
        ))

    async def run_command(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> None:
        """Run a command typed by a linked member, under their permissions."""
        connection = await self.store.get_connection(ctx, connection_id)
        desk = await self.desks.for_connection(ctx, connection)
        if message.command == "link" and link_code(message) is not None:
            await desk.redeem(ctx, message)
        elif message.command == "help":
            await desk.help(ctx, message)

    async def transcribe_voice(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> str:
        """Fetch a voice note and hand it to the models area's speech-to-text; the text is outside data."""
        not_wired("channel.voice.speech_to_text")

    async def receive_files(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> tuple[str, ...]:
        """Fetch attached files within the size limit, scan them, and store them; return their object refs."""
        not_wired("channel.files.receive")

    async def reply_in_thread(
        self,
        ctx: Context,
        connection_id: ChannelConnectionId,
        chat_id: str,
        thread_ref: str,
        message: OutgoingMessage,
    ) -> EffectResult:
        """Answer inside a thread, keeping a conversation together.

        *thread_ref* is what a parsed message or ``start_thread`` gave. Queued
        and journaled as any send; the stop switch is asked first.
        """
        connection = await self.store.get_connection(ctx, connection_id)
        return await self._queue(
            ctx, connection, chat_id, message=replace(message, thread_ref=thread_ref),
        )

    async def edit_sent(self, ctx: Context, outbox_id: OutboxId, message: OutgoingMessage) -> EffectResult:
        """Edit a message the bot already sent."""
        not_wired("channel.edits")

    async def deliver_due(self, ctx: Context, limit: int = 100) -> int:
        """Send what is due in the outbox, through the effect journal.

        The stop-all switch is checked first where it applies.
        """
        sent = 0
        stopped = None
        for item in await self.outbox.claim_due(ctx, limit):
            if stopped is not None:  # claimed already: put back, not sent
                await self.outbox.mark_failed(ctx, item.id, "stopped", stopped)
                continue
            try:
                sent += (await self._deliver(ctx, item)).outcome is Outcome.DONE
            except KillSwitchEngaged:
                stopped = datetime.now(timezone.utc) + timedelta(minutes=5)
            except Exception as exc:  # one send never keeps the next
                logger.warning("A queued send was not finished: %s", type(exc).__name__)
        return sent

    async def record_receipt(self, ctx: Context, receipt: DeliveryReceipt) -> None:
        """Record a delivery or read receipt for a sent message."""
        await self.outbox.record_receipt(ctx, receipt)

    async def resolve_unknown(self, ctx: Context, outbox_id: OutboxId, delivered: bool) -> None:
        """A person records whether a send with an unknown outcome arrived."""
        await self._require_manage(ctx)
        item = await self.outbox.get_item(ctx, outbox_id)
        if item.state is not DeliveryState.UNKNOWN:
            raise PolicyRefused(
                "That send is not waiting for a person. هذا الإرسال لا ينتظر قرارا.",
                policy_id="channels.send",
            )
        if item.effect_id is not None:
            await self.effects.record_reconciliation(
                ctx, item.effect_id,
                EffectResult(Outcome.DONE if delivered else Outcome.REFUSED, item.effect_id),
                checked_by=str(ctx.actor.id), account_id=item.connection_id,
            )
        if delivered:
            await self.outbox.mark_sent(ctx, outbox_id, item.external_id or "")
        else:
            await self.outbox.mark_failed(ctx, outbox_id, "reported not delivered", None)
