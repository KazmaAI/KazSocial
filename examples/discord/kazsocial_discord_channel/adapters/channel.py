"""The Discord staff-channel adapter. Stub methods raise NotWired."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone

from urllib.parse import quote

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.channels.ports import (
    ChannelPort,
    ChatType,
    IncomingMessage,
    MessageKind,
    RefusedByApp,
    SentMessage,
)
from kazsocial.modules.security.ports import verify_signed_request
from kazsocial_discord_channel.checks import (
    DISCORD_SCHEME,
    MESSAGE_TEXT_MAX,
)
from kazsocial_discord_channel.http_call import post_json

#: The loopback address the simulator answers. A real deployment puts Discord's
#: API base in the config key ``api_base``.
DEFAULT_API_BASE = "https://127.0.0.1/discord/api"

_BUTTON_STYLES = {"approve": 3, "reject": 4}


class DiscordChannel(Adapter, ChannelPort):
    """The Discord staff channel.

    Config keys: ``http`` (an HttpClientPort), ``api_base`` (where the API
    is), ``secrets`` (a SecretStorePort) and ``settings``. The bot token is the
    connection's ``bot_token`` reference, or else ``token_ref``.

    A card goes to the chat the desk names, which is the member's own direct
    message, never to one webhook that a whole room reads.
    """

    option_id = "discord.channel"

    async def verify_webhook(self, headers, body, secret):
        """Discord's Ed25519 signature over the timestamp and the raw body.

        ``secret`` is the resolved application public key as hex. It is not a
        secret, but it is read through the store like any value. Every failure
        is false: an empty or blank key, a ``secret://`` reference, a missing,
        repeated or blank header, a bad encoding, a wrong length, a timestamp
        outside the window, or a changed body. The security module's helper
        does the check in constant time.
        """
        import time

        now = float(self.config.get("now", time.time()))
        return verify_signed_request(
            DISCORD_SCHEME, secret, headers, body, now=now, tolerance_s=300,
        )

    async def send_card(self, ctx, connection, chat_id, card):
        """Send one approval card. Each button carries the desk's payload unchanged."""
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        buttons = tuple(getattr(card, "buttons", ()) or ())
        title = str(getattr(card, "title", "") or "")
        body = str(getattr(card, "body", "") or "")
        if not body.strip():
            self._not_wired()
        text = f"{title}\n{body}" if title else body
        if not buttons:
            text = f"{text}\n{getattr(card, 'text_fallback', '')}".strip()
        if len(text) > MESSAGE_TEXT_MAX:
            raise RefusedByApp(
                "The card is longer than Discord allows. البطاقة أطول مما يسمح به ديسكورد.",
                reason="card_too_long",
            )
        await self._within_organisation_limits(ctx, text, buttons)
        payload = {
            "content": text,
            "components": _components(buttons),
            "allowed_mentions": {"parse": []},
        }
        # Nothing has left until the request: a token that cannot be read is a
        # refusal, never an unknown send.
        try:
            headers = await self._headers(ctx, connection)
        except Exception as exc:
            raise RefusedBeforeEffect(
                "The Discord token could not be read. تعذّرت قراءة رمز ديسكورد.",
                reason="token_unreadable",
            ) from exc
        response = await post_json(
            ctx,
            client,
            f"{self._api()}/channels/{quote(str(chat_id), safe='')}/messages",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
        )
        status = getattr(response, "status", None)
        if status in (401, 429):
            raise RefusedBeforeEffect(
                "Discord refused the card for now. رفض ديسكورد البطاقة الآن.",
                reason="discord_refused_for_now",
            )
        if status in (400, 403, 404):
            raise RefusedByApp(
                "Discord refused the card. رفض ديسكورد البطاقة.", reason="discord_refused",
            )
        if not isinstance(status, int) or not 200 <= status < 300:
            raise RuntimeError(f"Discord did not say whether the card arrived: {status}")
        try:
            answer = json.loads(getattr(response, "body", b"") or b"{}")
        except (TypeError, ValueError):
            answer = {}
        if not isinstance(answer, dict):
            answer = {}
        # Without its id the card cannot be named again: not known, never done.
        if not isinstance(answer.get("id"), str) or not answer["id"]:
            raise RuntimeError("Discord did not name the message it was asked to post.")
        return SentMessage(
            external_id=answer["id"],
            chat_id=str(answer.get("channel_id") or chat_id),
        )

    async def parse_webhook(self, headers, body):
        """A button press or the ``/link`` command, from a body already verified.

        It reads nothing from an empty body and claims no verification.
        """
        del headers
        if isinstance(body, bytes):
            try:
                text = body.decode("utf-8")
            except UnicodeDecodeError:
                return ()
        elif isinstance(body, str):
            text = body
        else:
            return ()
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return ()
        found = _incoming(data, datetime.now(timezone.utc))
        return () if found is None else (found,)

    async def handshake(self, headers, query, body):
        """Discord's PING (type 1) is answered with type 1. Any other request is None.

        KazSocial calls this only after it verified the body's signature.
        """
        del headers, query
        if not isinstance(body, (bytes, bytearray)) or not body:
            return None
        from kazsocial.modules.channels.ports import WebhookReply

        try:
            data = json.loads(bytes(body).decode("utf-8"))
        except (ValueError, RecursionError):
            return None
        if not isinstance(data, dict) or type(data.get("type")) is not int or data["type"] != 1:
            return None
        return WebhookReply(
            status=200, body=b'{"type":1}', headers={"Content-Type": "application/json"},
        )

    def _api(self) -> str:
        return str(self.config.get("api_base", DEFAULT_API_BASE)).rstrip("/")

    async def _headers(self, ctx, connection) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        refs = getattr(connection, "secret_refs", None) or {}
        reference = str(refs.get("bot_token") or self.config.get("token_ref", ""))
        if reference:
            headers["Authorization"] = f"Bot {await self._resolve(ctx, reference)}"
        return headers

    async def _resolve(self, ctx, reference: str) -> str:
        """The value of a vault reference. The value is used, never stored."""
        from kazsocial.modules.security.ports import parse_secret_uri

        store = self.config.get("secrets")
        if store is None:
            raise RuntimeError("no secret store configured")
        ref = parse_secret_uri(reference)
        if ref is None:
            raise ValueError("not a vault reference")
        value = await store.resolve(ctx, ref)
        return value.reveal()

    async def _within_organisation_limits(self, ctx, shown: str, buttons: tuple) -> None:
        """The organisation's own lower limits, before anything is sent."""
        settings = self.config.get("settings")
        if settings is None:
            over = True
        else:
            longest = await settings.value(ctx, "discord.message.max_length")
            custom = await settings.value(ctx, "discord.custom_id.max_length")
            label = await settings.value(ctx, "discord.button.label.max_length")
            over = len(shown) > longest or any(
                len(str(getattr(button, "payload", ""))) > custom
                or len(str(getattr(button, "label", ""))) > label
                for button in buttons
            )
        if over:
            raise RefusedBeforeEffect(
                "The card is past your organisation's limits, or they are not available. "
                "البطاقة تتجاوز حدود جهتك، أو أن الحدود غير متاحة.",
                reason="card_too_long",
            )

    async def send_message(self, ctx, connection, chat_id, message):
        del ctx, connection, chat_id, message
        self._not_wired()

    async def acknowledge(self, ctx, connection, callback_ref, text=None):
        """Answer a press at the interaction callback: a note only the presser sees."""
        del connection
        client = self.config.get("http")
        interaction, _, token = str(callback_ref).partition("/")
        if client is None or not interaction or not token:
            self._not_wired()
        # Type 4 is a message, flags 64 keeps it to the presser. Type 6 answers
        # without saying anything.
        answer = (
            {"type": 4, "data": {"content": text, "flags": 64}} if text else {"type": 6}
        )
        response = await post_json(
            ctx, client, f"{self._api()}/interactions/{quote(interaction, safe='')}"
            f"/{quote(token, safe='')}/callback",
            json.dumps(answer, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        status = getattr(response, "status", None)
        if not isinstance(status, int) or not 200 <= status < 300:
            raise RefusedBeforeEffect(
                "Discord did not take the answer. لم يقبل ديسكورد الرد.",
                reason="not_acknowledged",
            )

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

    async def health(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def leave_chat(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def open_direct_chat(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()

    async def react(self, ctx, connection, chat_id, external_id, emoji):
        del ctx, connection, chat_id, external_id, emoji
        self._not_wired()

    async def register_commands(self, ctx, connection, commands):
        del ctx, connection, commands
        self._not_wired()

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
        """Replace one card's text and buttons."""
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        title = str(getattr(card, "title", "") or "")
        body = str(getattr(card, "body", "") or "")
        buttons = [
            {
                "type": 2, "style": 2, "label": getattr(button, "label", ""),
                "custom_id": getattr(button, "payload", ""),
            }
            for button in getattr(card, "buttons", ()) or ()
        ]
        payload = {
            "content": f"{title}\n{body}" if title else body,
            "components": [{"type": 1, "components": buttons}] if buttons else [],
            "allowed_mentions": {"parse": []},
        }
        headers = await self._headers(ctx, connection)
        response = await post_json(
            ctx, client, f"{self._api()}/channels/{quote(str(chat_id), safe='')}"
            f"/messages/{quote(str(external_id), safe='')}",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers, method="PATCH",
        )
        status = getattr(response, "status", None)
        if not isinstance(status, int) or not 200 <= status < 300:
            raise RefusedBeforeEffect(
                "Discord did not take the new card. لم يقبل ديسكورد البطاقة الجديدة.",
                reason="card_not_updated",
            )

    async def user_info(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()


def _components(buttons: tuple) -> list:
    """One action row. The custom id is the desk's payload, unchanged."""
    if not buttons:
        return []
    row = [
        {
            "type": 2,
            "style": _BUTTON_STYLES.get(str(button.payload).partition(":")[0], 2),
            "label": button.label,
            "custom_id": button.payload,
        }
        for button in buttons
    ]
    return [{"type": 1, "components": row}]


def _text(value: object, name: str) -> str:
    """A non-empty string field of an object, or empty."""
    found = value.get(name) if isinstance(value, dict) else None
    return found if isinstance(found, str) else ""


def _incoming(data: object, now) -> IncomingMessage | None:
    """One interaction: a component press (type 3) or the ``/link`` command (type 2)."""
    if not isinstance(data, dict) or data.get("type") not in (2, 3):
        return None
    member = data.get("member")
    user = member.get("user") if isinstance(member, dict) else data.get("user")
    interaction, channel, person = _text(data, "id"), _text(data, "channel_id"), _text(user, "id")
    details = data.get("data")
    if not (interaction and channel and person and isinstance(details, dict)):
        return None
    # Only the bot's own direct message is one person's own. It is a channel of
    # type 1 outside any server, with interaction context 1 when Discord says
    # one. Anything not known to be that is not direct.
    room = data.get("channel")
    direct = (
        not data.get("guild_id") and member is None
        and isinstance(room, dict) and room.get("type") == 1
        and data.get("context", 1) == 1
    )
    chat_type = ChatType.DIRECT if direct else ChatType.GROUP
    if data["type"] == 3:
        custom_id = _text(details, "custom_id")
        if not custom_id:
            return None
        token = _text(data, "token")
        return IncomingMessage(
            kind=MessageKind.BUTTON_PRESS, chat_id=channel, chat_type=chat_type,
            sender_id=person, external_id=interaction, received_at=now,
            button_payload=custom_id,
            callback_ref=f"{interaction}/{token}" if token else None,
        )
    options = details.get("options")
    if details.get("name") != "link" or not isinstance(options, list):
        return None
    code = next((
        _text(option, "value") for option in options if _text(option, "name") == "code"
    ), "")
    if not code:
        return None
    return IncomingMessage(
        kind=MessageKind.COMMAND, chat_id=channel, chat_type=chat_type,
        sender_id=person, external_id=interaction, received_at=now,
        text=f"/link {code}", command="link", args=(code,),
    )
