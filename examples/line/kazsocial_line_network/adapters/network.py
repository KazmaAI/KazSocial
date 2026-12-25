"""The LINE adapter. Signed webhooks in; reply-token or push messages out.

It keeps no state: the signing secret, the reply token, a block and an unsend
are the core's. Config keys: ``database``, ``secrets`` and ``http`` from the
runtime; ``base_url`` (default ``https://api.line.me``), ``secret`` (used only
for an account with no ``webhook_secret_ref``) and ``line_rate_wait_s`` from
``module_config``.

LINE facts are from developers.line.biz, read 2026-12-23:

* reference/messaging-api/ "Status codes", read 2026-12-24: 401 "Valid channel
  access token is not specified." 403 is a permission the account or plan
  lacks, which says nothing about the sign-in. After a new token is stored,
  save the account as connected with a later ``connected_at``.

* reference/messaging-api/ "Send reply message": a reply token is used once,
  within one minute of the webhook; a 400 "Invalid reply token" sends nothing.
* reference/messaging-api/ "Send push message": to a friend, or within 7 days
  of a person's message; ``X-Line-Retry-Key`` is a UUID, on push only; 409 says
  the same key was already accepted.
* docs/messaging-api/handling-http-429-errors/: a 429 sends nothing and names
  no time to wait; its ``message`` says whether it is a rate or a quota.
* docs/messaging-api/verify-webhook-signature/: base64 HMAC-SHA256 of the raw
  body with the channel secret in ``x-line-signature``; no timestamp.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, DeliveryNotStarted, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
    ReceivedInteraction, ReplyTokenState, Visibility, webhook_secret,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, SecretRef, SecretRefId, SignatureEncoding, SignatureScheme,
    verify_signed_request,
)
from kazsocial.modules.storage.ports import is_answer
from kazsocial_line_network.kinds import (
    EVENT_EFFECTS, FLOORS, INTAKE, SEND_ACTIONS, UNBLOCKING_KINDS,
)
from kazsocial_line_network.ports import LinePort

SCHEME = SignatureScheme(
    signature_header="x-line-signature",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.BASE64,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)
HOST = "https://api.line.me"
MAX_TEXT = 5000
REPLY_TOKEN_LIFE = timedelta(seconds=60)
PUSH_WINDOW = timedelta(days=7)
#: LINE names no time to wait after a rate limit; this is the module's choice.
RATE_WAIT_S = 60
_RATE_LIMITED = "The API rate limit has been exceeded"
#: "Send reply message" and "Error messages": an expired or used reply token.
_BAD_TOKEN = "Invalid reply token"
_NETWORK = "line.network"
#: A standby channel takes nothing in, but still honours what withdraws consent:
#: of a message only a request to stop (``withdrawals_only``).
_IN_STANDBY = frozenset({"unfollow", "unsend", "message"})
_EVENTS = {"follow": "line.follow", "unfollow": "line.unfollow"}


def _events(body: object) -> tuple[str, list[dict]]:
    """The destination and the events of a webhook body, or nothing."""
    try:
        # A number no field can hold is none, and costs no other event.
        data = json.loads(
            bytes(body).decode("utf-8"),  # type: ignore[arg-type]
            parse_int=lambda digits: int(digits) if len(digits) < 20 else None,
        )
        destination = data["destination"]
        events = [item for item in data["events"] if isinstance(item, dict)]
    except (ValueError, KeyError, TypeError, RecursionError):
        return "", []
    return (destination, events) if isinstance(destination, str) else ("", [])


def _user(event: dict) -> str:
    """The user id of a one-to-one event. Groups and rooms are not handled."""
    source = event.get("source")
    if not isinstance(source, dict) or source.get("type") != "user":
        return ""
    user = source.get("userId")
    return user if isinstance(user, str) else ""


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _when(event: dict) -> datetime | None:
    """LINE sends milliseconds as a whole number.

    A wrong time, one ahead of now included, counts as now: it costs nobody a
    message, a "stop" or a deletion, and no reply window outlives LINE's. Only an
    event sent again with a wrong time is none: now would be later than it was.
    """
    now = datetime.now(timezone.utc)
    stamp = event.get("timestamp")
    try:
        at = datetime.fromtimestamp(stamp / 1000, timezone.utc) if type(stamp) is int else None
    except (ValueError, OverflowError, OSError):
        at = None
    if at is not None and at <= now:
        return at
    context = event.get("deliveryContext")
    again = isinstance(context, dict) and context.get("isRedelivery") is not False
    return None if again and event.get("type") != "unsend" else now


def _standby(mode: object) -> bool:
    """A standby channel, or a mode that does not say: a wrong type is not active."""
    return mode == "standby" or not isinstance(mode, str | None)


def _interaction(destination: str, event: dict) -> ReceivedInteraction | None:
    """One report of a webhook event: a message, or a declared event.

    A field of the wrong type gives nothing, and only for its own event: the
    others of the same delivery, an unsend among them, are still read.
    """
    user, at, kind = _user(event), _when(event), event.get("type")
    # Sent again with a wrong time: a message is read for a request to stop alone.
    undated = at is None and kind == "message"
    if undated:
        at = datetime.now(timezone.utc)
    if not isinstance(kind, str) or not user or at is None:
        return None
    if kind not in _IN_STANDBY and _standby(event.get("mode")):
        return None
    extra: dict[str, object] = {}
    if kind == "message":
        message = event.get("message")
        if not isinstance(message, dict) or message.get("type") != "text":
            return None
        name, external = "line.message", _text(message.get("id"))
        text, token = message.get("text"), event.get("replyToken")
        if not isinstance(text, str) or not isinstance(token, str | None):
            return None
        extra["text"] = text
        only = undated or _standby(event.get("mode"))
        if only:
            extra["withdrawals_only"] = True
        else:
            extra["conversation_external_id"] = user
            extra["reply_window_ends_at"] = at + PUSH_WINDOW
        if token and not only:
            extra["reply_token"] = token
            extra["reply_token_expires_at"] = at + REPLY_TOKEN_LIFE
    elif kind == "unsend":
        unsent = event.get("unsend")
        name = "line.unsend"
        external = _text(unsent.get("messageId")) if isinstance(unsent, dict) else ""
    elif kind in _EVENTS:
        name, external = _EVENTS[kind], _text(event.get("webhookEventId"))
    else:
        return None
    if not external:
        return None
    return ReceivedInteraction(
        network=NetworkId(_NETWORK), external_account_id=destination, kind=name,
        external_id=external, external_user_id=user, occurred_at=at,
        visibility=Visibility.PRIVATE, **extra,  # type: ignore[arg-type]
    )


def utf16_length(text: str) -> int:
    """LINE counts UTF-16 code units."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


class LineNetwork(Adapter, NetworkPort, LinePort):
    """Messaging API, one-to-one chats."""

    option_id = "line.network"
    EVENT_EFFECTS = EVENT_EFFECTS
    UNBLOCKING_KINDS = UNBLOCKING_KINDS

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """A made-up vault and database for ``python -m kazsocial.testing``."""
        from kazsocial_line_network.simulator import check_doubles

        return check_doubles()

    async def verify_webhook(self, headers, body):
        """HMAC-SHA256 of the raw body, base64, in x-line-signature, per account."""
        if not isinstance(headers, Mapping):
            return False
        lowered = {str(key).lower(): value for key, value in headers.items()}
        return verify_signed_request(
            SCHEME, webhook_secret(self.config), lowered, body, now=0, tolerance_s=0)

    async def receive(self, headers, body):
        """Messages, follows, blocks and unsends of one-to-one chats."""
        del headers
        destination, events = _events(body)
        found = (_interaction(destination, event) for event in events)
        return tuple(item for item in found if item is not None)

    async def accept_challenge(self, query):
        del query
        return None

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId(_NETWORK), private_messages=True, deletes=False,
            reply_window=True, max_text_length=MAX_TEXT, extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, SEND_ACTIONS, item.notes) for item in FLOORS)

    async def check(self, ctx, proposed):
        del ctx
        answers = {
            "line.floor.answer_only": (
                getattr(proposed, "interaction_id", None) is not None
                and getattr(proposed, "person_id", None) is not None,
                Bilingual("Only an answer to a person who wrote.", "الرد فقط على من كتب."),
            ),
            "line.floor.text_length": (
                0 < utf16_length(_text(getattr(proposed, "text", ""))) <= MAX_TEXT,
                Bilingual("The text is empty or over 5000.", "النص فارغ أو يتجاوز 5000."),
            ),
            "line.floor.not_blocked": (
                getattr(proposed, "person_blocked", None) is False,
                Bilingual("The person blocked the account, or that is not known.",
                          "حظر الشخص الحساب، أو أن ذلك غير معروف."),
            ),
        }
        return tuple(
            FloorVerdict(item.id, answers[item.id][0],
                         None if answers[item.id][0] else answers[item.id][1])
            for item in FLOORS)

    async def save_token_ref(self, ctx: Context, account_id: ConnectedAccountId, ref: SecretRef):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("No database is configured. قاعدة البيانات غير مهيأة.")

        async def work(session):
            await session.execute(
                "insert into line_accounts (id, tenant_id, account_id, access_token_ref) "
                "values (%s, %s, %s, %s) on conflict (tenant_id, account_id) "
                "do update set access_token_ref = excluded.access_token_ref",
                (new_id(), ctx.tenant_id, account_id, ref.id),
            )

        await database.transaction(ctx, work)

    async def _access_token(self, ctx, account_id) -> str | None:
        """The account's channel access token, or None when the answer is that it has none.

        A read that did not happen keeps the reply: it is tried again.
        """
        database, vault = self.config.get("database"), self.config.get("secrets")
        if database is None or vault is None:
            return None

        async def work(session):
            return await session.fetch_all(
                "select access_token_ref from line_accounts "
                "where tenant_id = %s and account_id = %s", (ctx.tenant_id, account_id))

        try:
            rows = await database.transaction(ctx, work)
            if not rows:
                return None
            value = await vault.resolve(ctx, SecretRef(SecretRefId(rows[0]["access_token_ref"])))
            return value.reveal() or None
        except Exception as exc:
            if is_answer(exc):
                return None
            raise RefusedBeforeEffect(
                "The access token could not be read. تعذّرت قراءة رمز الوصول.",
                reason="could_not_tell",
            ) from exc

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        """One request: the reply token while it lives, otherwise a push. Never a blind retry."""
        extras = getattr(content, "extras", None) or {}
        effect = extras.get("effect_id") or uuid4()

        def answer(outcome, detail="", external=None):
            return EffectResult(
                outcome=outcome, effect_id=effect, external_id=external, detail=detail)

        def covered() -> bool:
            return isinstance(permit, Permit) and ctx is not None and any(
                permit.allows(ctx.tenant_id, action, _NETWORK, str(account_id),
                              datetime.now(timezone.utc))
                for action in SEND_ACTIONS
            )

        if not covered():
            return answer(Outcome.REFUSED, "no permit covers this send")
        user, text = str(conversation_external_id or ""), _text(getattr(content, "text", ""))
        if not user or not 0 < utf16_length(text) <= MAX_TEXT:
            return answer(Outcome.REFUSED, "no recipient, or text outside 1..5000")
        access = await self._access_token(ctx, account_id)
        if access is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        # Looked again: the permit may have ended while the token was read.
        if not covered():
            raise RefusedBeforeEffect(
                "The permit ran out before the send. انتهى التصريح قبل الإرسال.",
                reason="could_not_tell",
            )
        headers = {"Authorization": f"Bearer {access}", "Content-Type": "application/json"}
        payload: dict[str, object] = {"messages": [{"type": "text", "text": text}]}
        held = content.reply_token
        if held.state is ReplyTokenState.READY:
            path, payload["replyToken"] = "reply", held.value
        else:
            path, payload["to"] = "push", user
            headers["X-Line-Retry-Key"] = str(effect)
        base = str(self.config.get("base_url") or HOST).rstrip("/")
        request = OutboundRequest(
            method="POST", url=f"{base}/v2/bot/message/{path}", headers=headers,
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            allow_http=base.startswith("http://127.0.0.1"),
            allow_private=bool(self.config.get("allow_private")),
        )
        try:
            response = await self.config["http"].request(ctx, request)
        except DeliveryNotStarted:
            raise
        except (ConfigError, TimeoutError, OSError) as exc:
            return answer(Outcome.UNKNOWN, f"{path}: {type(exc).__name__}")
        return self._read(path, response, answer)

    def _read(self, path, response, answer):
        status = getattr(response, "status", 0)
        try:
            data = json.loads(response.body)
        except (ValueError, TypeError, AttributeError):
            data = {}
        data = data if isinstance(data, dict) else {}
        # 409 on a push: LINE already accepted this retry key.
        if 200 <= status < 300 or (status == 409 and path == "push"):
            try:
                sent = str(data["sentMessages"][0]["id"])
            except (KeyError, IndexError, TypeError):
                sent = None
            return answer(Outcome.DONE, path, sent)
        if status == 429 and _text(data.get("message")).startswith(_RATE_LIMITED):
            wait = float(self.config.get("line_rate_wait_s") or RATE_WAIT_S)
            raise RefusedBeforeEffect(
                "LINE's rate limit. حد الإرسال في لاين.", reason="rate_limited",
                not_before=datetime.now(timezone.utc) + timedelta(seconds=wait),
            )
        if status == 400 and path == "reply" and data.get("message") == _BAD_TOKEN:
            # Nothing was sent. The token is spent now, so the rerun pushes, and
            # every gate is asked again before it does.
            raise RefusedBeforeEffect(
                "LINE refused the reply token. رفض لاين رمز الرد.",
                reason="reply_token_invalid", not_before=datetime.now(timezone.utc),
            )
        if status == 401:
            raise CredentialsRefused(
                "LINE refused the channel access token. رفض لاين رمز وصول القناة.")
        if 400 <= status < 500:
            return answer(Outcome.REFUSED, f"{path}: status {status}")
        return answer(Outcome.UNKNOWN, f"{path}: status {status}")

    async def publish(self, ctx, permit, account_id, content):
        del ctx, permit, account_id, content
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del ctx, permit, account_id, in_reply_to_external_id, content
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()
