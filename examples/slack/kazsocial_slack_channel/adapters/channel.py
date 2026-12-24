"""The staff-channel adapter. Stub methods raise NotWired."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.channels.ports import ChannelPort, RefusedByApp
from kazsocial_slack_channel.checks import slack_signature_ok, text_within_limit


class SlackChannel(Adapter, ChannelPort):
    """Staff channel. A stub method raises NotWired. send_card posts to base_url."""

    option_id = "slack.channel"

    async def verify_webhook(self, headers, body, secret):
        """Slack's v0 signature. An empty secret or a bad signature is false.

        The five-minute window is the page's replay bound. The compare is
        ``hmac.compare_digest``. This method does not call Slack.
        """
        import time

        now = int(self.config.get("now", time.time()))
        payload = body if isinstance(body, (bytes, bytearray)) else b""
        return slack_signature_ok(headers if isinstance(headers, Mapping) else {}, payload, secret, now)

    async def send_message(self, ctx, connection, chat_id, message):
        del ctx, connection, chat_id, message
        self._not_wired()

    async def acknowledge(self, ctx, connection, callback_ref, text=None):
        del ctx, connection, callback_ref, text
        self._not_wired()

    async def chat_info(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def connect(self, ctx, connection, webhook_url):
        del ctx, connection, webhook_url
        self._not_wired()

    async def delete_message(self, ctx, connection, chat_id, external_id):
        del ctx, connection, chat_id, external_id
        self._not_wired()

    async def delivery_status(self, ctx, connection, chat_id, external_id):
        del ctx, connection, chat_id, external_id
        self._not_wired()

    async def disconnect(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def download_file(self, ctx, connection, file, max_bytes):
        del ctx, connection, file, max_bytes
        self._not_wired()

    async def edit_message(self, ctx, connection, chat_id, external_id, message):
        del ctx, connection, chat_id, external_id, message
        self._not_wired()

    async def handshake(self, headers, query, body):
        """url_verification echoes the challenge. Any other request is None.

        An empty body is not a challenge. This does not call Slack.
        """
        del headers, query
        if not isinstance(body, (bytes, bytearray)) or not body:
            return None
        import json

        from kazsocial.modules.channels.ports import WebhookReply

        try:
            payload = json.loads(body.decode())
        except (UnicodeError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict) or payload.get("type") != "url_verification":
            return None
        challenge = payload.get("challenge")
        if not isinstance(challenge, str) or not challenge:
            return None
        return WebhookReply(status=200, body=challenge.encode())

    async def health(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def leave_chat(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def open_direct_chat(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()

    async def parse_webhook(self, headers, body):
        """A simulator message or button. An unreadable body is an empty tuple."""
        import json
        from datetime import datetime, timezone

        from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

        del headers
        if not isinstance(body, (bytes, bytearray)) or not body:
            return ()
        try:
            payload = json.loads(body.decode())
        except (UnicodeError, ValueError, RecursionError):
            return ()
        if not isinstance(payload, dict):
            return ()
        kind = payload.get("type")
        said = "value" if kind == "button" else "text"
        if not all(isinstance(payload.get(name), str) for name in ("channel", "user", "ts", said)):
            return ()
        if not (payload["channel"] and payload["user"] and payload["ts"]):
            return ()
        now = datetime.now(timezone.utc)
        # A direct message's channel id begins with D. A channel or a group,
        # which others read, is never a member's private chat.
        chat_type = ChatType.DIRECT if payload["channel"].startswith("D") else ChatType.GROUP
        if kind == "button":
            return (IncomingMessage(
                kind=MessageKind.BUTTON_PRESS, chat_id=payload["channel"],
                chat_type=chat_type, sender_id=payload["user"],
                external_id=payload["ts"], received_at=now,
                button_payload=payload["value"],
            ),)
        if kind == "message":
            return (IncomingMessage(
                kind=MessageKind.TEXT, chat_id=payload["channel"],
                chat_type=chat_type, sender_id=payload["user"],
                external_id=payload["ts"], received_at=now,
                text=payload["text"],
            ),)
        return ()

    async def react(self, ctx, connection, chat_id, external_id, emoji):
        del ctx, connection, chat_id, external_id, emoji
        self._not_wired()

    async def register_commands(self, ctx, connection, commands):
        del ctx, connection, commands
        self._not_wired()

    async def send_card(self, ctx, connection, chat_id, card):
        """Post one card to the simulator. An empty card is not sent."""
        del connection
        if ctx is None or card is None:
            self._not_wired()
        title = getattr(card, "title", "")
        text = getattr(card, "body", "")
        if not isinstance(title, str) or not isinstance(text, str):
            self._not_wired()
        shown = f"{title}\n{text}".strip()
        if not shown or not text_within_limit(shown):
            self._not_wired()
        settings = self.config.get("settings")
        if settings is None or len(shown) > await settings.value(ctx, "slack.message.max_chars"):
            raise RefusedBeforeEffect(
                "The card is longer than your organisation allows, or that limit is not "
                "available. البطاقة أطول مما تسمح به جهتك، أو أن الحد غير متاح.",
                reason="card_too_long",
            )
        import json

        from kazsocial.modules.channels.ports import SentMessage

        buttons = [
            {"text": button.label, "value": button.payload}
            for button in getattr(card, "buttons", ())
        ]
        payload = await _post(self, ctx, "/card", json.dumps({
            "channel": str(chat_id), "text": shown, "buttons": buttons,
        }).encode())
        if payload is None:
            self._not_wired()
        external = str(payload.get("ts") or "")
        if not external:
            self._not_wired()
        return SentMessage(external_id=external, chat_id=str(chat_id))

    async def send_file(self, ctx, connection, chat_id, file):
        del ctx, connection, chat_id, file
        self._not_wired()

    async def send_typing(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def start_receiving(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def start_thread(self, ctx, connection, chat_id, external_id, title):
        del ctx, connection, chat_id, external_id, title
        self._not_wired()

    async def stop_receiving(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def update_card(self, ctx, connection, chat_id, external_id, card):
        """Replace one card. The buttons sent are the only ones it keeps."""
        del connection
        shown = f"{getattr(card, 'title', '')}\n{getattr(card, 'body', '')}".strip()
        if ctx is None or not shown:
            self._not_wired()
        import json

        buttons = [
            {"text": button.label, "value": button.payload}
            for button in getattr(card, "buttons", ())
        ]
        payload = await _post(self, ctx, "/card/update", json.dumps({
            "channel": str(chat_id), "ts": str(external_id), "text": shown, "buttons": buttons,
        }).encode())
        if payload is None:
            raise RefusedBeforeEffect(
                "Slack did not take the new card. لم يقبل سلاك البطاقة الجديدة.",
                reason="card_not_updated",
            )

    async def user_info(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()


async def _post(adapter, ctx, path: str, body: bytes):
    """POST to the simulator. None when this adapter has no address."""
    import json
    from urllib.parse import urlsplit

    from kazsocial.modules.security.ports import OutboundRequest

    client = adapter.config.get("http")
    base = str(adapter.config.get("base_url") or "").rstrip("/")
    if client is None or not base:
        return None
    parsed = urlsplit(base)
    response = await client.request(ctx, OutboundRequest(
        method="POST", url=f"{base}{path}", body=body, timeout_s=10.0,
        headers={"content-type": "application/json"},
        allow_http=parsed.scheme == "http",
        allow_private=bool(adapter.config.get("allow_private", False)),
    ))
    status = getattr(response, "status", 200)
    # Answered and not delivered: said as a refusal, never as an unknown send.
    if status == 429:
        raise RefusedBeforeEffect(
            "Slack refused the call for now. رفض سلاك الطلب الآن.", reason="rate_limited",
        )
    if status in (400, 403, 404):
        raise RefusedByApp("Slack refused the call. رفض سلاك الطلب.", reason="slack_refused")
    try:
        payload = json.loads(response.body.decode())
    except (AttributeError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or getattr(response, "status", 200) >= 400:
        return None
    return payload
