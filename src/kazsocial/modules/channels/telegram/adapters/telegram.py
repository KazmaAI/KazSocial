"""Telegram, through the Telegram Bot API: a webhook with a secret-token header or long polling, inline
keyboards and callback queries for cards, getFile for voice notes."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.modules.channels.ports import (
    ChannelConnection,
    ChannelPort,
    ChatInfo,
    ChatType,
    ChatUser,
    CommandSpec,
    ConnectionCheck,
    DeliveryReceipt,
    FileRef,
    IncomingMessage,
    MessageKind,
    OutgoingCard,
    OutgoingFile,
    OutgoingMessage,
    RefusedByApp,
    SentMessage,
    WebhookReply,
)
from kazsocial.modules.security.ports import (
    SignatureEncoding,
    SignatureScheme,
    verify_signed_request,
)

#: Telegram's webhook check is a shared token, not a signature: the secret
#: itself in one header, no timestamp, nothing signed (setWebhook's
#: ``secret_token``, core.telegram.org/bots/api, read 17 Dec 2026).
WEBHOOK_SCHEME = SignatureScheme(
    shared_token=True,
    signature_header="X-Telegram-Bot-Api-Secret-Token",
    timestamp_header=None,
    message_id_header=None,
    signed="",
    signature_encoding=SignatureEncoding.TEXT,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)


class TelegramChannel(Adapter, ChannelPort):
    """Telegram, through the Telegram Bot API.

    Read on 17 Dec 2026 (core.telegram.org/bots/api, Bot API 10.5 of 22 Nov 2026).
    A call is ``POST {base}/bot<token>/<method>`` with a JSON body. ``base`` is
    configuration: the real host is ``api.telegram.org``, and a test points it
    at 127.0.0.1. The response is ``ok`` and ``result``, or ``ok`` false with
    ``error_code`` and ``description``. The token is a vault reference. The
    HTTP client masks it in logs, exceptions, metric labels and repr. The
    other methods raise ``NotWired``.
    """

    option_id = "channel.telegram"

    async def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        """Telegram's webhook secret token, compared in constant time.

        Telegram sends the secret itself in ``X-Telegram-Bot-Api-Secret-Token``
        (setWebhook's ``secret_token``); it signs nothing. The scheme is data:
        a shared token, one header, no timestamp. Every failure is false.
        """
        return verify_signed_request(
            WEBHOOK_SCHEME, secret, headers, body, now=0.0, tolerance_s=0,
        )

    async def handshake(
        self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply | None:
        del headers, query, body
        return None

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]:
        import json
        from datetime import datetime, timezone

        del headers
        try:
            payload = json.loads(body.decode())
        except (UnicodeError, ValueError, RecursionError):
            return ()
        found = _incoming(payload, datetime.now(timezone.utc))
        return () if found is None else (found,)

    async def connect(self, ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck:
        del webhook_url
        if not await _webhook_secret(self, ctx, connection):
            return ConnectionCheck(
                ok=False, problems=("The webhook secret is missing. سر الويب هوك غير موجود.",),
            )
        self._not_wired()

    async def disconnect(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def health(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        self._not_wired()

    async def start_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def stop_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def register_commands(
        self, ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]
    ) -> None:
        self._not_wired()

    async def send_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage
    ) -> SentMessage:
        sent = await _post(self, ctx, connection, "sendMessage", {"chat_id": chat_id, "text": message.text})
        return SentMessage(external_id=sent, chat_id=chat_id)

    async def send_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard
    ) -> SentMessage:
        buttons = [
            [{"text": button.label, "callback_data": button.payload}] for button in card.buttons
        ]
        sent = await _post(self, ctx, connection, "sendMessage", {
            "chat_id": chat_id,
            "text": f"{card.title}\n{card.body}",
            "reply_markup": {"inline_keyboard": buttons},
        })
        return SentMessage(external_id=sent, chat_id=chat_id)

    async def update_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard
    ) -> None:
        buttons = [
            [{"text": button.label, "callback_data": button.payload}] for button in card.buttons
        ]
        await _call(self, ctx, connection, "editMessageText", {
            "chat_id": chat_id,
            "message_id": int(external_id),
            "text": f"{card.title}\n{card.body}",
            "reply_markup": {"inline_keyboard": buttons},
        }, unchanged_is_done=True)

    async def edit_message(
        self,
        ctx: Context,
        connection: ChannelConnection,
        chat_id: str,
        external_id: str,
        message: OutgoingMessage,
    ) -> None:
        self._not_wired()

    async def delete_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> None:
        await _call(self, ctx, connection, "deleteMessage", {
            "chat_id": chat_id, "message_id": int(external_id),
        })

    async def acknowledge(
        self, ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None
    ) -> None:
        """answerCallbackQuery: the press stops waiting, and *text* is shown to the presser."""
        payload = {"callback_query_id": callback_ref}
        if text:
            payload["text"] = text[:200]  # the Bot API's limit
        await _call(self, ctx, connection, "answerCallbackQuery", payload)

    async def send_file(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile
    ) -> SentMessage:
        self._not_wired()

    async def download_file(
        self, ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int
    ) -> bytes:
        self._not_wired()

    async def send_typing(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        self._not_wired()

    async def react(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str
    ) -> None:
        self._not_wired()

    async def start_thread(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str
    ) -> str:
        self._not_wired()

    async def open_direct_chat(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str:
        self._not_wired()

    async def chat_info(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo:
        self._not_wired()

    async def user_info(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser:
        self._not_wired()

    async def delivery_status(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> DeliveryReceipt:
        self._not_wired()

    async def leave_chat(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        self._not_wired()


def _field(value: object, *names: str) -> object:
    """The nested field, or None when any step of the way is not an object."""
    for name in names:
        if not isinstance(value, dict):
            return None
        value = value.get(name)
    return value


def _id(value: object) -> str:
    """A Telegram identifier: a number or a string. Anything else is empty."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        return ""
    return str(value)


def _chat_type(chat: object) -> ChatType:
    """Only ``private`` is a chat that one person reads.

    A group, a supergroup, a channel, and a kind that is missing or unknown are
    not: a link code typed there never makes it anybody's private chat.
    """
    kind = _field(chat, "type")
    if kind == "private":
        return ChatType.DIRECT
    return ChatType.CHANNEL if kind == "channel" else ChatType.GROUP


def _incoming(payload: object, now) -> IncomingMessage | None:
    """The message or button press in one update, or None for any other shape."""
    query = _field(payload, "callback_query")
    if query is not None:
        chat = _id(_field(query, "message", "chat", "id"))
        sender = _id(_field(query, "from", "id"))
        press = _id(_field(query, "id"))
        data = _field(query, "data")
        if not (chat and sender and press and isinstance(data, str)):
            return None
        return IncomingMessage(
            kind=MessageKind.BUTTON_PRESS, chat_id=chat,
            chat_type=_chat_type(_field(query, "message", "chat")),
            sender_id=sender, external_id=press, received_at=now,
            button_payload=data, callback_ref=press,
        )
    chat = _id(_field(payload, "message", "chat", "id"))
    sender = _id(_field(payload, "message", "from", "id"))
    number = _id(_field(payload, "message", "message_id"))
    text = _field(payload, "message", "text")
    if not (chat and sender and number and isinstance(text, str)):
        return None
    return IncomingMessage(
        kind=MessageKind.TEXT, chat_id=chat,
        chat_type=_chat_type(_field(payload, "message", "chat")),
        sender_id=sender, external_id=number, received_at=now, text=text,
    )


async def _post(adapter, ctx: Context, connection: ChannelConnection, method: str, payload: dict) -> str:
    """One method that makes a message. Returns the message's id."""
    result = await _call(adapter, ctx, connection, method, payload)
    try:
        return str(result["message_id"])
    except (KeyError, TypeError):
        raise ConfigError("The channel refused the send. رفضت القناة الإرسال.") from None


async def _call(
    adapter, ctx: Context, connection: ChannelConnection, method: str, payload: dict,
    *, unchanged_is_done: bool = False,
):
    """POST one Bot API method. The token is in the path, and the client masks it."""
    import json
    from urllib.parse import urlsplit

    from kazsocial.modules.security.ports import OutboundRequest

    # Everything up to the request can fail only before anything leaves.
    try:
        http = adapter.config.get("http")
        if http is None:
            raise ConfigError("The HTTP client is not configured. عميل HTTP غير مهيأ.")
        base = str(adapter.config.get("base_url", "")).rstrip("/")
        parsed = urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ConfigError("The channel address is not set. عنوان القناة غير محدد.")
        token = await _token(adapter, ctx, connection)
        request = OutboundRequest(
            method="POST",
            url=f"{base}/bot{token}/{method}",
            headers={"content-type": "application/json"},
            body=json.dumps(payload).encode(),
            timeout_s=float(adapter.config.get("timeout_s", 30)),
            allow_http=parsed.scheme == "http",
            allow_private=bool(adapter.config.get("allow_private", False)),
        )
    except Exception as exc:
        raise RefusedBeforeEffect(
            "Nothing was sent: the channel is not ready. لم يُرسل شيء: القناة غير جاهزة.",
            reason="channel_not_ready",
        ) from exc
    response = await http.request(ctx, request)
    # Telegram answered and did nothing: too many requests, or a token or
    # address that an administrator can still put right.
    if response.status in (401, 404, 429):
        raise RefusedBeforeEffect(
            "The chat app refused the send for now. رفض تطبيق المحادثة الإرسال الآن.",
            reason="chat_refused_for_now",
        )
    try:
        data = json.loads(response.body.decode())
    except (UnicodeError, json.JSONDecodeError):
        raise ConfigError("The channel refused the send. رفضت القناة الإرسال.") from None
    if (
        unchanged_is_done and isinstance(data, dict)
        and "message is not modified" in str(data.get("description", ""))
    ):
        return None  # it already says this
    # A bad request or a blocked bot: the same call would be refused again.
    if response.status in (400, 403) and isinstance(data, dict) and data.get("ok") is False:
        raise RefusedByApp(
            "The chat app refused the send. رفض تطبيق المحادثة الإرسال.",
            reason="chat_refused",
        )
    # Anything else that is not a clear success may have been delivered.
    if response.status >= 400 or not isinstance(data, dict) or not data.get("ok"):
        raise ConfigError("The channel refused the send. رفضت القناة الإرسال.")
    return data.get("result")


async def _reveal(vault, ctx: Context, ref: str) -> object:
    """The value behind *ref*. ``SecretStorePort`` has ``resolve`` and no ``reveal``."""
    resolve = getattr(vault, "resolve", None)
    if resolve is None:
        return await vault.reveal(ref)
    from kazsocial.modules.security.ports import parse_secret_uri

    return (await resolve(ctx, parse_secret_uri(ref))).reveal()


async def _webhook_secret(adapter, ctx: Context, connection: ChannelConnection) -> str:
    """The configured webhook secret, or empty when it is missing."""
    ref = connection.secret_refs.get("webhook_secret", "")
    vault = adapter.config.get("secrets")
    if not ref or vault is None:
        return ""
    revealed = await _reveal(vault, ctx, ref)
    if not isinstance(revealed, str) or not revealed.strip():
        return ""
    return revealed


async def _token(adapter, ctx: Context, connection: ChannelConnection) -> str:
    ref = connection.secret_refs.get("bot_token", "")
    vault = adapter.config.get("secrets")
    if vault is None or not ref:
        raise ConfigError("The channel secret is missing. سر القناة غير موجود.")
    revealed = await _reveal(vault, ctx, ref)
    if not isinstance(revealed, str) or not revealed:
        raise ConfigError("The channel secret is missing. سر القناة غير موجود.")
    return revealed
