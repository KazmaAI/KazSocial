"""Webhooks: Account Activity, X Activity subscriptions and the CRC challenge."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.networks.x.ports import (
    XAccountId, XActivityEventKind, XActivitySubscription, XActivitySubscriptionRef, XAppId,
    XUserRef, XWebhookEvent, XWebhookInfo, XWebhookPort, XWebhookRef,
)
from kazsocial.modules.security.ports import (
    SecretRef, SecretRefId, SignatureEncoding, SignatureScheme, sign_request_headers,
    verify_signed_request,
)
from kazsocial.modules.storage.ports import RouteKind

#: X's challenge. Nothing else is signed: a signed event body would be a forged delivery.
_CRC_TOKEN = re.compile(r"[A-Za-z0-9_-]{48}")
#: The nonce of a CRC question: one query value, so nothing else can be slipped into
#: the signed text.
_NONCE = re.compile(r"[A-Za-z0-9_.~-]{1,128}")
_OAUTH2_HEADER = "x-twitter-webhooks-signature-oauth2"
_LEGACY_HEADER = "x-twitter-webhooks-signature"

_NO_APP = "This webhook is not known here. خطاف الويب هذا غير معروف هنا."
_BAD_DELIVERY = "The delivery is not signed by X or cannot be read. الإرسال غير موقّع من X أو لا يُقرأ."

_K = XActivityEventKind
#: Account Activity: the key of a delivery, and the kind of its items.
_AAA = {
    "tweet_create_events": _K.POST_CREATE, "tweet_delete_events": _K.POST_DELETE,
    "favorite_events": _K.LIKE, "follow_events": _K.FOLLOW, "block_events": _K.BLOCK,
    "mute_events": _K.MUTE, "direct_message_events": _K.DM_EVENT,
    "direct_message_indicate_typing_events": _K.DM_TYPING,
    "direct_message_mark_read_events": _K.DM_READ,
}
#: These keys also carry the undoing, told apart by the item's ``type``.
_UNDO = {"unfollow": _K.UNFOLLOW, "unblock": _K.UNBLOCK, "unmute": _K.UNMUTE}
#: X Activity: ``data.event_type``.
_XAA = {
    "post.create": _K.POST_CREATE, "post.mention.create": _K.POST_CREATE,
    "post.reply.create": _K.POST_CREATE, "post.quote.create": _K.POST_CREATE,
    "post.repost.create": _K.POST_CREATE, "post.delete": _K.POST_DELETE, "like.create": _K.LIKE,
    "follow.follow": _K.FOLLOW, "follow.unfollow": _K.UNFOLLOW, "block.block": _K.BLOCK,
    "block.unblock": _K.UNBLOCK, "mute.mute": _K.MUTE, "mute.unmute": _K.UNMUTE,
    "dm.sent": _K.DM_EVENT, "dm.received": _K.DM_EVENT, "dm.read": _K.DM_READ,
    "dm.indicate_typing": _K.DM_TYPING, "oauth.revoke": _K.USER_REVOKE,
}


def app_route_key(app_id: XAppId) -> str:
    """The ``network_webhook`` route key that names the organisation of an app's webhook."""
    return hashlib.sha256(f"x.app:{app_id}".encode()).hexdigest()


def _scheme(header: str) -> SignatureScheme:
    """``sha256=`` and the base64 HMAC-SHA256 of the raw bytes, keyed by the secret's text."""
    return SignatureScheme(
        signature_header=header, timestamp_header=None, message_id_header=None, signed="{body}",
        signature_prefix="sha256=", secret_encoding=SignatureEncoding.TEXT, secret_prefix="",
    )


def _text(value: object) -> str:
    return str(value) if isinstance(value, str) or type(value) is int else ""


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _events(body: dict) -> list[XWebhookEvent]:
    now = datetime.now(timezone.utc)

    def event(kind, user, event_id, payload):
        for_user = XUserRef(user) if user else None
        return XWebhookEvent(kind, for_user, now, event_id=event_id, payload=payload)

    data = _dict(body.get("data"))
    if isinstance(data.get("event_type"), str):  # X Activity
        kind = data["event_type"]
        found = _K.CHAT_EVENT if kind.startswith("chat.") else (
            _K.PROFILE_UPDATE if kind.startswith("profile.update.") else _XAA.get(kind, _K.OTHER))
        payload = _dict(data.get("payload"))
        user = _text(_dict(data.get("filter")).get("user_id"))
        if not user and found is _K.USER_REVOKE:  # its filter may be empty
            user = _text(_dict(payload.get("source")).get("user_id"))
        return [event(found, user, _text(data.get("event_uuid")), data)]

    user = _text(body.get("for_user_id"))
    beside = {key: value for key, value in body.items()
              if key != "for_user_id" and not key.endswith("_events") and key != "user_event"}
    out = []
    revoke = _dict(_dict(body.get("user_event")).get("revoke"))
    if revoke:
        source = _text(_dict(revoke.get("source")).get("user_id"))
        out.append(event(_K.USER_REVOKE, source, "", {"event": revoke}))
    for key, items in body.items():
        if not key.endswith("_events") or not isinstance(items, list):
            continue
        for item in items:
            item = _dict(item)
            kind = _AAA.get(key, _K.OTHER)
            if key in ("follow_events", "block_events", "mute_events"):
                kind = _UNDO.get(_text(item.get("type")), kind)
            item_id = _text(item.get("id_str") or item.get("id") or _dict(item.get("status")).get("id"))
            out.append(event(kind, user, item_id, {**beside, "event": item}))
    return out


class AccountActivityWebhooks(Adapter, XWebhookPort):
    """X API v2 webhooks and activity subscriptions.

    Receiving works: the CRC answer, the signature check and the parsing of a
    delivery. Every call to /2/webhooks, /2/account_activity and
    /2/activity/subscriptions is a stub with its own option.

    The CRC answer and the signature are ``sha256=`` and the base64
    HMAC-SHA256, keyed with the app's OAuth 2.0 client secret, or with its
    consumer secret for an OAuth 1.0a app.

    Config: ``database``, ``secrets`` and ``routes``. X calls before any
    organisation is known, so the app's organisation comes from the
    ``network_webhook`` route :func:`app_route_key` names. Whoever registers
    the webhook adds that route.
    """

    option_id = "x.api.webhooks.account_activity"

    # -- XWebhookPort ------------------------------------------------------

    @tenantless
    async def answer_crc(
        self, app_id: XAppId, crc_token: str, *,
        headers: Mapping[str, str] | None = None, nonce: str = "",
    ) -> str:
        """X signs its question. *headers* and *nonce* are that GET's: with no good
        signature over ``crc_token=<token>&nonce=<nonce>`` nothing is answered.
        """
        if not isinstance(crc_token, str) or not _CRC_TOKEN.fullmatch(crc_token):
            raise PolicyRefused(
                "That is not X's challenge. هذا ليس تحدي X.", policy_id="x.api.webhooks.crc",
            )
        asked = f"crc_token={crc_token}&nonce={nonce}".encode()
        if not (headers and isinstance(nonce, str) and _NONCE.fullmatch(nonce)
                and await self.verify_signature(app_id, headers, asked)):
            raise PolicyRefused(
                "X's challenge is not signed by X. تحدي X غير موقّع من X.",
                policy_id="x.api.webhooks.crc",
            )
        found = await self._app(app_id)
        ref_id = None
        if found is not None:
            ctx, app = found
            ref_id = app["client_secret_ref_id"] or app["consumer_secret_ref_id"]
        if ref_id is None:
            raise PolicyRefused(_NO_APP, policy_id="x.api.webhooks.crc")
        secret = await self._part("secrets").resolve(ctx, SecretRef(SecretRefId(UUID(str(ref_id)))))
        signed = sign_request_headers(
            _scheme("response_token"), secret.reveal(), crc_token.encode("ascii"),
            message_id="", timestamp=datetime.now(timezone.utc),
        )
        return signed["response_token"]

    @tenantless
    async def verify_signature(self, app_id: XAppId, headers: Mapping[str, str], body: bytes) -> bool:
        """For the CRC's own GET, *body* is ``crc_token=<token>&nonce=<nonce>``."""
        found = await self._app(app_id)
        if found is None:
            return False
        ctx, app = found
        header, ref_id = _OAUTH2_HEADER, app["client_secret_ref_id"]
        # A new header that fails is not rescued by the legacy one.
        if ref_id is None or not any(str(name).casefold() == header for name in headers):
            header, ref_id = _LEGACY_HEADER, app["consumer_secret_ref_id"]
        if ref_id is None:
            return False
        accepted = await self._part("secrets").resolve_accepted(
            ctx, SecretRef(SecretRefId(UUID(str(ref_id)))))
        return any(
            verify_signed_request(
                _scheme(header), secret.reveal(), headers, body, now=0, tolerance_s=0)
            for secret in accepted
        )

    @tenantless
    async def parse_events(
        self, app_id: XAppId, headers: Mapping[str, str], body: bytes,
    ) -> tuple[XWebhookEvent, ...]:
        # Checked here too: nothing unsigned is ever parsed.
        if not await self.verify_signature(app_id, headers, body):
            raise PolicyRefused(_BAD_DELIVERY, policy_id="x.api.webhooks.signature")
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise PolicyRefused(_BAD_DELIVERY, policy_id="x.api.webhooks.signature")
        return tuple(_events(data))

    def _part(self, name: str):
        found = self.config.get(name)
        if found is None:
            raise ConfigError(f"X webhooks have no '{name}'. خطافات X ينقصها '{name}'.")
        return found

    async def _app(self, app_id: XAppId) -> tuple[Context, Mapping] | None:
        database, routes = self._part("database"), self._part("routes")
        tenant = await routes.resolve(RouteKind.NETWORK_WEBHOOK, app_route_key(app_id))
        if tenant is None:
            return None
        ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="x.webhook")

        async def work(session):
            return await session.fetch_one(
                "select client_secret_ref_id, consumer_secret_ref_id from x_apps "
                "where tenant_id = %s and id = %s and status = 'active'",
                (tenant, app_id),
            )

        app = await database.transaction(ctx, work)
        return None if app is None else (ctx, app)

    async def register_webhook(self, ctx: Context, account_id: XAccountId, url: str) -> XWebhookInfo:
        self._not_wired()

    async def webhooks(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookInfo, ...]:
        self._not_wired()

    async def revalidate_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> bool:
        self._not_wired()

    async def delete_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def replay_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, start: datetime, end: datetime,
    ) -> str:
        self._not_wired()

    async def subscribe_account(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def account_subscribed(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> bool:
        self._not_wired()

    async def subscribed_accounts(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> tuple[XUserRef, ...]:
        self._not_wired()

    async def subscription_count(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()

    async def unsubscribe_account(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, user: XUserRef,
    ) -> None:
        self._not_wired()

    async def activity_subscriptions(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XActivitySubscription, ...]:
        self._not_wired()

    async def create_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def update_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def delete_activity_subscriptions(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XActivitySubscriptionRef],
    ) -> None:
        self._not_wired()
