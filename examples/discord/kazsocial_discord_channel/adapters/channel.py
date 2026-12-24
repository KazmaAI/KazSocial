"""The Discord staff-channel adapter. Stub methods raise NotWired."""

from __future__ import annotations

import json
from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.channels.ports import ChannelPort, SentMessage
from kazsocial.modules.security.ports import verify_signed_request
from kazsocial_discord_channel.checks import (
    DISCORD_SCHEME,
    MESSAGE_TEXT_MAX,
    card_binding,
    header,
    parse_custom_id,
)
from kazsocial_discord_channel.http_call import post_json
from kazsocial_discord_channel.ports import DiscordDecision

#: The loopback endpoint the simulator answers. A real deployment supplies
#: Discord's webhook URL and a vault-backed token in the same config key.
DEFAULT_ENDPOINT = "https://127.0.0.1/discord/webhooks/made-up/made-up"

_BUTTON_STYLES = {"approve": 3, "reject": 4}


class DiscordChannel(Adapter, ChannelPort):
    """The Discord staff channel.

    Config keys: ``http`` (an HttpClientPort), ``simulator`` (the in-process
    Discord simulator), ``endpoint`` (the URL the adapter posts to) and
    ``secrets`` (a SecretStorePort, for a token kept in the vault).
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
        """Send one approval card, bound to the draft version it shows."""
        del connection
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        buttons = tuple(getattr(card, "buttons", ()) or ())
        binding = card_binding(buttons)
        if binding is None:
            self._not_wired()
        draft_id, version = binding
        title = str(getattr(card, "title", "") or "")
        body = str(getattr(card, "body", "") or "")
        text = f"{title}\n{body}" if title else body
        footer = f"\ndraft {draft_id} · version {version}"
        if len(text) + len(footer) > MESSAGE_TEXT_MAX:
            raise ValueError("the card is longer than Discord allows")
        await self._within_organisation_limits(ctx, text + footer, buttons)
        components = [{
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": _BUTTON_STYLES.get(
                        (parse_custom_id(getattr(button, "payload", "")) or ("", "", ""))[2],
                        2,
                    ),
                    "label": getattr(button, "label", ""),
                    "custom_id": getattr(button, "payload", ""),
                }
                for button in buttons
            ],
        }]
        payload = {
            "content": text + footer,
            "components": components,
            "allowed_mentions": {"parse": []},
        }
        simulator = self.config.get("simulator")
        if simulator is not None:
            simulator.send_card(
                text,
                draft_id,
                version,
                tuple(getattr(button, "label", "") for button in buttons),
                tuple(getattr(button, "payload", "") for button in buttons),
            )
        headers = {"Content-Type": "application/json"}
        token_ref = str(self.config.get("token_ref", ""))
        if token_ref:
            headers["Authorization"] = f"Bot {await self._resolve(ctx, token_ref)}"
        url = str(self.config.get("endpoint", DEFAULT_ENDPOINT))
        response = await post_json(
            ctx,
            client,
            url,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
        )
        status = getattr(response, "status", None)
        if status == 429:
            retry_after = header(getattr(response, "headers", {}) or {}, "retry-after")
            raise RuntimeError(f"Discord rate-limited the card; Retry-After={retry_after}")
        if not isinstance(status, int) or not 200 <= status < 300:
            raise RuntimeError(f"Discord refused the card: {status}")
        try:
            answer = json.loads(getattr(response, "body", b"") or b"{}")
        except (TypeError, ValueError):
            answer = {}
        if not isinstance(answer, dict):
            answer = {}
        return SentMessage(
            external_id=str(answer.get("id", "")),
            chat_id=str(answer.get("channel_id") or chat_id),
        )

    async def parse_webhook(self, headers, body):
        """Read a component decision from a body the runtime already verified.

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
        if not isinstance(data, dict) or data.get("type") != 3:
            return ()
        payload = data.get("data")
        if not isinstance(payload, dict):
            return ()
        custom_id = payload.get("custom_id")
        parsed = parse_custom_id(custom_id)
        if parsed is None:
            return ()
        user = data.get("user")
        member = data.get("member")
        if isinstance(member, dict) and isinstance(member.get("user"), dict):
            user = member["user"]
        pressed = data.get("id")
        channel = data.get("channel_id")
        person = user.get("id") if isinstance(user, dict) else None
        if not all(isinstance(value, str) and value for value in (pressed, channel, person)):
            return ()
        return (DiscordDecision(
            interaction_id=pressed,
            discord_user_id=person,
            channel_id=channel,
            custom_id=custom_id,
            draft_id=parsed[0],
            draft_version=parsed[1],
            decision=parsed[2] or "unknown",
        ),)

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
        """Replace one card's text and buttons: a webhook message edit."""
        del connection, chat_id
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
        headers = {"Content-Type": "application/json"}
        token_ref = str(self.config.get("token_ref", ""))
        if token_ref:
            headers["Authorization"] = f"Bot {await self._resolve(ctx, token_ref)}"
        url = str(self.config.get("endpoint", DEFAULT_ENDPOINT))
        response = await post_json(
            ctx, client, f"{url}/messages/{external_id}",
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
