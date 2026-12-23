"""The Telegram Bot API adapter.

The webhook body does not say which bot received an update. The secret token
header does: each bot's secret is ``<bot id>_<random>`` (``new_webhook_secret``).
``verify_webhook`` compares the whole header with that account's secret, and
``receive`` reads only the bot id in front of the underscore.
"""

from __future__ import annotations

import hmac
import json
import secrets
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from kazmax.kernel.base import Adapter
from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError, RefusedBeforeEffect
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import (
    EventEffect, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
    ReceivedInteraction, Visibility, webhook_secret,
)
from kazmax.modules.security.ports import OutboundRequest, SecretValue, parse_secret_uri
from kazmax_telegram_network.kinds import FLOORS, INTAKE
from kazmax_telegram_network.ports import TelegramPort

_NETWORK = NetworkId("telegram.network")
_HEADER = "x-telegram-bot-api-secret-token"
_SEND = "conversations.send_private"
_HOST = "https://api.telegram.org"


def new_webhook_secret(bot_id: str) -> str:
    """The ``secret_token`` to give setWebhook for one bot, and to keep in the vault."""
    return f"{bot_id}_{secrets.token_hex(32)}"


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _mapping(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _string(value: object) -> str:
    return value if isinstance(value, str) else ""


def _moment(value: object) -> datetime | None:
    seconds = _integer(value)
    if seconds is None or seconds <= 0:
        return None
    try:
        return datetime.fromtimestamp(seconds, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


class TelegramNetwork(Adapter, NetworkPort, TelegramPort):
    """Private text messages of one or many bots, received by webhook."""

    option_id = "telegram.network"
    EVENT_EFFECTS = {"telegram.block": EventEffect.BLOCKS, "telegram.unblock": EventEffect.UNBLOCKS}
    UNBLOCKING_KINDS = frozenset({"telegram.message"})

    # -- inbound ---------------------------------------------------------------

    async def verify_webhook(self, headers, body):
        """The secret token header equals this account's secret. Telegram signs no body."""
        if not isinstance(headers, Mapping) or not isinstance(body, bytes):
            return False
        expected = webhook_secret(self.config)
        given = headers.get(_HEADER)
        if not isinstance(expected, str) or not expected.strip() or not isinstance(given, str):
            return False
        return hmac.compare_digest(
            given.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass"))

    async def accept_challenge(self, query):
        del query
        return None

    async def receive(self, headers, body):
        """One update: a private text message, its edit, or a block or unblock."""
        if not isinstance(headers, Mapping):
            return ()
        bot_id, separator, _ = _string(headers.get(_HEADER)).partition("_")
        if not separator or not bot_id:
            return ()
        try:
            update = _mapping(json.loads(body))
        except (TypeError, ValueError, RecursionError):
            return ()
        if "my_chat_member" in update:
            return self._membership(bot_id, update)
        edited = "edited_message" in update
        message = _mapping(update.get("edited_message" if edited else "message"))
        chat, sender = _mapping(message.get("chat")), _mapping(message.get("from"))
        chat_id, user_id = _integer(chat.get("id")), _integer(sender.get("id"))
        number, text = _integer(message.get("message_id")), _string(message.get("text"))
        sent = _moment(message.get("date"))
        changed = _moment(message.get("edit_date")) if edited else None
        if (chat.get("type") != "private" or sender.get("is_bot") is not False or not text
                or None in (chat_id, user_id, number, sent) or (edited and changed is None)):
            return ()
        name = f"{_string(sender.get('first_name'))} {_string(sender.get('last_name'))}".strip()
        return (ReceivedInteraction(
            network=_NETWORK, external_account_id=bot_id, kind="telegram.message",
            external_id=f"{chat_id}:{number}", external_user_id=str(user_id),
            occurred_at=sent, visibility=Visibility.PRIVATE, text=text,
            handle=_string(sender.get("username")), display_name=name,
            language=_string(sender.get("language_code")) or None,
            conversation_external_id=str(chat_id), edited_at=changed,
        ),)

    def _membership(self, bot_id, update):
        """In a private chat this update says only that the person blocked or unblocked."""
        change = _mapping(update.get("my_chat_member"))
        chat, sender = _mapping(change.get("chat")), _mapping(change.get("from"))
        chat_id, user_id = _integer(chat.get("id")), _integer(sender.get("id"))
        number, when = _integer(update.get("update_id")), _moment(change.get("date"))
        status = _mapping(change.get("new_chat_member")).get("status")
        kind = {"kicked": "telegram.block", "member": "telegram.unblock"}.get(_string(status))
        if chat.get("type") != "private" or kind is None or None in (chat_id, user_id, number, when):
            return ()
        return (ReceivedInteraction(
            network=_NETWORK, external_account_id=bot_id, kind=kind,
            external_id=f"{chat_id}:update:{number}", external_user_id=str(user_id),
            occurred_at=when, visibility=Visibility.PRIVATE,
            handle=_string(sender.get("username")), conversation_external_id=str(chat_id),
        ),)

    # -- pure answers ----------------------------------------------------------

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=_NETWORK, public_posts=False, public_replies=False, private_messages=True,
            deletes=False, max_text_length=4096,
            # No page states whether bots have a reply window, so it is not stated.
            reply_window=None,
            extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(NetworkFloor(item.id, item.title, (_SEND,), item.notes) for item in FLOORS)

    async def check(self, ctx, proposed):
        del ctx
        wrote = (getattr(proposed, "answered_kind", None) == "telegram.message"
                 and bool(getattr(proposed, "answered_at", None)))
        free = getattr(proposed, "person_blocked", None) is False
        return (
            FloorVerdict("telegram.floor.person_wrote_first", wrote, None if wrote else Bilingual(
                "The person has not written to this bot.", "لم يكتب هذا الشخص إلى البوت.")),
            FloorVerdict("telegram.floor.not_blocked", free, None if free else Bilingual(
                "The person blocked this bot, or that is not known.",
                "حجب الشخص هذا البوت، أو لا يُعرف ذلك.")),
        )

    # -- token references ------------------------------------------------------

    async def save_token_ref(self, ctx, account_id, token_ref):
        async def work(session):
            await session.execute(
                "insert into telegram_bots (id, tenant_id, account_id, token_ref) "
                "values (%s, %s, %s, %s) "
                "on conflict (tenant_id, account_id) do update set token_ref = excluded.token_ref",
                (uuid4(), ctx.tenant_id, account_id, token_ref))

        await self.config["database"].transaction(ctx, work)

    async def read_token_ref(self, ctx, account_id):
        async def work(session):
            return await session.fetch_one(
                "select token_ref from telegram_bots where account_id = %s", (account_id,))

        row = await self.config["database"].read(ctx, work)
        return None if row is None else str(row["token_ref"])

    # -- outbound --------------------------------------------------------------

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        effect_id = self._effect_id(content)
        now = datetime.now(timezone.utc)
        if not isinstance(permit, Permit) or not permit.allows(
                ctx.tenant_id, _SEND, _NETWORK, str(account_id), now):
            return EffectResult(Outcome.REFUSED, effect_id, detail="no covering permit")
        limit = await self.config["settings"].value(ctx, "telegram.reply.max_chars")
        if len(content.text) > limit:
            raise RefusedBeforeEffect(
                "The reply is longer than your organisation allows. الرد أطول مما تسمح به جهتك.",
                reason="reply_too_long")
        token = await self._token(ctx, account_id)
        base = str(self.config.get("base_url") or _HOST).rstrip("/")
        local = bool(self.config.get("allow_private"))
        request = OutboundRequest(
            # The Bot API puts the token in the path. The client masks it in logs.
            method="POST", url=f"{base}/bot{token.reveal()}/sendMessage",
            headers={"content-type": "application/json"},
            body=json.dumps({"chat_id": conversation_external_id, "text": content.text}).encode(),
            timeout_s=float(self.config.get("timeout_s", 30.0)),
            allow_private=local, allow_http=local,
        )
        try:
            response = await self.config["http"].request(ctx, request)
        except (ConfigError, TimeoutError, OSError):
            # The request may have left. It is never sent again.
            return EffectResult(Outcome.UNKNOWN, effect_id, detail="no answer from Telegram")
        return self._answered(response, effect_id, conversation_external_id)

    async def _token(self, ctx, account_id) -> SecretValue:
        try:
            ref = await self.read_token_ref(ctx, str(account_id))
            if ref is not None:
                return await self.config["secrets"].resolve(
                    ctx, parse_secret_uri(f"secret://{ref}"))
        except Exception as exc:  # nothing has left, so the work is kept
            raise RefusedBeforeEffect(
                "The read failed. تعذّرت القراءة.", reason="could_not_tell") from exc
        raise RefusedBeforeEffect(
            "This bot has no stored token. لا رمز محفوظ لهذا البوت.", reason="bot_not_set_up")

    @staticmethod
    def _effect_id(content) -> UUID:
        given = getattr(content, "extras", {}).get("effect_id")
        if isinstance(given, UUID):
            return given
        try:
            return UUID(str(given))
        except ValueError:
            return uuid4()

    @staticmethod
    def _answered(response, effect_id, chat_id) -> EffectResult:
        try:
            answer = _mapping(json.loads(response.body))
        except (ValueError, RecursionError):
            answer = {}
        if response.status == 429:
            wait = _integer(_mapping(answer.get("parameters")).get("retry_after"))
            wait = 60 if wait is None or wait < 0 else min(wait, 86400)
            raise RefusedBeforeEffect(
                "Telegram asks to wait. يطلب تيليغرام الانتظار.", reason="rate_limited",
                not_before=datetime.now(timezone.utc) + timedelta(seconds=wait))
        number = _integer(_mapping(answer.get("result")).get("message_id"))
        if response.status == 200 and answer.get("ok") is True and number is not None:
            return EffectResult(Outcome.DONE, effect_id, external_id=f"{chat_id}:{number}")
        if 400 <= response.status < 500:
            return EffectResult(
                Outcome.REFUSED, effect_id,
                detail=_string(answer.get("description"))[:300] or f"status {response.status}")
        return EffectResult(Outcome.UNKNOWN, effect_id, detail=f"status {response.status}")

    async def reconcile(self, ctx, account_id, effect_id):
        """The Bot API has no call that looks up a sent message, so it cannot tell."""
        del ctx, account_id
        return EffectResult(Outcome.UNKNOWN, effect_id, detail="Telegram offers no lookup")

    # -- no call, or not built -------------------------------------------------

    async def publish(self, ctx, permit, account_id, content):
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        self._not_wired()
