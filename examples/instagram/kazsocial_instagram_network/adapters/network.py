"""Instagram through Meta's Instagram Platform API (Instagram Login), read 24 December 2026.

Intake is the webhook. Sends go through HttpClientPort. No signature is computed here.
"""

from __future__ import annotations

import base64
import hmac
import json
import time
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, urlencode
from uuid import uuid4

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, DeliveryNotStarted, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    EventEffect, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
    ReceivedInteraction, Visibility, challenge_secret, webhook_secret,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, SecretRef, SecretRefId, SignatureEncoding, SignatureScheme,
    verify_signed_request,
)
from kazsocial_instagram_network.checks import covered, empty_secret_refused
from kazsocial_instagram_network.kinds import FLOORS, INTAKE
from kazsocial_instagram_network.ports import InstagramPort

_NETWORK = NetworkId("igdm.network")
_VERSION = "v27.0"
_HOST = "https://graph.instagram.com"
_DISCLOSURE = ("automated", "آلي")
#: Graph API error codes read on the error handling page: 190 token, 4 and 17 throttling.
_TOKEN_CODES = frozenset({190})
_RATE_CODES = frozenset({4, 17})

#: The delivery signature: X-Hub-Signature-256, "sha256=" and hex, over the raw body.
SCHEME = SignatureScheme(
    signature_header="x-hub-signature-256",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="sha256=",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)

#: The data deletion callback: signed_request=<base64url signature>.<base64url payload>.
DELETION_SCHEME = SignatureScheme(
    signature_header="x-signed-request-signature",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.BASE64URL,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)


def _signed_request(body: bytes) -> tuple[str, str] | None:
    """(signature, payload) of a data deletion callback body, else None."""
    if not body.startswith(b"signed_request="):
        return None
    try:
        value = parse_qs(body.decode("ascii"))["signed_request"][0]
    except (UnicodeError, KeyError, IndexError, ValueError):
        return None
    signature, dot, payload = value.partition(".")
    return (signature, payload) if dot and signature and payload else None


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _map(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _when(value: object) -> datetime | None:
    """A Meta time, in seconds or milliseconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _deletion_request(payload: str) -> tuple[ReceivedInteraction, ...]:
    """The person a data deletion callback names. The account is not in it."""
    try:
        found = _map(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))))
    except (ValueError, RecursionError):
        return ()
    user = _text(found.get("user_id"))
    at = _when(found.get("issued_at"))
    if not user or at is None:
        return ()
    return (ReceivedInteraction(
        network=_NETWORK, external_account_id="", kind="igdm.person_deleted",
        external_id=f"deletion-{user}", external_user_id=user, occurred_at=at,
        visibility=Visibility.PRIVATE,
    ),)


def _private(account: str, item: Mapping) -> ReceivedInteraction | None:
    """One entry[].messaging[] item."""
    sender = _text(_map(item.get("sender")).get("id"))
    at = _when(item.get("timestamp"))
    if not sender or sender == account or at is None:
        return None
    base = dict(
        network=_NETWORK, external_account_id=account, external_user_id=sender,
        occurred_at=at, visibility=Visibility.PRIVATE, conversation_external_id=sender,
    )
    edit = _map(item.get("message_edit"))
    if edit:
        mid = _text(edit.get("mid"))
        if not mid:
            return None
        return ReceivedInteraction(
            kind="igdm.message", external_id=mid, text=_text(edit.get("text")), edited_at=at, **base)
    message = _map(item.get("message"))
    mid = _text(message.get("mid"))
    if not mid or message.get("is_echo"):
        return None
    if message.get("is_deleted"):
        return ReceivedInteraction(kind="igdm.message_deleted", external_id=mid, **base)
    words = _text(message.get("text"))
    unreadable = bool(message.get("is_unsupported")) or (not words and bool(message.get("attachments")))
    if not words and not unreadable:
        return None
    return ReceivedInteraction(
        kind="igdm.message", external_id=mid, text=words, unreadable=unreadable,
        reply_window_ends_at=at + timedelta(hours=24), **base)


def _comment(account: str, value: Mapping, at: datetime | None) -> ReceivedInteraction | None:
    """One comments change. Instagram Login puts field and value on the entry itself."""
    comment = _text(value.get("id")) or _text(value.get("comment_id"))
    author = _map(value.get("from"))
    sender = _text(author.get("id"))
    words = _text(value.get("text"))
    if not comment or not sender or sender == account or not words or at is None:
        return None
    return ReceivedInteraction(
        network=_NETWORK, external_account_id=account, kind="igdm.comment", external_id=comment,
        external_user_id=sender, occurred_at=at, visibility=Visibility.PUBLIC, text=words,
        handle=_text(author.get("username")), conversation_external_id=comment,
        in_reply_to_external_id=_text(value.get("parent_id"))
        or _text(_map(value.get("media")).get("id")) or None,
        reply_window_ends_at=at + timedelta(days=7),
    )


class InstagramNetwork(Adapter, NetworkPort, InstagramPort):
    """Meta's Instagram Platform for professional accounts."""

    option_id = "igdm.network"

    EVENT_EFFECTS = {
        "igdm.message_deleted": EventEffect.DELETES,
        "igdm.person_deleted": EventEffect.DELETES_PERSON,
    }

    async def verify_webhook(self, headers, body):
        secret = webhook_secret(self.config)
        if empty_secret_refused(secret) or not isinstance(body, bytes):
            return False
        deletion = _signed_request(body)
        if deletion is not None:
            signature, payload = deletion
            return verify_signed_request(
                DELETION_SCHEME, secret, {"x-signed-request-signature": signature},
                payload.encode("ascii", "replace"), now=time.time(), tolerance_s=0)
        return verify_signed_request(
            SCHEME, secret, headers or {}, body, now=time.time(), tolerance_s=0)

    async def accept_challenge(self, query):
        if not query or query.get("hub.mode") != "subscribe":
            return None
        expected = challenge_secret(self.config)
        given = query.get("hub.verify_token")
        if not expected or not isinstance(given, str):
            return None
        if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
            return None
        return query.get("hub.challenge") or None

    async def receive(self, headers, body):
        del headers
        if not isinstance(body, bytes):
            return ()
        deletion = _signed_request(body)
        if deletion is not None:
            return _deletion_request(deletion[1])
        try:
            found = _map(json.loads(body))
        except (ValueError, RecursionError):
            return ()
        if found.get("object") != "instagram":
            return ()
        items: list[ReceivedInteraction] = []
        for raw in _list(found.get("entry")):
            entry = _map(raw)
            account = _text(entry.get("id"))
            if not account:
                continue
            at = _when(entry.get("time"))
            changes = [entry] if "field" in entry else _list(entry.get("changes"))
            for change in changes:
                change = _map(change)
                if change.get("field") == "comments":
                    items.append(_comment(account, _map(change.get("value")), at))
            items.extend(_private(account, _map(item)) for item in _list(entry.get("messaging")))
        return tuple(item for item in items if item is not None)

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=_NETWORK, public_replies=True, private_messages=True, edits=True,
            reply_window=True, max_text_length=1000, extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        actions = (
            "igdm.reply", "conversations.reply", "conversations.send_private", "igdm.private_reply")
        return tuple(NetworkFloor(item.id, item.title, actions, item.notes) for item in FLOORS)

    async def check(self, ctx, proposed):
        del ctx
        action = getattr(proposed, "action", "")
        answered = getattr(proposed, "answered_kind", None)
        answered_at = getattr(proposed, "answered_at", None)
        window = getattr(proposed, "reply_window_open", None)
        blocked = getattr(proposed, "person_blocked", None)
        words = (getattr(proposed, "text", "") or "").casefold()
        private = action in ("conversations.send_private", "igdm.private_reply")
        wanted = {
            "conversations.send_private": ("igdm.message",),
            "igdm.private_reply": ("igdm.comment",),
        }.get(action, ("igdm.comment",))
        in_time = True
        if action == "conversations.send_private":
            in_time = window is True
        elif action == "igdm.private_reply":
            in_time = isinstance(answered_at, datetime) and (
                datetime.now(timezone.utc) - answered_at < timedelta(days=7))
        allowed = {
            "igdm.floor.engaged_first": answered in wanted,
            "igdm.floor.reply_window": in_time,
            "igdm.floor.disclosure": not private or any(word in words for word in _DISCLOSURE),
            "igdm.floor.not_blocked": blocked is False,
        }
        return tuple(
            FloorVerdict(
                item.id, allowed.get(item.id, False),
                None if allowed.get(item.id, False) else B(f"Refused: {item.title.en}.",
                                                           f"مرفوض: {item.title.ar}."))
            for item in FLOORS
        )

    async def save_token_ref(self, ctx, account_id, token_ref):
        async def work(session):
            await session.execute(
                "insert into igdm_tokens (id, tenant_id, account_id, token_ref) "
                "values (%s, %s, %s, %s) on conflict (tenant_id, account_id) "
                "do update set token_ref = excluded.token_ref",
                (new_id(), ctx.tenant_id, account_id, token_ref))

        await self.config["database"].transaction(ctx, work)

    async def _token(self, ctx, account_id) -> str:
        async def work(session):
            return await session.fetch_one(
                "select token_ref from igdm_tokens where account_id = %s", (account_id,))

        database, secrets = self.config.get("database"), self.config.get("secrets")
        row = None if database is None else await database.transaction(ctx, work)
        if row is None or secrets is None:
            raise RefusedBeforeEffect(
                "No access token is stored for this account. لا رمز وصول محفوظ لهذا الحساب.",
                reason="no_token")
        value = await secrets.resolve(ctx, SecretRef(SecretRefId(row["token_ref"])))
        return value.reveal()

    async def _post(self, ctx, account_id, path: str, body: bytes | None, field: str, content):
        """One request. Never a second one."""
        effect_id = getattr(content, "extras", {}).get("effect_id") or uuid4()
        token = await self._token(ctx, account_id)
        request = OutboundRequest(
            method="POST", url=f"{self.config.get('base_url') or _HOST}/{_VERSION}/{path}", body=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout_s=float(self.config.get("timeout_s") or 30.0),
            allow_private=bool(self.config.get("allow_private")),
            allow_http=bool(self.config.get("allow_private")),
        )
        try:
            response = await self.config["http"].request(ctx, request)
        except DeliveryNotStarted:
            raise
        except (ConfigError, TimeoutError, OSError):
            return EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id, detail="no answer")
        try:
            answer = _map(json.loads(response.body))
        except (ValueError, RecursionError):
            answer = {}
        error = _map(answer.get("error"))
        code = error.get("code")
        if code in _TOKEN_CODES:
            raise CredentialsRefused(
                "Instagram refused the access token. رفض إنستغرام رمز الوصول.")
        if code in _RATE_CODES or response.status == 429:
            # Meta states calls per hour and names no time, so the module chooses a wait.
            raise RefusedBeforeEffect(
                "Instagram asks to slow down. يطلب إنستغرام التمهل.", reason="rate_limited",
                not_before=datetime.now(timezone.utc) + timedelta(minutes=15))
        if 200 <= response.status < 300 and _text(answer.get(field)):
            return EffectResult(
                outcome=Outcome.DONE, effect_id=effect_id, external_id=answer[field])
        if 400 <= response.status < 500 and error:
            return EffectResult(
                outcome=Outcome.REFUSED, effect_id=effect_id, detail=f"Meta error {code}")
        return EffectResult(
            outcome=Outcome.UNKNOWN, effect_id=effect_id, detail=f"status {response.status}")

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        """A public reply to a comment, or the one private reply to it: the permit says which."""
        actions = ("igdm.reply", "conversations.reply", "igdm.private_reply")
        if not covered(permit, ctx, account_id, actions):
            return EffectResult(outcome=Outcome.REFUSED, effect_id=uuid4(), detail="no permit")
        if permit.action == "igdm.private_reply":
            recipient = {"comment_id": in_reply_to_external_id}
            return await self._message(ctx, account_id, recipient, content)
        path = f"{quote(str(in_reply_to_external_id), safe='')}/replies?"
        return await self._post(
            ctx, account_id, path + urlencode({"message": content.text}), None, "id", content)

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        if not covered(permit, ctx, account_id, ("conversations.send_private",)):
            return EffectResult(outcome=Outcome.REFUSED, effect_id=uuid4(), detail="no permit")
        return await self._message(ctx, account_id, {"id": conversation_external_id}, content)

    async def _message(self, ctx, account_id, recipient: dict, content):
        settings = self.config.get("settings")
        if settings is None:
            raise RefusedBeforeEffect(
                "The limit cannot be read. لا يمكن قراءة الحد.", reason="could_not_tell")
        limit = await settings.value(ctx, "igdm.message.max_bytes")
        if len(content.text.encode("utf-8")) > limit:
            raise RefusedBeforeEffect(
                "The message is longer than Instagram takes. الرسالة أطول مما يقبله إنستغرام.",
                reason="reply_too_long")
        said = {"recipient": recipient, "message": {"text": content.text}}
        body = json.dumps(said).encode("utf-8")
        return await self._post(ctx, account_id, "me/messages", body, "message_id", content)

    async def reconcile(self, ctx, account_id, effect_id):
        """Meta documents no way to look a send up, so this cannot tell. It sends nothing."""
        del ctx, account_id
        return EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id, detail="cannot be looked up")

    async def publish(self, ctx, permit, account_id, content):
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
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
