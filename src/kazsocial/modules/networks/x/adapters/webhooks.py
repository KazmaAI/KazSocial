"""Webhooks, X Activity subscriptions and the CRC challenge.

X's Account Activity API ends on 31 March 2027, so events come from the X
Activity API. Read on docs.x.com on 25 Dec 2026:

* https://docs.x.com/x-api/activity/introduction
* https://docs.x.com/x-api/activity/event-payloads
* https://docs.x.com/x-api/activity/create-x-activity-subscription
* https://docs.x.com/x-api/webhooks/introduction
* https://docs.x.com/x-api/account-activity/migrate/aaa-to-xaa-migration

A call that asks X goes through the SDK, ``client.webhooks`` and
``client.activity``, with the app's bearer token. The challenge and the
signature are checked here. A write whose outcome is unknown is not retried:
registering and subscribing first ask X what is already there.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    ConfigError, DeliveryNotStarted, DeliveryUnknown, PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccountId, EventEffect, NetworkId, ReceivedInteraction, Visibility,
)
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAccountStatus, XActivityEventKind, XActivitySubscription,
    XActivitySubscriptionRef, XAppId, XIntakeMode, XUserRef, XWebhookEvent, XWebhookInfo,
    XWebhookPort, XWebhookRef, XWebhookSubscriptionId, XWebhookSubscriptionRecord,
)
from kazsocial.modules.security.ports import (
    SecretRef, SecretRefId, SignatureEncoding, SignatureScheme, parse_secret_uri,
    sign_request_headers, verify_signed_request,
)
from kazsocial.modules.storage.ports import RouteKind

#: X's challenge. Nothing else is signed: a signed event body would be a forged delivery.
_CRC_TOKEN = re.compile(r"[A-Za-z0-9_-]{48}")
#: The nonce of a CRC question: one query value, so nothing else can be slipped into
#: the signed text.
_NONCE = re.compile(r"[A-Za-z0-9_.~-]{1,128}")
_OAUTH2_HEADER = "x-twitter-webhooks-signature-oauth2"
_LEGACY_HEADER = "x-twitter-webhooks-signature"

#: The events that may be subscribed: mentions, replies, direct messages received
#: and the account's own deleted posts. Nothing that watches what people do.
#: ``oauth.revoke`` is not one that is subscribed: X's list of them has no such event.
_SUBSCRIBABLE = frozenset({
    "post.mention.create", "post.reply.create", "post.delete", "dm.received",
})
_POSTS = {
    "post.mention.create": "conversations.mention",
    "post.reply.create": "conversations.public_reply",
}
_DELETED = "x.post_deleted"
#: What the network adapter declares as its ``EVENT_EFFECTS`` for these items.
EVENT_EFFECTS = {_DELETED: EventEffect.DELETES}

_NO_ACCOUNT = "The X account or its app is not ready. حساب X أو تطبيقه غير جاهز."
_NOT_OURS = (
    "Only this account's own mentions, replies, messages and deletions are subscribed, "
    "to a webhook that is registered. "
    "لا يُشترك إلا في إشارات هذا الحساب وردوده ورسائله وحذفه، على خطاف ويب مسجّل."
)
_UNKNOWN = "X did not say whether this was done. لم يقل X ما إذا تم هذا."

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


async def end_activity_subscriptions(activity, ctx, account_id) -> tuple[str, bool]:
    """End this account's Activity subscriptions once, before a token is revoked.

    The word is ``removed`` or ``not_removed``. The second value is true when
    X's answer is unknown. A refusal is ``not_removed`` and not unknown.
    Nothing is tried again, and the caller is not stopped.
    """
    if activity is None:
        return "not_removed", False
    try:
        held = await activity.activity_subscriptions(ctx, XAccountId(account_id))
        refs = tuple(item.id for item in held if getattr(item, "id", None) is not None)
        if refs:
            await activity.delete_activity_subscriptions(ctx, XAccountId(account_id), refs)
    except DeliveryUnknown:
        return "not_removed", True
    except (DeliveryNotStarted, RefusedBeforeEffect):
        return "not_removed", False
    except Exception:
        return "not_removed", True
    return "removed", False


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
            user = _text(payload.get("user_id")
                         or _dict(payload.get("source")).get("user_id"))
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


def _when(value: object) -> datetime | None:
    try:
        if isinstance(value, str) and value.isdigit():  # milliseconds
            return datetime.fromtimestamp(int(value) / 1000, timezone.utc)
        found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, OverflowError, OSError):
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def _items(event: XWebhookEvent) -> list[ReceivedInteraction]:
    """What one X Activity event says, as intake items. Every other event is nothing."""
    data = _dict(event.payload)
    name, me = data.get("event_type"), str(event.for_user or "")
    body = _dict(data.get("payload"))
    if not me or not isinstance(name, str):
        return []

    def item(kind, external_id, user, when, visibility, **more):
        return ReceivedInteraction(
            network=NetworkId("x.network"), external_account_id=me, kind=kind,
            external_id=external_id, external_user_id=user,
            occurred_at=when or event.received_at, visibility=visibility, **more)

    if name == "post.delete":
        post = _text(body.get("id"))
        return [] if not post else [item(
            _DELETED, post, _text(body.get("author_id")) or me,
            _when(data.get("created_at")), Visibility.PUBLIC)]

    if name in _POSTS:
        post, author = _text(body.get("id")), _text(body.get("author_id"))
        if not post or not author or author == me:  # the account does not engage itself
            return []
        users = _dict(data.get("includes")).get("users")
        known = next((_dict(user) for user in users if _text(_dict(user).get("id")) == author),
                     {}) if isinstance(users, list) else {}
        referenced = body.get("referenced_tweets")
        answered = _text(body.get("in_reply_to_tweet_id")) or next(
            (_text(_dict(one).get("id"))
             for one in (referenced if isinstance(referenced, list) else [])
             if _dict(one).get("type") == "replied_to"), "")
        return [item(
            _POSTS[name], post, author, _when(body.get("created_at")), Visibility.PUBLIC,
            text=_text(body.get("text")), handle=_text(known.get("username")),
            display_name=_text(known.get("name")), language=_text(body.get("lang")) or None,
            conversation_external_id=_text(body.get("conversation_id")) or None,
            in_reply_to_external_id=answered or None)]

    if name != "dm.received":
        return []
    out = []
    messages = body.get("direct_message_events")
    for message in messages if isinstance(messages, list) else []:
        message = _dict(message)
        made = _dict(message.get("message_create"))
        sent, sender = _text(message.get("id")), _text(made.get("sender_id"))
        if message.get("type") != "message_create" or not sent or not sender or sender == me:
            continue
        known = _dict(_dict(_dict(body.get("users")).get(sender)).get("data"))
        out.append(item(
            "conversations.private_message", sent, sender,
            _when(message.get("created_timestamp")), Visibility.PRIVATE,
            text=_text(_dict(made.get("message_data")).get("text")),
            handle=_text(known.get("username")), display_name=_text(known.get("name")),
            # A private message is answered to its sender.
            conversation_external_id=sender))
    return out


def _https(url: object) -> bool:
    """X takes a public https address with no port."""
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
        return bool(parts and parts.scheme == "https" and parts.hostname
                    and parts.port is None and parts.username is None)
    except ValueError:
        return False


def _info(found: object) -> XWebhookInfo:
    return XWebhookInfo(
        XWebhookRef(_text(found.id)), str(found.url or ""), bool(found.valid),
        _when(found.created_at))


def _subscription(found: object) -> XActivitySubscription:
    where = getattr(found.filter, "user_id", None)
    return XActivitySubscription(
        event_type=str(found.event_type or ""), filter={"user_id": _text(where)},
        id=XActivitySubscriptionRef(_text(found.subscription_id)), tag=found.tag or "",
        webhook=XWebhookRef(found.webhook_id) if found.webhook_id else None,
        expires_at=_when(found.expires_at) if found.expires_at else None)


class AccountActivityWebhooks(Adapter, XWebhookPort):
    """X API v2 webhooks and X Activity subscriptions.

    Working: the CRC answer, the signature check, parsing a delivery, turning it
    into intake items (:meth:`receive_delivery`), registering, listing, checking
    and deleting a webhook, and subscribing an account to its own events.
    Account Activity subscriptions, which X is ending, replay and changing a
    subscription are stubs with their own options.

    The CRC answer and the signature are ``sha256=`` and the base64
    HMAC-SHA256, keyed with the app's OAuth 2.0 client secret, or with its
    consumer secret for an OAuth 1.0a app.

    Config: ``database``, ``secrets`` and ``routes``. X calls before any
    organisation is known, so the app's organisation comes from the
    ``network_webhook`` route :func:`app_route_key` names, which
    :meth:`register_webhook` adds. The calls to X also use ``records``
    (``XAccountRecordsPort``), ``store`` (the conversations' accounts),
    ``integration`` (``XIntegrationRecordsPort``), ``auth`` (the app's bearer
    token, ``x.auth.app_bearer``) and ``xdk_client``, the seam of
    ``x.auth.oauth2_pkce``.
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

    # -- receiving ---------------------------------------------------------

    @tenantless
    async def receive_delivery(
        self, app_id: XAppId, headers: Mapping[str, str], body: bytes,
    ) -> tuple[ReceivedInteraction, ...]:
        """One X Activity delivery: revoked access closes its connection here, and
        the rest comes back as intake items for the caller to hand to intake.

        An unsigned delivery is refused. An item repeated in the delivery is
        returned once. A delivery X sends again returns the same items with the
        same ids, which intake stores once.
        """
        events = await self.parse_events(app_id, headers, body)
        for event in events:
            if event.kind is XActivityEventKind.USER_REVOKE and event.for_user:
                await self._revoked(app_id, event)
        found: dict[tuple, ReceivedInteraction] = {}
        for event in events:
            for item in _items(event):
                found.setdefault(
                    (item.external_account_id, item.external_id, item.kind == _DELETED), item)
        return tuple(found.values())

    async def _revoked(self, app_id: XAppId, event: XWebhookEvent) -> None:
        """Decision 14: the connection is closed for good and erased.

        Only an account of the app that signed. A revocation older than the
        sign-in is a repeat of one already dealt with. Safe to run again.
        """
        records, store = self._part("records"), self._part("store")
        app, routed = await self._app(app_id), await records.route_x_user(event.for_user)
        if app is None or routed is None or routed[0] != app[0].tenant_id:
            return
        ctx, account_id = app[0], routed[1]
        details = await records.get_account(ctx, account_id)
        if details is None or details.x_app_id != app_id:
            return
        shared = await store.get_account(ctx, ConnectedAccountId(account_id))
        data = _dict(event.payload)
        said = _dict(data.get("payload") or data.get("event"))
        when = _when(said.get("date_time")) or _when(data.get("created_at"))
        if when is not None and shared.connected_at > when:
            return
        # Closing drops the user's route, so it comes after what needs a retry.
        await records.revoke_tokens(ctx, account_id)
        await self._forget_subscriptions(ctx, app_id, lambda row: row.account_id == account_id)
        await store.require_sign_in(
            ctx, ConnectedAccountId(account_id), shared.connected_at, withdrawn=True)
        await records.set_account_status(ctx, account_id, XAccountStatus.DISCONNECTED)

    # -- helpers -----------------------------------------------------------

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
        ctx = Context(
            tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id=f"x.webhook-{new_id()}")

        async def work(session):
            return await session.fetch_one(
                "select client_secret_ref_id, consumer_secret_ref_id from x_apps "
                "where tenant_id = %s and id = %s and status = 'active'",
                (tenant, app_id),
            )

        app = await database.transaction(ctx, work)
        return None if app is None else (ctx, app)

    async def _app_of(self, ctx: Context, account_id: XAccountId) -> XAppId:
        records = self._part("records")
        details = await records.get_account(ctx, account_id)
        if details is None or await records.get_app(ctx, details.x_app_id) is None:
            raise ConfigError(_NO_ACCOUNT)
        return details.x_app_id

    async def _x(self, ctx: Context, app_id: XAppId, call: Callable, *, write: bool):
        """One SDK call as the app, in a worker thread. Nothing is retried."""
        ref = await self._part("auth").app_bearer(ctx, app_id)
        token = (await self._part("secrets").resolve(ctx, parse_secret_uri(ref))).reveal()
        client = self._part("xdk_client")(ctx, access_token=token, delivers_nothing=True)
        statuses: list[int] = []
        client.session.hooks.setdefault("response", []).append(
            lambda response, *_args, **_kwargs: statuses.append(response.status_code))
        try:
            return await asyncio.to_thread(call, client)
        except (ConfigError, RefusedBeforeEffect):
            raise  # the transport's own refusals
        except Exception:
            # The SDK's message holds X's answer body. Only the status is kept.
            status = statuses[-1] if statuses else 0
            if 400 <= status < 500:
                reason = {404: "x_not_found", 429: "rate_limited"}.get(status, "x_refused")
                raise RefusedBeforeEffect(
                    "X refused this. رفض X هذا.", reason=reason) from None
            if write:
                raise DeliveryUnknown(_UNKNOWN) from None
            raise RefusedBeforeEffect(
                "X is unavailable. X غير متاح.", reason="unavailable") from None
        finally:
            client.session.close()

    async def _gone(self, ctx: Context, app_id: XAppId, call: Callable) -> None:
        """A removal. What is not there is removed."""
        try:
            await self._x(ctx, app_id, call, write=True)
        except RefusedBeforeEffect as exc:
            if exc.reason != "x_not_found":
                raise

    async def _hooks(self, ctx: Context, app_id: XAppId) -> tuple[XWebhookInfo, ...]:
        answer = await self._x(ctx, app_id, lambda c: c.webhooks.get(), write=False)
        return tuple(_info(found) for found in answer.data or ())

    async def _rows(self, ctx: Context, app_id: XAppId) -> tuple[XWebhookSubscriptionRecord, ...]:
        return await self._part("integration").webhook_subscriptions(ctx, app_id)

    async def _save_row(
        self, ctx: Context, app_id: XAppId, webhook: XWebhookRef, url: str, *,
        account_id: XAccountId | None = None,
        subscription: XActivitySubscriptionRef | None = None, checked: datetime | None = None,
    ) -> None:
        """Insert or update the one row of this webhook, or of this subscription."""
        held = next((
            row for row in await self._rows(ctx, app_id)
            if row.webhook == webhook and row.activity_subscription == subscription), None)
        await self._part("integration").save_webhook_subscription(ctx, XWebhookSubscriptionRecord(
            id=XWebhookSubscriptionId(new_id()) if held is None else held.id, app_id=app_id,
            webhook=webhook, url=url, mode=XIntakeMode.X_ACTIVITY, account_id=account_id,
            activity_subscription=subscription, active=True, last_crc_at=checked))

    async def _forget_subscriptions(
        self, ctx: Context, app_id: XAppId, which: Callable,
    ) -> None:
        integration = self._part("integration")
        for row in await self._rows(ctx, app_id):
            if row.active and which(row):
                await integration.save_webhook_subscription(ctx, replace(row, active=False))

    async def _unroute(self, ctx: Context, app_id: XAppId) -> None:
        """The app's route goes with its last webhook."""
        if not any(row.active and row.activity_subscription is None
                   for row in await self._rows(ctx, app_id)):
            await self._part("routes").remove(
                ctx, RouteKind.NETWORK_WEBHOOK, app_route_key(app_id))

    # -- webhooks ----------------------------------------------------------

    async def register_webhook(self, ctx: Context, account_id: XAccountId, url: str) -> XWebhookInfo:
        """Register the app's webhook, or take up the one X already has at *url*.

        The app is routed first: X asks its CRC question while it registers.
        """
        if not _https(url):
            raise PolicyRefused(
                "X takes only a public https address with no port. "
                "لا يقبل X إلا عنوان https عاما بلا رقم منفذ.",
                policy_id="x.api.webhooks.account_activity",
            )
        app_id = await self._app_of(ctx, account_id)
        await self._part("routes").add(ctx, RouteKind.NETWORK_WEBHOOK, app_route_key(app_id))
        try:
            found = next(
                (hook for hook in await self._hooks(ctx, app_id) if hook.url == url), None)
            if found is None:
                def create(client):
                    from xdk.webhooks.models import CreateRequest

                    return client.webhooks.create(CreateRequest(url=url))

                made = (await self._x(ctx, app_id, create, write=True)).data
                if made is None or not made.id:
                    raise DeliveryUnknown(_UNKNOWN)
                found = _info(made)
        except RefusedBeforeEffect:
            await self._unroute(ctx, app_id)
            raise
        await self._save_row(
            ctx, app_id, found.id, url,
            checked=datetime.now(timezone.utc) if found.valid else None)
        return found

    async def webhooks(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookInfo, ...]:
        return await self._hooks(ctx, await self._app_of(ctx, account_id))

    async def revalidate_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> bool:
        app_id = await self._app_of(ctx, account_id)
        answer = await self._x(
            ctx, app_id, lambda c: c.webhooks.validate(str(webhook)), write=True)
        valid = bool(answer.data and answer.data.valid)
        for row in await self._rows(ctx, app_id):
            if row.webhook == webhook and row.active and row.activity_subscription is None:
                await self._save_row(
                    ctx, app_id, webhook, row.url,
                    checked=datetime.now(timezone.utc) if valid else None)
        return valid

    async def delete_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        app_id = await self._app_of(ctx, account_id)
        await self._gone(ctx, app_id, lambda c: c.webhooks.delete(str(webhook)))
        await self._forget_subscriptions(ctx, app_id, lambda row: row.webhook == webhook)
        await self._unroute(ctx, app_id)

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
        """What X holds for this account's own user id."""
        app_id = await self._app_of(ctx, account_id)
        me = (await self._part("store").get_account(
            ctx, ConnectedAccountId(account_id))).external_id

        def read(client):
            return [found for page in client.activity.get_subscriptions(user_id=me)
                    for found in page.data or ()]

        answer = await self._x(ctx, app_id, read, write=False)
        return tuple(
            found for found in map(_subscription, answer) if found.filter["user_id"] == me)

    async def create_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        """One of the account's own events, to a registered webhook. One that X
        already holds is returned, so asking again after an unknown outcome is safe.
        """
        app_id = await self._app_of(ctx, account_id)
        shared = await self._part("store").get_account(ctx, ConnectedAccountId(account_id))
        webhook, me = subscription.webhook, shared.external_id
        hook = next((
            row for row in await self._rows(ctx, app_id)
            if row.webhook == webhook and row.active and row.activity_subscription is None), None)
        if (subscription.event_type not in _SUBSCRIBABLE
                or dict(subscription.filter) != {"user_id": me}
                or shared.status is not AccountStatus.CONNECTED or hook is None):
            raise PolicyRefused(_NOT_OURS, policy_id="x.api.webhooks.account_activity")
        made = next((
            found for found in await self.activity_subscriptions(ctx, account_id)
            if found.event_type == subscription.event_type and found.webhook == webhook), None)
        if made is None:
            asked = {
                "event_type": subscription.event_type, "filter": {"user_id": me},
                "webhook_id": str(webhook),
            }
            if subscription.tag:
                asked["tag"] = subscription.tag
            if subscription.expires_at is not None:
                asked["expires_at"] = subscription.expires_at.astimezone(timezone.utc).isoformat()

            def create(client):
                from xdk.activity.models import CreateSubscriptionRequest

                return client.activity.create_subscription(
                    CreateSubscriptionRequest.model_validate(asked))

            data = (await self._x(ctx, app_id, create, write=True)).data
            found = None if data is None else data.subscription
            if found is None or not found.subscription_id:
                raise DeliveryUnknown(_UNKNOWN)
            made = replace(subscription, id=XActivitySubscriptionRef(str(found.subscription_id)))
        await self._save_row(
            ctx, app_id, webhook, hook.url, account_id=account_id, subscription=made.id)
        return made

    async def update_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        self._not_wired()

    async def delete_activity_subscriptions(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XActivitySubscriptionRef],
    ) -> None:
        """Only subscriptions X lists for this account's user are deleted. Works for
        a disconnected account too.
        """
        app_id = await self._app_of(ctx, account_id)
        held = {found.id for found in await self.activity_subscriptions(ctx, account_id)}
        for ref in refs:
            if ref in held:
                await self._gone(
                    ctx, app_id,
                    lambda c, ref=ref: c.activity.delete_subscription(str(ref)))
        await self._forget_subscriptions(
            ctx, app_id,
            lambda row: row.account_id == account_id and row.activity_subscription in refs)
