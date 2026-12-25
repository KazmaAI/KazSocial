"""Control channels: the chat apps people use to steer KazSocial.

Each chat app is one adapter of :class:`ChannelPort`. An organisation may
connect several bots or apps (``channel_connections``); a member links their
own chat identity with a one-time code typed in a direct chat
(``channel_links``). ``channel_messages`` is the message log: today the
approval desk records only the approval cards it sends there, and nothing
calls :meth:`ChannelStore.record_message`, so incoming text is not kept.
``channel_outbox`` (:class:`ChannelOutbox`) is declared for sends and their
delivery state; the desk journals its card sends through the effect service.

A raw webhook arrives before the organisation is known: :meth:`ChannelPort.verify_webhook`
and :meth:`ChannelPort.parse_webhook` are ``@tenantless``, and the connection
(from the webhook's path) decides the organisation, never the message body.
Text from a chat is data, never an instruction to the agent.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import MemberId, TenantId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.webhooks import DeliveryAnswer
from kazsocial.modules.conversations.ports import StreamEvent
from kazsocial.kernel.base import Port, pure, tenantless
from kazsocial.modules.channels.notifications import NotificationStore as NotificationStore
from kazsocial.modules.channels.notifications import NotificationMessage as NotificationMessage
from kazsocial.modules.channels.notifications import Urgency as Urgency

NotificationStore.__module__ = __name__

ChannelConnectionId = NewType("ChannelConnectionId", UUID)
ChannelLinkId = NewType("ChannelLinkId", UUID)
ChannelMessageId = NewType("ChannelMessageId", UUID)
OutboxId = NewType("OutboxId", UUID)


class ChannelKind(StrEnum):
    TELEGRAM = "telegram"
    DISCORD = "discord"
    SLACK = "slack"
    WHATSAPP = "whatsapp"
    TEAMS = "teams"
    GOOGLE_CHAT = "google_chat"
    WEBEX = "webex"
    MATTERMOST = "mattermost"
    ROCKET_CHAT = "rocket_chat"
    MATRIX = "matrix"
    ZULIP = "zulip"
    ZOOM_CHAT = "zoom_chat"
    THREEMA = "threema"
    WECOM = "wecom"
    LARK = "lark"
    EMAIL = "email"
    SMS = "sms"
    WEB = "web"
    CLI = "cli"
    SIGNAL = "signal"
    VIBER = "viber"
    LINE = "line"


class RefusedByApp(RefusedBeforeEffect):
    """The chat app answered and refused the send, and would refuse it again.

    Nothing was delivered. An approval card refused this way is settled: it is
    not tried again. Raise plain ``RefusedBeforeEffect`` when a later try may
    pass, and neither when it is not known whether the message arrived.
    """


class ChatType(StrEnum):
    DIRECT = "direct"
    GROUP = "group"
    CHANNEL = "channel"  # a broadcast or server channel
    THREAD = "thread"


class MessageKind(StrEnum):
    TEXT = "text"
    COMMAND = "command"
    BUTTON_PRESS = "button_press"
    FORM_SUBMIT = "form_submit"
    FILE = "file"
    IMAGE = "image"
    VOICE = "voice"
    REACTION = "reaction"
    EDITED = "edited"
    DELETED = "deleted"
    RECEIPT = "receipt"  # a delivery or read receipt pushed by the chat app
    MEMBER_JOINED = "member_joined"
    MEMBER_LEFT = "member_left"
    BOT_ADDED = "bot_added"
    BOT_REMOVED = "bot_removed"
    SYSTEM = "system"


class Capability(StrEnum):
    """What a chat app's official API supports."""

    BUTTONS = "buttons"
    FORMS = "forms"  # modals, adaptive card inputs
    THREADS = "threads"
    FILES = "files"
    VOICE_NOTES = "voice_notes"
    EDITS = "edits"
    DELETES = "deletes"
    REACTIONS = "reactions"
    DELIVERY_RECEIPTS = "delivery_receipts"
    READ_RECEIPTS = "read_receipts"
    TYPING = "typing"
    MENTIONS = "mentions"
    GROUPS = "groups"
    COMMAND_MENU = "command_menu"  # commands registered with the app
    RICH_TEXT = "rich_text"
    WEBHOOKS = "webhooks"
    LONG_POLLING = "long_polling"
    LENGTH = "length"  # the app limits how long one message may be
    SOCKET = "socket"  # a persistent connection (Socket Mode, gateway, IMAP IDLE)
    PROACTIVE = "proactive"  # may message a person first
    END_TO_END = "end_to_end"


@dataclass(frozen=True, slots=True)
class ChannelCapability:
    """One capability a chat app supports, declared by its channel module.

    ``id`` and ``title`` are the registry fields. ``capability`` is what the
    app can do. A module declares what it supports in its own ``kinds.py``,
    so the central mapping is only the built-in fallback.
    """

    id: str
    title: Bilingual
    capability: Capability


class TextFormat(StrEnum):
    PLAIN = "plain"
    MARKDOWN = "markdown"
    HTML = "html"


class ButtonStyle(StrEnum):
    DEFAULT = "default"
    PRIMARY = "primary"
    DANGER = "danger"


class DeliveryState(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    UNKNOWN = "unknown"  # may or may not have arrived; never resent blindly


class LinkStatus(StrEnum):
    PENDING = "pending"  # a code was issued and not redeemed
    ACTIVE = "active"
    REVOKED = "revoked"


class CardStatus(StrEnum):
    """What an approval card is.

    ``void`` means the draft version changed, or the subject fingerprint changed
    or could not be compared, after the card was shown.
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"
    VOID = "void"


@dataclass(frozen=True, slots=True)
class ApprovalCardRecord:
    """``channel_approval_cards``: one card for one subject and one linked member.

    A draft card keeps ``draft_id`` and ``draft_version``. Any other subject keeps
    ``shown_digest``. Accepted once per member, before it expires. The card is not
    the approval: accepting or rejecting it writes ``approval_decisions``.
    """

    id: UUID
    approval_request_id: UUID
    link_id: ChannelLinkId
    member_id: MemberId
    expires_at: datetime
    status: CardStatus
    draft_id: UUID | None = None
    draft_version: int | None = None
    shown_digest: str = ""
    channel: str = ""
    channel_message_id: UUID | None = None
    decided_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ChannelConnection:
    """One bot or app of one chat app, for one organisation. Secrets are vault references."""

    id: ChannelConnectionId
    kind: str
    name: str
    adapter: str  # the option id of the adapter
    workspace_id: WorkspaceId | None = None
    bot_identity: str = ""
    settings: Mapping[str, str] = field(default_factory=dict)
    secret_refs: Mapping[str, str] = field(default_factory=dict)
    #: In groups, answer only when the bot is mentioned or replied to.
    mention_gated: bool = True
    groups_allowed: bool = False
    #: Only linked members are answered; everyone else is told how to link.
    linked_only: bool = True
    enabled: bool = True
    default_locale: Locale = Locale.EN


@dataclass(frozen=True, slots=True)
class ConnectionCheck:
    ok: bool
    bot_identity: str = ""
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WebhookReply:
    """What to answer a chat app's handshake or challenge with."""

    status: int = 200
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Button:
    label: str
    payload: str  # an opaque, signed reference; never an instruction
    style: ButtonStyle = ButtonStyle.DEFAULT
    url: str | None = None


@dataclass(frozen=True, slots=True)
class FileRef:
    name: str
    mime_type: str
    size: int
    external_id: str = ""
    url: str = ""


@dataclass(frozen=True, slots=True)
class OutgoingFile:
    name: str
    mime_type: str
    object_ref: str  # where the bytes are, in object storage
    caption: str = ""


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    text: str
    locale: Locale = Locale.EN
    text_format: TextFormat = TextFormat.PLAIN
    buttons: tuple[Button, ...] = ()
    thread_ref: str | None = None
    reply_to: str | None = None
    silent: bool = False


@dataclass(frozen=True, slots=True)
class OutgoingCard:
    """A message with a title, facts and buttons: an approval card, above all."""

    title: str
    body: str
    locale: Locale = Locale.EN
    facts: tuple[tuple[str, str], ...] = ()
    buttons: tuple[Button, ...] = ()
    #: Text commands that do what the buttons do, for apps and readers without buttons.
    text_fallback: str = ""
    image_ref: str | None = None
    thread_ref: str | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """One event from a chat app, as parsed before the organisation is known."""

    kind: MessageKind
    chat_id: str
    chat_type: ChatType
    sender_id: str
    external_id: str
    received_at: datetime
    sender_name: str = ""
    text: str = ""
    thread_ref: str | None = None
    reply_to: str | None = None
    mentions_bot: bool = False
    command: str | None = None
    args: tuple[str, ...] = ()
    button_payload: str | None = None
    #: What to acknowledge a button press with. It may hold a token, so no repr shows it.
    callback_ref: str | None = field(default=None, repr=False)
    form_values: Mapping[str, str] = field(default_factory=dict)
    files: tuple[FileRef, ...] = ()
    receipt_state: DeliveryState | None = None
    locale_hint: Locale | None = None
    connection_id: ChannelConnectionId | None = None  # filled in once routed


@dataclass(frozen=True, slots=True)
class SentMessage:
    external_id: str
    chat_id: str
    thread_ref: str | None = None


@dataclass(frozen=True, slots=True)
class DeliveryReceipt:
    external_id: str
    state: DeliveryState
    at: datetime
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ChatInfo:
    chat_id: str
    chat_type: ChatType
    title: str = ""
    member_count: int | None = None


@dataclass(frozen=True, slots=True)
class ChatUser:
    user_id: str
    display_name: str
    handle: str = ""
    locale: Locale | None = None
    is_bot: bool = False


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """A chat command, registered with the app's command menu where it has one."""

    name: str
    description: Bilingual
    args: tuple[str, ...] = ()
    permission: str | None = None
    direct_only: bool = False


@dataclass(frozen=True, slots=True)
class ChannelLink:
    """A member's identity on one chat app."""

    id: ChannelLinkId
    member_id: MemberId
    kind: str
    chat_user_id: str
    status: LinkStatus
    linked_at: datetime | None = None
    connection_id: ChannelConnectionId | None = None
    direct_chat_id: str | None = None


@dataclass(frozen=True, slots=True)
class LinkCode:
    """A one-time code a member types to the bot in a direct chat; kept only as a digest."""

    code: str
    kind: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class OutboxItem:
    id: OutboxId
    connection_id: ChannelConnectionId
    chat_id: str
    state: DeliveryState
    created_at: datetime
    message: OutgoingMessage | None = None
    card: OutgoingCard | None = None
    file: OutgoingFile | None = None
    member_id: MemberId | None = None
    attempts: int = 0
    next_attempt_at: datetime | None = None
    external_id: str | None = None
    effect_id: UUID | None = None
    detail: str = ""
    #: The approval request whose draft the words come from: they go when it goes.
    approval_request_id: UUID | None = None


#: What each chat app's official API supports, for the services to plan around
#: (a card falls back to text commands where there are no buttons).
CAPABILITIES: dict[ChannelKind, frozenset[Capability]] = {
    ChannelKind.TELEGRAM: frozenset(
        {
            Capability.BUTTONS,
            Capability.THREADS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.LONG_POLLING,
        }
    ),
    ChannelKind.DISCORD: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.SLACK: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.WHATSAPP: frozenset(
        {
            Capability.BUTTONS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.REACTIONS,
            Capability.DELIVERY_RECEIPTS,
            Capability.READ_RECEIPTS,
            Capability.TYPING,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
            Capability.END_TO_END,
        }
    ),
    ChannelKind.TEAMS: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
            Capability.READ_RECEIPTS,
        }
    ),
    ChannelKind.GOOGLE_CHAT: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.WEBEX: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.MATTERMOST: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.ROCKET_CHAT: frozenset(
        {
            Capability.BUTTONS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.MATRIX: frozenset(
        {
            Capability.THREADS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.READ_RECEIPTS,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.RICH_TEXT,
            Capability.LONG_POLLING,
            Capability.PROACTIVE,
            Capability.END_TO_END,
        }
    ),
    ChannelKind.ZULIP: frozenset(
        {
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.TYPING,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.LONG_POLLING,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.ZOOM_CHAT: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.THREEMA: frozenset(
        {
            Capability.FILES,
            Capability.DELIVERY_RECEIPTS,
            Capability.READ_RECEIPTS,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
            Capability.END_TO_END,
        }
    ),
    ChannelKind.WECOM: frozenset(
        {
            Capability.BUTTONS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.LARK: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.MENTIONS,
            Capability.GROUPS,
            Capability.COMMAND_MENU,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
            Capability.READ_RECEIPTS,
        }
    ),
    ChannelKind.EMAIL: frozenset(
        {
            Capability.THREADS,
            Capability.FILES,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.SOCKET,
            Capability.PROACTIVE,
            Capability.DELIVERY_RECEIPTS,
        }
    ),
    ChannelKind.SMS: frozenset(
        {
            Capability.DELIVERY_RECEIPTS,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.WEB: frozenset(
        {
            Capability.BUTTONS,
            Capability.FORMS,
            Capability.THREADS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.EDITS,
            Capability.DELETES,
            Capability.REACTIONS,
            Capability.READ_RECEIPTS,
            Capability.TYPING,
            Capability.RICH_TEXT,
            Capability.SOCKET,
            Capability.PROACTIVE,
        }
    ),
    ChannelKind.CLI: frozenset({Capability.FILES, Capability.RICH_TEXT, Capability.SOCKET}),
    ChannelKind.SIGNAL: frozenset(
        {
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.REACTIONS,
            Capability.DELIVERY_RECEIPTS,
            Capability.READ_RECEIPTS,
            Capability.TYPING,
            Capability.GROUPS,
            Capability.SOCKET,
            Capability.PROACTIVE,
            Capability.END_TO_END,
        }
    ),
    ChannelKind.VIBER: frozenset(
        {
            Capability.BUTTONS,
            Capability.FILES,
            Capability.DELIVERY_RECEIPTS,
            Capability.READ_RECEIPTS,
            Capability.WEBHOOKS,
            Capability.RICH_TEXT,
        }
    ),
    ChannelKind.LINE: frozenset(
        {
            Capability.BUTTONS,
            Capability.FILES,
            Capability.VOICE_NOTES,
            Capability.GROUPS,
            Capability.MENTIONS,
            Capability.RICH_TEXT,
            Capability.WEBHOOKS,
            Capability.PROACTIVE,
        }
    ),
}


class ChannelPort(Port):
    """One chat app. Every method is here from day 0; an app without a feature refuses it before acting."""

    #: The words this app expects when a delivery was taken. None: an empty answer.
    WEBHOOK_ANSWER: ClassVar[DeliveryAnswer | None] = None

    #: True for an app where a thread hangs under one message (Slack, Teams,
    #: Discord). The desk then keeps one approval and its edits in one thread:
    #: ``start_thread`` returns the thread under that message, the existing one
    #: if there is one; ``thread_ref`` sends into it; and ``parse_webhook``
    #: reports a message inside it with the parent chat as ``chat_id``.
    THREADS_UNDER_MESSAGES: ClassVar[bool] = False

    #: True for an app that delivers over a connection held open (socket mode,
    #: a gateway): the worker then holds ``open_stream`` for each connection.
    STREAMS: ClassVar[bool] = False
    STREAM_IDLE_S: ClassVar[float] = 120.0

    async def open_stream(
        self, ctx: Context, connection: ChannelConnection, cursor: str | None,
    ) -> AsyncIterator[StreamEvent]:
        """Connect, resume from *cursor*, and yield ``IncomingMessage`` items as they arrive.

        What you yield is acted on and its cursor saved before your generator
        goes on, so acknowledge after the ``yield``.
        """
        raise NotWired("runtime.intake.stream")
        yield  # pragma: no cover - makes this an async generator

    @pure
    @tenantless
    @abstractmethod
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        """Whether a raw webhook is signed by the chat app, in constant time.

        The check uses the secret and the body. It does not call the chat app.
        An empty secret, or a signature that cannot be proved, is false.
        """

    @pure
    @tenantless
    @abstractmethod
    async def handshake(
        self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply | None:
        """Answer a URL-verification challenge or ping; ``None`` when the request is not one.

        The echo is computed from the request. It does not call the chat app.
        """

    @pure
    @tenantless
    @abstractmethod
    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]:
        """Turn a raw webhook into incoming messages. Parsing does not call the chat app."""

    @abstractmethod
    async def connect(self, ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck:
        """Check the bot's credentials, read its identity and register the webhook where the app has one."""

    @abstractmethod
    async def disconnect(self, ctx: Context, connection: ChannelConnection) -> None:
        """Remove the webhook and stop receiving."""

    @abstractmethod
    async def health(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        """Whether the connection works now."""

    @abstractmethod
    async def start_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        """Start a long poll or a persistent connection, for apps or installs with no public webhook."""

    @abstractmethod
    async def stop_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        """Stop the long poll or persistent connection, waiting a bounded time."""

    @abstractmethod
    async def register_commands(
        self, ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]
    ) -> None:
        """Publish the command menu, in English and Arabic where the app supports languages."""

    @abstractmethod
    async def send_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage
    ) -> SentMessage:
        """Send a message. Raises ``UnknownOutcome`` when it may or may not have arrived."""

    @abstractmethod
    async def send_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard
    ) -> SentMessage:
        """Send a card with buttons (inline keyboard, Block Kit, Adaptive Card, interactive message)."""

    @abstractmethod
    async def update_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard
    ) -> None:
        """Replace a card, e.g. its buttons with "Approved by ..." once decided."""

    @abstractmethod
    async def edit_message(
        self,
        ctx: Context,
        connection: ChannelConnection,
        chat_id: str,
        external_id: str,
        message: OutgoingMessage,
    ) -> None:
        """Edit a message the bot sent."""

    @abstractmethod
    async def delete_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> None:
        """Delete a message the bot sent."""

    @abstractmethod
    async def acknowledge(
        self, ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None
    ) -> None:
        """Acknowledge a button press or form, within the app's deadline."""

    @abstractmethod
    async def send_file(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile
    ) -> SentMessage:
        """Send a file."""

    @abstractmethod
    async def download_file(
        self, ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int
    ) -> bytes:
        """Fetch an attached file or voice note, refusing anything over *max_bytes*."""

    @abstractmethod
    async def send_typing(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        """Show that the bot is working."""

    @abstractmethod
    async def react(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str
    ) -> None:
        """React to a message."""

    @abstractmethod
    async def start_thread(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str
    ) -> str:
        """Open a thread under a message; return the thread reference."""

    @abstractmethod
    async def open_direct_chat(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str:
        """The direct chat with a person, opened if the app allows the bot to write first."""

    @abstractmethod
    async def chat_info(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo:
        """What a chat is (direct, group, channel)."""

    @abstractmethod
    async def user_info(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser:
        """Who a chat user is."""

    @abstractmethod
    async def delivery_status(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> DeliveryReceipt:
        """Ask the app whether a message arrived, where it can tell."""

    @abstractmethod
    async def leave_chat(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        """Leave a group the bot should not be in."""


class ChannelStore(Port):
    """Connections and the message log (``channel_connections``, ``channel_messages``)."""

    @abstractmethod
    async def create_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        """Save a new connection."""

    @abstractmethod
    async def update_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        """Change a connection."""

    @abstractmethod
    async def delete_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        """Delete a connection."""

    @abstractmethod
    async def get_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> ChannelConnection:
        """One connection."""

    @abstractmethod
    async def list_connections(
        self, ctx: Context, kind: str | None = None
    ) -> tuple[ChannelConnection, ...]:
        """The organisation's connections, optionally of one chat app."""

    @tenantless
    @abstractmethod
    async def route(self, webhook_key: str) -> tuple[TenantId, ChannelConnection] | None:
        """The organisation and connection a webhook path belongs to."""

    @abstractmethod
    async def record_message(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> ChannelMessageId | None:
        """Keep an incoming message; ``None`` when it was already seen (a replayed webhook)."""

    @abstractmethod
    async def history(
        self, ctx: Context, connection_id: ChannelConnectionId, chat_id: str, page: PageRequest
    ) -> PageOf[IncomingMessage]:
        """A chat's recent messages."""

    async def record_health(
        self, ctx: Context, connection_id: ChannelConnectionId, error_code: str | None
    ) -> None:
        """Keep the last health check's error code; None when it passed."""
        self._not_wired()

    async def card_messages(self, ctx: Context, request_id: UUID) -> tuple:
        """Where a request's cards are: (row id, connection id, chat id, message id)."""
        self._not_wired()


class ChannelLinkStore(Port):
    """Members' chat identities and link codes (``channel_links``)."""

    @abstractmethod
    async def issue_code(
        self, ctx: Context, member_id: MemberId, kind: str, connection_id: ChannelConnectionId,
    ) -> LinkCode:
        """A one-time code for one connection. It replaces that member's earlier code there.

        The connection is an argument. The store keeps no per-call connection in its config.
        """

    @abstractmethod
    async def redeem_code(
        self,
        ctx: Context,
        connection_id: ChannelConnectionId,
        code: str,
        chat_user_id: str,
        chat_type: ChatType,
        direct_chat_id: str,
    ) -> ChannelLink | None:
        """Link the sender and the direct chat, in one step.

        The code is spent only when it is unspent, unrevoked and unexpired.
        Both identities are stored in that same statement. A second redemption
        cannot replace them. A code seen in a group or on another app is
        burned, linking nobody; outside a direct chat that does not depend on
        the sender's attempt allowance.
        """

    @abstractmethod
    async def take_attempt(self, ctx: Context, kind: str, chat_user_id: str) -> bool:
        """Count a code attempt before reading it; ``False`` once the sender is over the limit."""

    @abstractmethod
    async def member_for(self, ctx: Context, kind: str, chat_user_id: str) -> MemberId | None:
        """The member a chat identity is linked to."""

    @abstractmethod
    async def links_of(self, ctx: Context, member_id: MemberId) -> tuple[ChannelLink, ...]:
        """A member's linked chat identities."""

    @abstractmethod
    async def card_recipients(
        self, ctx: Context, connection_id: ChannelConnectionId,
    ) -> tuple[ChannelLink, ...]:
        """Every active link with a direct chat on one connection, in one read."""

    @abstractmethod
    async def list_links(
        self, ctx: Context, page: PageRequest, kind: str | None = None
    ) -> PageOf[ChannelLink]:
        """Every link of the organisation."""

    @abstractmethod
    async def unlink(self, ctx: Context, link_id: ChannelLinkId) -> None:
        """Unlink; whatever still waits for that chat identity is dropped."""

    @abstractmethod
    async def set_direct_chat(self, ctx: Context, link_id: ChannelLinkId, direct_chat_id: str) -> None:
        """Remember the direct chat where the member gets their cards."""


class ChannelOutbox(Port):
    """Every send, kept until it is known to be delivered, failed or unknown (``channel_outbox``)."""

    @abstractmethod
    async def enqueue(self, ctx: Context, item: OutboxItem) -> OutboxId:
        """Queue a send."""

    @abstractmethod
    async def claim_due(self, ctx: Context, limit: int) -> tuple[OutboxItem, ...]:
        """Lease the sends that are due, so no two workers send the same one."""

    @abstractmethod
    async def mark_sent(self, ctx: Context, item_id: OutboxId, external_id: str) -> None:
        """The chat app accepted the send."""

    @abstractmethod
    async def mark_failed(
        self, ctx: Context, item_id: OutboxId, detail: str, retry_at: datetime | None
    ) -> None:
        """The chat app refused the send; retry at *retry_at* when it was refused before acting."""

    @abstractmethod
    async def mark_unknown(self, ctx: Context, item_id: OutboxId, detail: str) -> None:
        """The send may or may not have arrived; a person or a status check decides, never a blind retry."""

    @abstractmethod
    async def record_receipt(self, ctx: Context, receipt: DeliveryReceipt) -> None:
        """A delivery or read receipt for a sent message."""

    @abstractmethod
    async def get_item(self, ctx: Context, item_id: OutboxId) -> OutboxItem:
        """One send."""

    @abstractmethod
    async def list_items(
        self, ctx: Context, page: PageRequest, state: DeliveryState | None = None
    ) -> PageOf[OutboxItem]:
        """Sends, optionally in one state."""

    async def claim(self, ctx: Context, item_id: OutboxId) -> OutboxItem | None:
        """Lease one queued send; None when it is not due or another holds it."""
        self._not_wired()

    async def note_effect(self, ctx: Context, item_id: OutboxId, effect_id: UUID) -> None:
        """The journal row this send runs under, stored before it leaves."""
        self._not_wired()
