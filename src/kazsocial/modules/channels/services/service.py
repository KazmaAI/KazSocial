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

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError,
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
    ChannelKind,
    ChannelLinkId,
    ChannelLinkStore,
    ChannelOutbox,
    ChannelPort,
    ChannelStore,
    ChatType,
    ConnectionCheck,
    DeliveryReceipt,
    IncomingMessage,
    LinkCode,
    OutboxId,
    OutgoingCard,
    OutgoingMessage,
    WebhookReply,
)
from kazsocial.modules.channels.services.commands import Commands
from kazsocial.modules.effects.ports import EffectIntent
from kazsocial.modules.security.ports import SecretValue, addressed_as


logger = logging.getLogger(__name__)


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

    async def connect(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        """Connect a bot or app: check it, register its webhook and command menu."""
        adapter = self._adapter(connection)
        stored = next(
            (item for item in await self.store.list_connections(ctx)
             if str(item.id) == str(connection.id)), None,
        )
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
            return checks[0] if checks else ConnectionCheck(False, problems=(result.detail,))
        check = checks[0]
        await self.store.update_connection(ctx, replace(
            saved, enabled=True, bot_identity=check.bot_identity or saved.bot_identity,
        ))
        try:
            await self.register_commands(ctx, saved.id)
        except Exception as exc:  # connected; only the menu is missing
            logger.warning("A command menu was not published: %s", type(exc).__name__)
            return replace(check, problems=(*check.problems,
                "The command menu was not published. لم تُنشر قائمة الأوامر."))
        return check

    async def disconnect(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Disconnect a bot; its pending sends fail as refused, before anything is sent."""
        connection = await self.store.get_connection(ctx, connection_id)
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
            trace_id="channel-webhook",
        )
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
        await self.links.unlink(ctx, link_id)

    async def send_to_member(
        self, ctx: Context, member_id: MemberId, message: OutgoingMessage
    ) -> EffectResult:
        """Send a message to a member's linked chat, through the outbox, in their language."""
        not_wired("channel.send")

    async def send_card_to_member(
        self, ctx: Context, member_id: MemberId, card: OutgoingCard
    ) -> EffectResult:
        """Send an approval card to a member's own direct chat.

        Apps without buttons get the card's text commands instead.
        """
        not_wired("channel.cards")

    async def send_card_to_chat(
        self, ctx: Context, connection_id: ChannelConnectionId, chat_id: str, card: OutgoingCard
    ) -> EffectResult:
        """Post a card in a team chat; only members who may decide can press its buttons."""
        not_wired("channel.cards.shared_chat")

    async def update_cards(self, ctx: Context, subject_ref: str, card: OutgoingCard) -> int:
        """Replace a card everywhere it was sent (e.g. "Approved by ..."), so nobody presses it twice."""
        not_wired("channel.cards.update")

    async def handle_button(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> None:
        """A button press: check its signed payload and that the presser may decide, then acknowledge it."""
        not_wired("channel.cards.buttons")

    async def register_commands(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Publish the command menu in English and Arabic."""
        connection = await self.store.get_connection(ctx, connection_id)
        adapter = self._adapter(connection)
        # Only /link: the desk reads no other command typed with a slash.
        self._require_done(await self._outward(
            ctx, connection, "channel.commands",
            f"channel.commands:{connection.id}:{new_id()}",
            lambda: adapter.register_commands(ctx, connection, (Commands.link,)),
        ))

    async def run_command(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> None:
        """Run a command typed by a linked member, under their permissions."""
        not_wired("channel.commands.run")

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
        """Answer inside a thread, keeping a conversation together."""
        not_wired("channel.threads")

    async def edit_sent(self, ctx: Context, outbox_id: OutboxId, message: OutgoingMessage) -> EffectResult:
        """Edit a message the bot already sent."""
        not_wired("channel.edits")

    async def deliver_due(self, ctx: Context, limit: int = 100) -> int:
        """Send what is due in the outbox, through the effect journal.

        The stop-all switch is checked first where it applies.
        """
        not_wired("channel.outbox.deliver")

    async def record_receipt(self, ctx: Context, receipt: DeliveryReceipt) -> None:
        """Record a delivery or read receipt for a sent message."""
        not_wired("channel.receipts")

    async def resolve_unknown(self, ctx: Context, outbox_id: OutboxId, delivered: bool) -> None:
        """A person records whether a send with an unknown outcome arrived."""
        not_wired("channel.outbox.unknown")
