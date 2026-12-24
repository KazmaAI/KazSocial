"""Receiving from and sending to chat apps.

A webhook is verified, routed to its organisation by the connection it came
in on, recorded once (a replayed webhook is dropped), and only then read. A
member is answered only from a linked identity; in groups only when the bot
is mentioned. Every send goes through the outbox and the effect journal, and
an unknown outcome is shown to a person, never resent blindly.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import ConfigError, not_wired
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
    ConnectionCheck,
    DeliveryReceipt,
    IncomingMessage,
    LinkCode,
    OutboxId,
    OutgoingCard,
    OutgoingMessage,
    WebhookReply,
)
from kazsocial.modules.security.ports import addressed_as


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

    async def connect(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        """Connect a bot or app: check it, register its webhook and command menu."""
        not_wired("channel.connections.connect")

    async def disconnect(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Disconnect a bot; its pending sends fail as refused, before anything is sent."""
        not_wired("channel.connections.disconnect")

    async def check_health(self, ctx: Context, connection_id: ChannelConnectionId) -> ConnectionCheck:
        """Whether a connection works now (a test message to the admin when asked)."""
        not_wired("channel.connections.health")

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
        not_wired("channel.mention_gating")

    async def group_allowed(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> bool:
        """Whether the bot may stay in a group; it leaves groups the organisation did not allow."""
        not_wired("channel.groups")

    async def issue_link_code(self, ctx: Context, member_id: MemberId, kind: ChannelKind) -> LinkCode:
        """A one-time code, shown on the member's own page, to type to the bot in a direct chat."""
        not_wired("channel.links.code")

    async def redeem_link_code(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> bool:
        """Link the sender when the code is right, unused, for this app and typed in a direct chat."""
        not_wired("channel.links.redeem")

    async def unlink(self, ctx: Context, link_id: ChannelLinkId) -> None:
        """Unlink a chat identity; cards waiting for it are withdrawn."""
        not_wired("channel.links.unlink")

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
        not_wired("channel.commands.register")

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
