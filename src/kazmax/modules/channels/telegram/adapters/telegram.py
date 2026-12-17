"""Telegram, through the Telegram Bot API: a webhook with a secret-token header or long polling, inline
keyboards and callback queries for cards, getFile for voice notes."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.kernel.context import Context
from kazmax.kernel.errors import ConfigError
from kazmax.modules.channels.ports import (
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
    SentMessage,
    WebhookReply,
)


class TelegramChannel(Adapter, ChannelPort):
    """Telegram, through the Telegram Bot API.

    The Company path verifies the webhook secret, parses the update, and sends
    a card. The bot token is a vault reference and is never placed in the URL.
    The other methods raise ``NotWired``.
    """

    option_id = "channel.telegram"

    async def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        import hmac

        del body
        found = ""
        for key, value in headers.items():
            if key.lower() == "x-telegram-bot-api-secret-token":
                found = value
                break
        return hmac.compare_digest(found, secret)

    async def handshake(
        self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply | None:
        self._not_wired()

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]:
        import json
        from datetime import datetime, timezone

        del headers
        try:
            payload = json.loads(body.decode())
        except (UnicodeError, json.JSONDecodeError):
            return ()
        now = datetime.now(timezone.utc)
        query = payload.get("callback_query")
        if isinstance(query, dict):
            message = query.get("message") or {}
            chat = message.get("chat") or {}
            sender = query.get("from") or {}
            return (IncomingMessage(
                kind=MessageKind.BUTTON_PRESS, chat_id=str(chat.get("id", "")),
                chat_type=ChatType.DIRECT, sender_id=str(sender.get("id", "")),
                external_id=str(query.get("id", "")), received_at=now,
                button_payload=str(query.get("data", "")),
                callback_ref=str(query.get("id", "")),
            ),)
        message = payload.get("message")
        if not isinstance(message, dict):
            return ()
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        return (IncomingMessage(
            kind=MessageKind.TEXT, chat_id=str(chat.get("id", "")), chat_type=ChatType.DIRECT,
            sender_id=str(sender.get("id", "")), external_id=str(message.get("message_id", "")),
            received_at=now, text=str(message.get("text", "")),
        ),)

    async def connect(self, ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck:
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
        del ctx
        sent = await _post(self, connection, "/sendMessage", {"chat_id": chat_id, "text": message.text})
        return SentMessage(external_id=sent, chat_id=chat_id)

    async def send_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard
    ) -> SentMessage:
        del ctx
        buttons = [
            [{"text": button.label, "callback_data": button.payload}] for button in card.buttons
        ]
        sent = await _post(self, connection, "/sendMessage", {
            "chat_id": chat_id,
            "text": f"{card.title}\n{card.body}",
            "reply_markup": {"inline_keyboard": buttons},
        })
        return SentMessage(external_id=sent, chat_id=chat_id)

    async def update_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard
    ) -> None:
        self._not_wired()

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
        self._not_wired()

    async def acknowledge(
        self, ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None
    ) -> None:
        self._not_wired()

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


async def _post(adapter, connection: ChannelConnection, path: str, payload: dict) -> str:
    """POST to loopback. The bot token is a header, never part of the URL."""
    import asyncio
    import json
    from urllib.parse import urlparse

    base = str(adapter.config.get("base_url", ""))
    parsed = urlparse(base)
    if parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.scheme not in {"http", "https"}:
        raise ConfigError("The channel address is not local. عنوان القناة ليس محليا.")
    token = await _token(adapter, connection)
    body = json.dumps(payload).encode()
    port = parsed.port or 80
    header = (
        f"POST {path} HTTP/1.1\r\nHost: {parsed.hostname}:{port}\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
        f"X-Bot-Token: {token}\r\nConnection: close\r\n\r\n"
    ).encode()
    try:
        reader, writer = await asyncio.open_connection(parsed.hostname or "127.0.0.1", port)
        writer.write(header + body)
        await writer.drain()
        raw = await reader.read()
        writer.close()
        await writer.wait_closed()
    except OSError:
        raise ConfigError("The channel did not answer. القناة لم تجب.") from None
    head = raw.split(b"\r\n", 1)[0]
    status = head.split(b" ")[1] if head.startswith(b"HTTP/") and len(head.split(b" ")) > 1 else b""
    if status != b"200":
        raise ConfigError("The channel refused the send. رفضت القناة الإرسال.")
    try:
        data = json.loads(raw.split(b"\r\n\r\n", 1)[-1].decode())
        return str(data.get("result", {}).get("message_id", ""))
    except (UnicodeError, json.JSONDecodeError, AttributeError):
        raise ConfigError("The channel refused the send. رفضت القناة الإرسال.") from None


async def _token(adapter, connection: ChannelConnection) -> str:
    ref = connection.secret_refs.get("bot_token", "")
    vault = adapter.config.get("secrets")
    if vault is None or not ref:
        raise ConfigError("The channel secret is missing. سر القناة غير موجود.")
    revealed = await vault.reveal(ref)
    if not isinstance(revealed, str) or not revealed:
        raise ConfigError("The channel secret is missing. سر القناة غير موجود.")
    return revealed
