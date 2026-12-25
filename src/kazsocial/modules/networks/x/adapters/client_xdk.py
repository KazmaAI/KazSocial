"""The official X API v2 client built on X's own SDK, XDK (the ``xdk`` package)."""

from __future__ import annotations

import asyncio
import contextvars
import json
import weakref
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ContentGone, CredentialsRefused, DeliveryNotStarted, DeliveryUnknown, NotWired, RefusedBeforeEffect,
)
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.security.ports import OutboundRequest, SecretRef, SecretRefId, parse_secret_uri
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XApiResponse, XArticleRef, XArticleRequest, XAuthKind, XBookmarkFolder,
    XBookmarkFolderRef, XBotInfo, XBotRef, XBroadcastInfo, XBroadcastRef, XBroadcastRequest,
    XChatConversationInfo, XChatConversationRef, XChatEvent, XChatMessageRef, XChatRequestRef, XCommunityInfo,
    XCommunityRef, XCountGranularity, XCounts, XDeveloperAccount, XDmConversationRef, XDmEvent, XDmEventRef,
    XDmMessage, XFieldSet, XListInfo, XListRef, XListSpec, XMediaCategory, XMediaInfo, XMediaKey,
    XMediaMetadata, XMediaRef, XNativeDraft, XNativeDraftRef, XNewsRef, XNewsStory, XNoteInfo, XNoteRef,
    XNoteRequest, XPage, XPollInfo, XPollSpec, XPost, XPostAnalytics, XPostRef, XPostRequest,
    XRateLimitKey, XRateLimitState,
    XReadOptions, XReferencedPost, XReplySettings, XSpaceInfo, XSpaceRef, XTokenGrant, XTrend,
    XTrendLocation, XUploadSession, XUsage, XUsageCredits, XUser, XUserRef, XWoeid,
)


#: Shorter than a stale delivery, so a request cannot still be open when one is.
_TIMEOUT_S = 20.0
#: SDK calls wait here, not on the loop's default executor. The pinned client
#: looks names up on that one, and a full default pool would wait on itself.
_SDK_WORKERS = 4
_BASE = "https://api.x.com"
#: Set around the one call that builds a client, so its transport accepts only
#: that operation. Sign-in leaves it unset and may post wherever the SDK posts.
_EXPECTED: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar(
    "kazsocial_xdk_expected", default=None,
)
_NOT_FOUND = "https://api.x.com/2/problems/resource-not-found"
_TOKEN_KIND = {XAuthKind.OAUTH2_USER: "oauth2_access", XAuthKind.OAUTH1_USER: "oauth1_access"}

_NO_TOKEN = "This account has no access token. هذا الحساب بلا رمز وصول."
_UNKNOWN = "X did not say whether this was done. لم يقل X ما إذا تم هذا."
_SIGNED_OUT = "X refused the sign-in. رفض X تسجيل الدخول."
_FORBIDDEN = "X forbade this. رفض X هذا."
_LIMITED = "X is limiting the rate. X يحد المعدل."
_UNAVAILABLE = "X is unavailable. X غير متاح."
_GONE = "X says the post being answered is gone. يقول X إن المنشور الذي يُرد عليه لم يعد موجودا."
_OPERATION = "That operation is not in X's catalogue. هذه العملية ليست في فهرس X."
_PATH = "The request does not match the operation. الطلب لا يطابق العملية."
_STOPPED = "The request was not sent. لم يُرسَل الطلب."
_CLOSED = "The X client is closed. عميل X مغلق."
_NO_SDK = "X's SDK (xdk 0.19.0) is not installed. حزمة X البرمجية غير مثبتة."

#: What a post record reads. ``author_id`` and the references are expansions:
#: X does not return them unless they are asked for.
_POST_FIELDS = (
    "attachments", "community_id", "conversation_id", "created_at", "entities", "lang",
    "possibly_sensitive", "public_metrics", "reply_settings", "text",
)
_POST_EXPANSIONS = (
    "attachments.media_keys", "attachments.poll_ids", "author_id", "edit_history_post_ids",
    "in_reply_to_user_id", "referenced_posts",
)
_POST_USER_FIELDS = ("id", "name", "org_only", "username")
#: What a user record reads.
_USER_FIELDS = (
    "created_at", "description", "id", "location", "name", "parody", "profile_image_url",
    "org_only", "protected", "public_metrics", "url", "username", "verified_type",
)
_DM_FIELDS = ("attachments", "created_at", "dm_conversation_id", "event_type", "id", "text")
_DM_EXPANSIONS = ("attachments.media_keys", "referenced_posts", "sender_id")

_OPS: dict[str, dict[str, object]] | None = None


def _operations() -> dict[str, dict[str, object]]:
    global _OPS
    if _OPS is None:
        from pathlib import Path

        raw = json.loads(Path(__file__).with_name("operations.json").read_text(encoding="utf-8"))
        _OPS = {str(item["id"]): item for item in raw["operations"]}
    return _OPS


def _expect(operation_id: str, params: Mapping[str, object] | None) -> tuple[str, str, dict[str, object]]:
    """Method, path and leftover query. Nothing is sent when the catalogue disagrees."""
    found = _operations().get(operation_id)
    if found is None:
        raise DeliveryNotStarted(_OPERATION, reason="operation")
    method = str(found["method"]).upper()
    path = str(found["path"])
    query = dict(params or {})
    for name in list(query):
        token = "{" + name + "}"
        if token in path:
            path = path.replace(token, quote(str(query.pop(name)), safe=""))
    if "{" in path:
        raise DeliveryNotStarted(_OPERATION, reason="operation")
    return method, path, _query(query)


def _query(params: Mapping[str, object]) -> dict[str, object]:
    out: dict[str, object] = {}
    for name, value in params.items():
        if value is None:
            continue
        if isinstance(value, datetime):
            out[name] = value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        elif isinstance(value, (list, tuple)):
            out[name] = ",".join(str(item) for item in value)
        elif isinstance(value, bool):
            out[name] = "true" if value else "false"
        else:
            out[name] = value
    return out


def _when(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _num(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        found = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if found.tzinfo is None:
        return found.replace(tzinfo=timezone.utc)
    return found


def _types(payload: object) -> tuple[str, ...]:
    if not isinstance(payload, dict):
        return ()
    found: list[str] = []
    if isinstance(payload.get("type"), str):
        found.append(payload["type"])
    errors = payload.get("errors")
    if isinstance(errors, list):
        for item in errors:
            if isinstance(item, dict) and isinstance(item.get("type"), str):
                found.append(item["type"])
    return tuple(found)


def _plain(value: object) -> dict[str, object]:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        dumped = value.model_dump(mode="json")  # type: ignore[union-attr]
        return dumped if isinstance(dumped, dict) else {}
    return dict(value) if isinstance(value, Mapping) else {}


def _ints(value: object) -> dict[str, int]:
    raw = _plain(value)
    out: dict[str, int] = {}
    for key, item in raw.items():
        number = _num(item)
        if number is not None:
            out[str(key)] = number
    return out


def _ref_text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _post(value: object) -> XPost | None:
    raw = _plain(value)
    post_id = _ref_text(raw.get("id"))
    if not post_id:
        return None
    referenced = []
    for item in raw.get("referenced_posts") or []:
        if isinstance(item, Mapping) and item.get("id") and item.get("type"):
            referenced.append(XReferencedPost(str(item["type"]), XPostRef(str(item["id"]))))
    attachments = raw.get("attachments") if isinstance(raw.get("attachments"), Mapping) else {}
    keys = attachments.get("media_keys") if isinstance(attachments, Mapping) else ()
    settings = raw.get("reply_settings")
    reply = None
    if isinstance(settings, str):
        try:
            reply = XReplySettings(settings)
        except ValueError:
            reply = None
    history = raw.get("edit_history_post_ids") or ()
    return XPost(
        id=XPostRef(post_id), text=str(raw.get("text") or ""),
        author=XUserRef(str(raw["author_id"])) if raw.get("author_id") else None,
        created_at=_time(raw.get("created_at")),
        lang=raw.get("lang") if isinstance(raw.get("lang"), str) else None,
        conversation_id=XPostRef(str(raw["conversation_id"])) if raw.get("conversation_id") else None,
        in_reply_to_user=(
            XUserRef(str(raw["in_reply_to_user_id"])) if raw.get("in_reply_to_user_id") else None
        ),
        referenced=tuple(referenced),
        media_keys=tuple(XMediaKey(str(item)) for item in keys or () if item),
        community=XCommunityRef(str(raw["community_id"])) if raw.get("community_id") else None,
        reply_settings=reply, possibly_sensitive=bool(raw.get("possibly_sensitive")),
        edit_history=tuple(XPostRef(str(item)) for item in history if item),
        public_metrics=_ints(raw.get("public_metrics")), raw=raw,
    )


def _user(value: object) -> XUser | None:
    raw = _plain(value)
    user_id = _ref_text(raw.get("id"))
    if not user_id:
        return None
    return XUser(
        id=XUserRef(user_id), username=str(raw.get("username") or ""), name=str(raw.get("name") or ""),
        created_at=_time(raw.get("created_at")), description=str(raw.get("description") or ""),
        location=str(raw.get("location") or ""), url=str(raw.get("url") or ""),
        protected=bool(raw.get("protected")),
        verified_type=raw.get("verified_type") if isinstance(raw.get("verified_type"), str) else None,
        parody=bool(raw.get("parody")), profile_image_url=str(raw.get("profile_image_url") or ""),
        public_metrics=_ints(raw.get("public_metrics")), raw=raw,
    )


def _event(value: object) -> XDmEvent | None:
    raw = _plain(value)
    event_id = _ref_text(raw.get("id"))
    if not event_id:
        return None
    attachments = raw.get("attachments") if isinstance(raw.get("attachments"), Mapping) else {}
    keys = attachments.get("media_keys") if isinstance(attachments, Mapping) else ()
    referenced = raw.get("referenced_posts") or ()
    post = None
    first = referenced[0] if isinstance(referenced, list) and referenced else None
    if isinstance(first, Mapping) and first.get("id"):
        post = XPostRef(str(first["id"]))
    return XDmEvent(
        id=XDmEventRef(event_id), kind=str(raw.get("event_type") or ""),
        conversation=(
            XDmConversationRef(str(raw["dm_conversation_id"])) if raw.get("dm_conversation_id") else None
        ),
        sender=XUserRef(str(raw["sender_id"])) if raw.get("sender_id") else None,
        text=str(raw.get("text") or ""), created_at=_time(raw.get("created_at")),
        media_keys=tuple(XMediaKey(str(item)) for item in keys or () if item),
        referenced_post=post, raw=raw,
    )


def _page(items: tuple[object, ...], model: object) -> XPage[object]:
    meta = getattr(model, "meta", None)
    raw_meta = _plain(meta)
    nxt = raw_meta.get("next_token")
    prev = raw_meta.get("previous_token")
    count = _num(raw_meta.get("result_count"))
    return XPage(
        items=items, next_token=nxt if isinstance(nxt, str) and nxt else None,
        previous_token=prev if isinstance(prev, str) and prev else None,
        result_count=count if count is not None else len(items),
        includes=_plain(getattr(model, "includes", None)),
    )


def _data_of(model: object) -> object:
    if isinstance(model, Mapping):
        return model.get("data")
    return getattr(model, "data", None)


def _text_attr(value: object, name: str) -> str | None:
    found = value.get(name) if isinstance(value, Mapping) else getattr(value, name, None)
    if isinstance(found, str) and found.strip():
        return found.strip()
    return None


def _usage(model: object) -> XUsage:
    raw = _plain(_data_of(model))
    daily_raw = raw.get("daily_project_usage")
    rows = []
    usage_rows = _plain(daily_raw).get("usage") if not isinstance(daily_raw, list) else daily_raw
    if isinstance(usage_rows, list):
        for item in usage_rows:
            if not isinstance(item, Mapping):
                continue
            when = _time(item.get("date"))
            count = _num(item.get("usage"))
            if when is not None and count is not None:
                rows.append((when, count))
    return XUsage(
        project_cap=_num(raw.get("project_cap")), project_usage=_num(raw.get("project_usage")),
        cap_reset_day=_num(raw.get("cap_reset_day")), daily=tuple(rows), raw=raw,
    )


def _limits(operation_id: str, headers: Mapping[str, str]) -> XRateLimitState:
    reset = _num(headers.get("x-rate-limit-reset"))
    return XRateLimitState(
        operation_id=operation_id, limit=_num(headers.get("x-rate-limit-limit")),
        remaining=_num(headers.get("x-rate-limit-remaining")),
        reset_at=datetime.fromtimestamp(reset, timezone.utc) if reset is not None else None,
        user_24h_limit=_num(headers.get("x-user-limit-24hour-limit")),
        user_24h_remaining=_num(headers.get("x-user-limit-24hour-remaining")),
        app_24h_limit=_num(headers.get("x-app-limit-24hour-limit")),
        app_24h_remaining=_num(headers.get("x-app-limit-24hour-remaining")),
        observed_at=datetime.now(timezone.utc),
    )


def _not_before(headers: Mapping[str, str]) -> datetime | None:
    reset = _num(headers.get("x-rate-limit-reset"))
    if reset is not None:
        return datetime.fromtimestamp(reset, timezone.utc)
    retry = headers.get("retry-after")
    if isinstance(retry, str) and retry.strip().isdigit():
        return datetime.now(timezone.utc) + timedelta(seconds=int(retry.strip()))
    if isinstance(retry, str) and retry:
        from email.utils import parsedate_to_datetime

        try:
            found = parsedate_to_datetime(retry)
        except (TypeError, ValueError, IndexError):
            return None
        if found.tzinfo is None:
            return found.replace(tzinfo=timezone.utc)
        return found
    return None


def _payload_of(exc: BaseException) -> dict[str, object]:
    data = getattr(exc, "data", None)
    if isinstance(data, dict):
        return data
    response = getattr(exc, "response", None)
    if response is not None:
        try:
            parsed = response.json()
        except Exception:
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


class _Hit:
    """What one SDK call came back with. It holds no token and no request."""

    def __init__(self, kind: str, status: int = 0, payload: dict[str, object] | None = None,
                 model: object = None, headers: Mapping[str, str] | None = None, *,
                 stopped: str = "", stopped_reason: str = "") -> None:
        self.kind = kind
        self.status = status
        self.payload = payload or {}
        self.model = model
        self.headers = dict(headers or {})
        #: Why a request that never left was stopped, in both languages.
        self.stopped = stopped
        self.stopped_reason = stopped_reason


class _Holder:
    def __init__(self) -> None:
        self.status: int | None = None
        self.headers: dict[str, str] = {}
        self.handed = False

    def hook(self, response: object, *_args: object, **_kwargs: object) -> object:
        self.status = getattr(response, "status_code", None)
        found: dict[str, str] = {}
        headers = getattr(response, "headers", {}) or {}
        for key, value in headers.items():
            name = str(key).lower()
            if name.startswith("x-rate-limit") or name.startswith("x-app-limit") or name.startswith(
                    "x-user-limit") or name in {"retry-after", "x-transaction-id"}:
                found[name] = str(value)
        self.headers = found
        return response


class _Bridge:
    """Run a coroutine on the caller's loop, in the context captured before the thread.

    ``run_coroutine_threadsafe`` builds the task on the loop thread, so a context
    variable set by the caller (the call guard) would be invisible. The task is
    created with that copied context instead.
    """

    def __init__(self, loop: asyncio.AbstractEventLoop, context: contextvars.Context) -> None:
        self._loop = loop
        self._context = context

    def run(self, coro: object) -> object:
        import concurrent.futures

        done: concurrent.futures.Future[object] = concurrent.futures.Future()

        def start() -> None:
            try:
                task = self._loop.create_task(coro, context=self._context)  # type: ignore[arg-type]
            except BaseException as exc:  # the loop rejected the task; nothing was sent
                done.set_exception(exc)
                return

            def finish(finished: asyncio.Task[object]) -> None:
                if done.cancelled():
                    return
                if finished.cancelled():
                    done.cancel()
                    return
                error = finished.exception()
                if error is not None:
                    done.set_exception(error)
                else:
                    done.set_result(finished.result())

            task.add_done_callback(finish)

        self._loop.call_soon_threadsafe(start)
        return done.result()


def _clear_cancel() -> None:
    task = asyncio.current_task()
    if task is None:
        return
    while task.uncancel():
        pass


def _one(generator: object) -> object:
    """The first page. Closing the generator stops the SDK following the next token."""
    try:
        return next(generator)  # type: ignore[call-overload]
    finally:
        close = getattr(generator, "close", None)
        if close is not None:
            close()


def _mount(client: object, bridge: _Bridge, http: object, ctx: Context, holder: _Holder,
           expected: tuple[str, str] | None, *, delivers_nothing: bool) -> None:
    """Mount a transport that sends nothing itself. Retries and proxies stay off."""
    import requests
    from requests.adapters import HTTPAdapter
    from requests.structures import CaseInsensitiveDict

    class _Pinned(HTTPAdapter):
        def __init__(self) -> None:
            super().__init__(max_retries=0)

        def send(self, request: object, stream: bool = False, timeout: object = None, verify: object = True,
                 cert: object = None, proxies: object = None) -> object:
            del stream, timeout, verify, cert, proxies
            outgoing = str(getattr(request, "method", "")).upper()
            url = str(getattr(request, "url", ""))
            if expected is not None and (outgoing != expected[0] or urlsplit(url).path != expected[1]):
                raise DeliveryNotStarted(_PATH, reason="operation")
            body = getattr(request, "body", None)
            if isinstance(body, str):
                body = body.encode("utf-8")
            headers = {
                str(key): str(value) for key, value in getattr(request, "headers", {}).items()
            }
            outbound = OutboundRequest(
                method=outgoing, url=url, headers=headers,
                body=body if isinstance(body, bytes) else None, timeout_s=_TIMEOUT_S,
                follow_checked_redirects=False, delivers_nothing=delivers_nothing,
            )
            holder.handed = True
            answer = bridge.run(http.request(ctx, outbound))  # type: ignore[attr-defined]
            response = requests.Response()
            response.status_code = int(getattr(answer, "status", 0))
            response.headers = CaseInsensitiveDict({
                str(key): str(value) for key, value in getattr(answer, "headers", {}).items()
            })
            response.url = url
            response.request = request  # type: ignore[assignment]
            raw = getattr(answer, "body", b"")
            response._content = raw if isinstance(raw, bytes) else b""
            response.encoding = "utf-8"
            response.reason = "OK"
            return response

        def close(self) -> None:
            return None

    session = client.session  # type: ignore[attr-defined]
    session.trust_env = False
    session.max_redirects = 0
    adapter = _Pinned()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.hooks.setdefault("response", []).append(holder.hook)


def _open_xdk_client(http: object, ctx: Context, *, access_token: str, delivers_nothing: bool) -> object:
    """The one place an ``xdk.Client`` is made.

    ``max_retries`` is 0, a timeout is set, and KazSocial's transport is mounted
    on the session. Called on the event loop. The caller uses the client for
    one call in a worker thread and then closes the session.
    """
    try:
        from xdk import Client
    except ImportError:
        raise DeliveryNotStarted(_NO_SDK, reason="sdk") from None
    loop = asyncio.get_running_loop()
    holder = _Holder()
    bridge = _Bridge(loop, contextvars.copy_context())
    client = Client(base_url=_BASE, access_token=access_token or None, timeout=_TIMEOUT_S, max_retries=0)
    _mount(client, bridge, http, ctx, holder, _EXPECTED.get(), delivers_nothing=delivers_nothing)
    client._kazsocial_holder = holder  # type: ignore[attr-defined]
    return client


def _hit_from(exc: BaseException, holder: _Holder) -> _Hit:
    import requests

    try:
        from xdk.client import ApiError
    except Exception:
        ApiError = ()  # type: ignore[assignment,misc]
    if isinstance(exc, DeliveryNotStarted):
        return _Hit("not_sent", stopped=exc.safe_message, stopped_reason=exc.reason or "not_sent")
    if isinstance(exc, RefusedBeforeEffect):
        return _Hit("guard", payload={"message": exc.safe_message, "reason": exc.reason,
                                      "not_before": exc.not_before})
    if isinstance(exc, DeliveryUnknown):
        return _Hit("unknown", holder.status or 0, {}, None, holder.headers)
    if isinstance(exc, requests.exceptions.TooManyRedirects):
        return _Hit("redirect", holder.status or 302, {}, None, holder.headers)
    status = holder.status or _num(getattr(exc, "status_code", None)) or 0
    if isinstance(exc, (ApiError, requests.HTTPError)) or status:
        return _Hit("http", status, _payload_of(exc), None, holder.headers)
    if holder.handed:
        return _Hit("unknown", status, {}, None, holder.headers)
    return _Hit("not_sent", stopped=_STOPPED, stopped_reason="not_sent")


def _create_body(post: XPostRequest, reply_to: XPostRef | None) -> object:
    import xdk.schemas as schemas

    target = reply_to or post.reply_to
    reply = None
    if target:
        excluded = [str(item) for item in post.exclude_reply_users]
        reply = schemas.CreatePostsReply(
            in_reply_to_tweet_id=str(target), exclude_reply_user_ids=excluded or None,
        )
    media = None
    if post.media:
        tagged = [str(item) for item in post.tagged_users]
        media = schemas.CreatePostsMedia(media_ids=[str(item) for item in post.media],
                                          tagged_user_ids=tagged or None)
    poll = None
    if post.poll is not None:
        poll = schemas.CreatePostsPoll(
            options=list(post.poll.options), duration_minutes=post.poll.duration_minutes,
        )
    geo = schemas.CreatePostsGeo(place_id=post.place_id) if post.place_id else None
    return schemas.CreatePostsRequest(
        text=post.text or None, reply=reply,
        quote_tweet_id=str(post.quote_of) if post.quote_of else None, media=media, poll=poll,
        reply_settings=post.reply_settings.value if post.reply_settings else None,
        community_id=str(post.community) if post.community else None,
        share_with_followers=True if post.share_with_followers else None,
        for_super_followers_only=True if post.for_super_followers_only else None, geo=geo,
        card_uri=post.card_uri, direct_message_deep_link=post.direct_message_deep_link,
        made_with_ai=True if post.made_with_ai else None,
        paid_partnership=True if post.paid_partnership else None, nullcast=True if post.nullcast else None,
    )


def _dm_body(message: XDmMessage) -> object:
    import xdk.schemas as schemas

    attachments = None
    if message.media:
        attachments = [
            schemas.CreateDirectMessagesByParticipantIdAttachments(media_id=str(item))
            for item in message.media
        ]
    return schemas.CreateDirectMessagesByParticipantIdRequest(
        text=message.text or None, attachments=attachments,
    )


def _refused_text(status: int) -> str:
    return f"X refused this ({status}). رفض X هذا ({status})."


def _asked(fields: XFieldSet | None) -> bool:
    if fields is None:
        return False
    return bool(
        fields.post_fields or fields.user_fields or fields.media_fields or fields.poll_fields
        or fields.place_fields or fields.expansions or fields.list_fields or fields.space_fields
    )


def _chosen(fields: XFieldSet | None, default: XFieldSet) -> XFieldSet:
    """The caller's set when it names anything, otherwise the record's own defaults."""
    return fields if fields is not None and _asked(fields) else default


def _pairs(source: XFieldSet) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, values in (
        ("post_fields", source.post_fields), ("user_fields", source.user_fields),
        ("media_fields", source.media_fields), ("poll_fields", source.poll_fields),
        ("place_fields", source.place_fields), ("expansions", source.expansions),
    ):
        if values:
            out[name] = list(values)
    return out


_POST_DEFAULT = XFieldSet(
    post_fields=_POST_FIELDS, user_fields=_POST_USER_FIELDS, expansions=_POST_EXPANSIONS,
)
_USER_DEFAULT = XFieldSet(user_fields=_USER_FIELDS)


def _post_kwargs(fields: XFieldSet | None) -> dict[str, list[str]]:
    return _pairs(_chosen(fields, _POST_DEFAULT))


def _user_kwargs(fields: XFieldSet | None) -> dict[str, list[str]]:
    return _pairs(_chosen(fields, _USER_DEFAULT))


def _fields(opts: XReadOptions | None) -> dict[str, object]:
    out: dict[str, object] = {}
    if opts is not None:
        if opts.max_results is not None:
            out["max_results"] = opts.max_results
        if opts.page_token is not None:
            out["pagination_token"] = opts.page_token
        if opts.since_id:
            out["since_id"] = str(opts.since_id)
        if opts.until_id:
            out["until_id"] = str(opts.until_id)
        if opts.start_time is not None:
            out["start_time"] = _when(opts.start_time)
        if opts.end_time is not None:
            out["end_time"] = _when(opts.end_time)
    out.update(_post_kwargs(None if opts is None else opts.fields))
    return out


def _dm_kwargs(opts: XReadOptions | None) -> dict[str, object]:
    """Direct-message events have no since/until window. A page token is sent as it is."""
    out: dict[str, object] = {
        "dm_event_fields": list(_DM_FIELDS),
        "expansions": list(_DM_EXPANSIONS),
        "user_fields": list(_POST_USER_FIELDS),
    }
    if opts is None:
        return out
    if opts.max_results is not None:
        out["max_results"] = opts.max_results
    if opts.page_token is not None:
        out["pagination_token"] = opts.page_token
    fields = opts.fields
    if _asked(fields):
        assert fields is not None
        if fields.expansions:
            out["expansions"] = list(fields.expansions)
        if fields.user_fields:
            out["user_fields"] = list(fields.user_fields)
        if fields.post_fields:
            out["post_fields"] = list(fields.post_fields)
        if fields.media_fields:
            out["media_fields"] = list(fields.media_fields)
    return out


class XdkApiClient(Adapter, XApiPort):
    """X API v2 through X's official Python SDK (``xdk``).

    The named methods run. The class option stays a stub until every method
    does, and the rest raise NotWired. ``xdk`` is imported inside the call,
    and only in this adapter package. One client is built per call, with
    ``max_retries=0``, and it is not kept. SDK calls run on this adapter's
    own pool, which :meth:`close` shuts.
    """

    option_id = "x.api.client.xdk"

    def __init__(
        self, config: Mapping[str, object] | None = None, *, registries: object | None = None,
    ) -> None:
        super().__init__(config, registries=registries)
        self._workers = ThreadPoolExecutor(max_workers=_SDK_WORKERS, thread_name_prefix="kazsocial-xdk")
        self._closed = False
        weakref.finalize(self, self._workers.shutdown, wait=False)

    def close(self) -> None:
        """Stop the SDK pool. A later call is not sent."""
        self._closed = True
        self._workers.shutdown(wait=False)

    def xdk_client(self, ctx: Context, *, access_token: str = "", delivers_nothing: bool = False) -> object:
        """A new ``xdk.Client`` for one call. Sign-in is given this callable.

        ``max_retries`` is 0, the timeout is set, and KazSocial's transport is
        on the session. ``delivers_nothing`` is for a token or a revoke, which
        posts and changes nothing a person sees.
        """
        if self._closed:
            raise DeliveryNotStarted(_CLOSED, reason="closed")
        if self.config.get("http") is None:
            self._not_wired()
        return _open_xdk_client(
            self.config["http"], ctx, access_token=access_token, delivers_nothing=delivers_nothing,
        )

    def _ready(self) -> None:
        """NotWired when the pinned client or the vault is missing."""
        if self.config.get("http") is None or self.config.get("secrets") is None:
            self._not_wired()

    async def _secret_ref(self, ctx: Context, account_id: XAccountId, kind: XAuthKind) -> object | None:
        accounts = self.config.get("accounts")
        if accounts is not None:
            try:
                record = await accounts.current_token(ctx, account_id, kind)  # type: ignore[attr-defined]
            except NotWired:
                record = None
            if record is not None and getattr(record, "revoked_at", None) is None:
                ref = getattr(record, "access_ref", None)
                if ref:
                    return ref
        database = self.config.get("database")
        if database is None:
            return None
        if kind is XAuthKind.APP:
            sql = (
                "select a.bearer_token_ref_id from x_account_details as d "
                "join x_apps as a on a.id = d.x_app_id and a.tenant_id = d.tenant_id "
                "where d.id = %s and a.bearer_token_ref_id is not null"
            )
            params: tuple[object, ...] = (account_id,)
        else:
            column = _TOKEN_KIND.get(kind)
            if column is None:
                return None
            sql = (
                "select secret_ref_id from x_tokens "
                "where x_account_id = %s and kind = %s and revoked_at is null"
            )
            params = (account_id, column)

        async def work(session: object) -> object:
            return await session.fetch_value(sql, params)  # type: ignore[attr-defined]

        try:
            return await database.read(ctx, work)  # type: ignore[attr-defined]
        except DeliveryNotStarted:
            raise
        except Exception:
            raise DeliveryNotStarted(_NO_TOKEN, reason="no_token") from None

    async def _token(self, ctx: Context, account_id: XAccountId, auth: XAuthKind | None) -> str:
        kind = auth if auth is not None else XAuthKind.OAUTH2_USER
        ref = await self._secret_ref(ctx, account_id, kind)
        if ref is None:
            raise DeliveryNotStarted(_NO_TOKEN, reason="no_token")
        if isinstance(ref, SecretRef):
            parsed = ref
        elif isinstance(ref, str):
            parsed = parse_secret_uri(ref)
        else:
            parsed = SecretRef(SecretRefId(ref))  # type: ignore[arg-type]
        try:
            secret = await self.config["secrets"].resolve(ctx, parsed)  # type: ignore[attr-defined]
            text = secret.reveal()
        except DeliveryNotStarted:
            raise
        except Exception:
            raise DeliveryNotStarted(_NO_TOKEN, reason="no_token") from None
        if not isinstance(text, str) or not text.strip():
            raise DeliveryNotStarted(_NO_TOKEN, reason="no_token")
        return text

    async def _app_id(self, ctx: Context, account_id: XAccountId):
        accounts = self.config.get("accounts")
        getter = None if accounts is None else getattr(accounts, "get_account", None)
        if getter is None:
            return None
        try:
            found = await getter(ctx, account_id)
        except NotWired:
            return None
        return None if found is None else getattr(found, "x_app_id", None)

    async def _before_limit(self, ctx: Context, account_id: XAccountId, operation_id: str):
        """Ask the limiter before the request leaves. None: there is no limiter."""
        limiter = self.config.get("rate_limit")
        if limiter is None:
            return None
        app_id = await self._app_id(ctx, account_id)
        if app_id is None:
            raise RefusedBeforeEffect(_LIMITED, reason="rate_limited")
        key = XRateLimitKey(app_id, operation_id, account_id)
        backoff = await limiter.before_call(ctx, key)
        if getattr(backoff, "refuse", False) or getattr(backoff, "wait_seconds", 0) > 0:
            raise RefusedBeforeEffect(_LIMITED, reason="rate_limited")
        return key

    async def _after_limit(self, ctx: Context, key: object, hit: _Hit | None) -> None:
        """Tell the limiter the answer, including when the call failed."""
        limiter = self.config.get("rate_limit")
        if limiter is None or key is None:
            return
        status = 0 if hit is None else hit.status
        headers = {} if hit is None else hit.headers
        try:
            await limiter.observe(ctx, key, status, headers)
        except Exception:
            return

    async def _invoke(
        self, ctx: Context, account_id: XAccountId, operation_id: str, path: Mapping[str, object] | None,
        auth: XAuthKind | None, work: object, *, write: bool,
    ) -> _Hit:
        self._ready()
        if self._closed:
            raise DeliveryNotStarted(_CLOSED, reason="closed")
        key = await self._before_limit(ctx, account_id, operation_id)
        hit: _Hit | None = None
        try:
            hit = await self._call_sdk(ctx, account_id, operation_id, path, auth, work, write=write)
            return hit
        finally:
            await self._after_limit(ctx, key, hit)

    async def _call_sdk(
        self, ctx: Context, account_id: XAccountId, operation_id: str, path: Mapping[str, object] | None,
        auth: XAuthKind | None, work: object, *, write: bool,
    ) -> _Hit:
        self._ready()
        if self._closed:
            raise DeliveryNotStarted(_CLOSED, reason="closed")
        method, concrete, _query_rest = _expect(operation_id, path)
        del _query_rest
        token = await self._token(ctx, account_id, auth)
        loop = asyncio.get_running_loop()
        marker = _EXPECTED.set((method, concrete))
        try:
            client = self.xdk_client(ctx, access_token=token)
            if auth is XAuthKind.APP:
                # XDK signs an app-only operation with this one and no other.
                client.bearer_token = token  # type: ignore[attr-defined]
        finally:
            _EXPECTED.reset(marker)
            token = ""
        holder = client._kazsocial_holder  # type: ignore[attr-defined]

        def thread() -> _Hit:
            try:
                try:
                    model = work(client)  # type: ignore[operator]
                except Exception as exc:
                    return _hit_from(exc, holder)
                payload = _plain(model) if not isinstance(model, Mapping) else dict(model)
                if isinstance(model, Mapping) and "data" in model:
                    payload = model  # type: ignore[assignment]
                return _Hit("ok", holder.status or 200, payload if isinstance(payload, dict) else {},
                            model, holder.headers)
            except Exception as exc:
                return _hit_from(exc, holder)
            finally:
                client._access_token = None
                client.bearer_token = None
                try:
                    client.session.close()
                except Exception:
                    pass

        future = loop.run_in_executor(self._workers, contextvars.copy_context().run, thread)
        wrapped = asyncio.wrap_future(future)
        try:
            return await wrapped
        except asyncio.CancelledError:
            if not write:
                raise
            # A cancel is not proof the write never left. Wait for the
            # thread, and do not report "not sent" from that wait.
            _clear_cancel()
            try:
                hit = await wrapped
            except (asyncio.CancelledError, DeliveryNotStarted, RefusedBeforeEffect):
                raise asyncio.CancelledError()
            if hit.kind in {"not_sent", "guard"}:
                raise asyncio.CancelledError()
            return hit

    def _stopped(self, hit: _Hit) -> None:
        raise DeliveryNotStarted(hit.stopped or _STOPPED, reason=hit.stopped_reason or "not_sent")

    def _raise_read(self, hit: _Hit, *, missing_is_none: bool) -> object | None:
        if hit.kind == "not_sent":
            self._stopped(hit)
        if hit.kind == "guard":
            when = hit.payload.get("not_before")
            raise RefusedBeforeEffect(
                str(hit.payload.get("message") or _FORBIDDEN),
                reason=str(hit.payload.get("reason") or "could_not_tell"),
                not_before=when if isinstance(when, datetime) else None,
            )
        if hit.kind in {"unknown", "redirect"} or hit.status >= 500 or hit.status == 0:
            raise RefusedBeforeEffect(_UNAVAILABLE, reason="unavailable")
        if hit.status == 401:
            raise CredentialsRefused(_SIGNED_OUT)
        if hit.status == 429:
            raise RefusedBeforeEffect(_LIMITED, reason="rate_limited", not_before=_not_before(hit.headers))
        if hit.status == 403:
            raise RefusedBeforeEffect(_FORBIDDEN, reason="forbidden")
        if missing_is_none and (hit.status == 404 or _NOT_FOUND in _types(hit.payload)):
            return None
        if 400 <= hit.status < 500:
            raise RefusedBeforeEffect(_UNAVAILABLE, reason="unavailable")
        return hit.model

    def _effect(self, hit: _Hit, effect_id: EffectId, *, reply: bool = False, deleted_id: str | None = None,
                ) -> EffectResult:
        if hit.kind == "not_sent":
            self._stopped(hit)
        if hit.kind == "guard":
            when = hit.payload.get("not_before")
            raise RefusedBeforeEffect(
                str(hit.payload.get("message") or _FORBIDDEN),
                reason=str(hit.payload.get("reason") or "could_not_tell"),
                not_before=when if isinstance(when, datetime) else None,
            )
        if hit.status == 401:
            raise CredentialsRefused(_SIGNED_OUT)
        if reply and _NOT_FOUND in _types(hit.payload):
            raise ContentGone(_GONE)
        if hit.kind in {"unknown", "redirect"} or hit.status >= 500 or hit.status == 0:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_UNKNOWN)
        if deleted_id is not None and 200 <= hit.status < 300:
            deleted = _data_of(hit.model)
            if isinstance(deleted, Mapping):
                flag = deleted.get("deleted")
            else:
                flag = getattr(deleted, "deleted", None)
            if flag is True:
                return EffectResult(Outcome.DONE, effect_id, deleted_id)
            if flag is False:
                return EffectResult(Outcome.REFUSED, effect_id, detail=_refused_text(hit.status))
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_UNKNOWN)
        if 200 <= hit.status < 300:
            data = _data_of(hit.model if hit.model is not None else hit.payload)
            found = _text_attr(data, "id") or _text_attr(data, "dm_event_id")
            if found:
                return EffectResult(Outcome.DONE, effect_id, found)
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_UNKNOWN)
        if 400 <= hit.status < 500:
            return EffectResult(Outcome.REFUSED, effect_id, detail=_refused_text(hit.status))
        return EffectResult(Outcome.UNKNOWN, effect_id, detail=_UNKNOWN)

    # -- XApiPort ----------------------------------------------------------

    async def call(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, body: Mapping[str, object] | None = None,
        *, auth: XAuthKind | None = None, effect_id: EffectId | None = None,
    ) -> XApiResponse:
        self._ready()
        method, path, query = _expect(operation_id, params)
        sent = dict(body) if body else None

        def work(client: object) -> dict[str, object]:
            headers: dict[str, str] = {}
            access = getattr(client, "access_token", None)
            if access:
                headers["Authorization"] = f"Bearer {access}"
            if sent is not None:
                headers["Content-Type"] = "application/json"
            if effect_id is not None and method == "POST":
                headers["Idempotency-Key"] = str(effect_id)
            response = client.session.request(  # type: ignore[attr-defined]
                method, _BASE + path, params=query or None, json=sent, headers=headers, timeout=_TIMEOUT_S,
            )
            try:
                parsed = response.json()
            except Exception:
                parsed = {}
            return parsed if isinstance(parsed, dict) else {}

        hit = await self._invoke(
            ctx, account_id, operation_id, params, auth, work,
            write=method not in {"GET", "HEAD", "OPTIONS"},
        )
        if hit.kind == "not_sent":
            self._stopped(hit)
        if hit.kind == "guard":
            when = hit.payload.get("not_before")
            raise RefusedBeforeEffect(
                str(hit.payload.get("message") or _FORBIDDEN),
                reason=str(hit.payload.get("reason") or "could_not_tell"),
                not_before=when if isinstance(when, datetime) else None,
            )
        if hit.kind == "unknown":
            raise DeliveryUnknown(_UNKNOWN)
        if hit.status == 401:
            raise CredentialsRefused(_SIGNED_OUT)
        payload = hit.payload if hit.payload else {}
        if hit.model is not None and isinstance(hit.model, Mapping) and not payload:
            payload = dict(hit.model)
        errors = payload.get("errors") if isinstance(payload, Mapping) else ()
        includes = payload.get("includes") if isinstance(payload, Mapping) else {}
        meta = payload.get("meta") if isinstance(payload, Mapping) else {}
        return XApiResponse(
            status=hit.status, data=payload.get("data") if isinstance(payload, Mapping) else None,
            includes=dict(includes) if isinstance(includes, Mapping) else {},
            errors=(
                tuple(item for item in errors if isinstance(item, Mapping))
                if isinstance(errors, list) else ()
            ),
            meta=dict(meta) if isinstance(meta, Mapping) else {},
            rate_limit=_limits(operation_id, hit.headers),
            transaction_id=hit.headers.get("x-transaction-id", ""),
        )

    async def call_pages(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, *, max_pages: int = 1,
        auth: XAuthKind | None = None,
    ) -> tuple[XApiResponse, ...]:
        self._not_wired()

    async def download(
        self, ctx: Context, account_id: XAccountId, operation_id: str, params: Mapping[str, object],
    ) -> bytes:
        self._not_wired()

    async def developer_account(self, ctx: Context, account_id: XAccountId) -> XDeveloperAccount:
        self._not_wired()

    @tenantless
    async def openapi_spec(self) -> Mapping[str, object]:
        self._not_wired()

    async def create_post(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._ready()

        def work(client: object) -> object:
            return client.posts.create(  # type: ignore[attr-defined]
                _create_body(post, None), idempotency_key=str(effect_id),
            )

        hit = await self._invoke(ctx, account_id, "createPosts", None, None, work, write=True)
        return self._effect(hit, effect_id)

    async def reply_to_post(
        self, ctx: Context, account_id: XAccountId, in_reply_to: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._ready()

        def work(client: object) -> object:
            return client.posts.create(  # type: ignore[attr-defined]
                _create_body(post, in_reply_to), idempotency_key=str(effect_id),
            )

        hit = await self._invoke(ctx, account_id, "createPosts", None, None, work, write=True)
        return self._effect(hit, effect_id, reply=True)

    async def quote_post(
        self, ctx: Context, account_id: XAccountId, quoted: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_poll(
        self, ctx: Context, account_id: XAccountId, text: str, poll: XPollSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def edit_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._ready()

        def work(client: object) -> object:
            return client.posts.delete(str(post_ref))  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "deletePosts", {"id": str(post_ref)}, None, work, write=True,
        )
        return self._effect(hit, effect_id, deleted_id=str(post_ref))

    async def get_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, fields: XFieldSet | None = None,
    ) -> XPost | None:
        self._ready()
        kwargs = _post_kwargs(fields)

        def work(client: object) -> object:
            return client.posts.get_by_id(str(post_ref), **kwargs)  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "getPostsById", {"id": str(post_ref)}, None, work, write=False,
        )
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return None
        return _post(_data_of(model))

    async def get_posts(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XPost, ...]:
        self._ready()
        if not refs:
            return ()
        if len(refs) > 100:
            raise DeliveryNotStarted(_OPERATION, reason="operation")
        kwargs = _post_kwargs(fields)

        def work(client: object) -> object:
            return client.posts.get_by_ids(  # type: ignore[attr-defined]
                [str(item) for item in refs], **kwargs,
            )

        hit = await self._invoke(ctx, account_id, "getPostsByIds", None, None, work, write=False)
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return ()
        data = _data_of(model) or ()
        return tuple(item for item in (_post(one) for one in data) if item is not None)

    async def get_poll(self, ctx: Context, account_id: XAccountId, post_ref: XPostRef) -> XPollInfo | None:
        self._not_wired()

    async def hide_reply(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, hidden: bool, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def undo_repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def like(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unlike(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bookmarks(
        self, ctx: Context, account_id: XAccountId, *, folder: XBookmarkFolderRef | None = None,
        opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def bookmark_folders(self, ctx: Context, account_id: XAccountId) -> tuple[XBookmarkFolder, ...]:
        self._not_wired()

    async def create_bookmark_folder(
        self, ctx: Context, account_id: XAccountId, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def liking_users(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def reposted_by(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def quotes_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def reposts_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def reposts_of_me(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def user_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def mentions(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._ready()
        kwargs = _fields(opts)

        def work(client: object) -> object:
            return _one(client.users.get_mentions(str(user), **kwargs))  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "getUsersMentions", {"id": str(user)}, None, work, write=False,
        )
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return XPage()
        data = _data_of(model) or ()
        items = tuple(item for item in (_post(one) for one in data) if item is not None)
        return _page(items, model)

    async def home_timeline(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def liked_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def search_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def search_all(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def count_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.HOUR, opts: XReadOptions | None = None,
    ) -> XCounts:
        self._not_wired()

    async def count_all(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.DAY, opts: XReadOptions | None = None,
    ) -> XCounts:
        self._not_wired()

    async def post_analytics(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef], *,
        start: datetime, end: datetime, granularity: XCountGranularity = XCountGranularity.DAY,
    ) -> tuple[XPostAnalytics, ...]:
        self._not_wired()

    async def native_drafts(self, ctx: Context, account_id: XAccountId) -> tuple[XNativeDraft, ...]:
        self._not_wired()

    async def create_native_draft(
        self, ctx: Context, account_id: XAccountId, text: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_native_draft(
        self, ctx: Context, account_id: XAccountId, draft: XNativeDraftRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_article_draft(
        self, ctx: Context, account_id: XAccountId, article: XArticleRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def publish_article(
        self, ctx: Context, account_id: XAccountId, article: XArticleRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def upload_media(
        self, ctx: Context, account_id: XAccountId, data: bytes, *, media_type: str,
        category: XMediaCategory,
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_init(
        self, ctx: Context, account_id: XAccountId, *, total_bytes: int, media_type: str,
        category: XMediaCategory, additional_owners: Sequence[XUserRef] = (),
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        self._not_wired()

    async def media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def media_upload_status(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def set_alt_text(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, alt_text: str,
    ) -> None:
        self._not_wired()

    async def set_media_metadata(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, metadata: XMediaMetadata,
    ) -> None:
        self._not_wired()

    async def add_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, subtitles: XMediaRef,
        language: str, display_name: str = "",
    ) -> None:
        self._not_wired()

    async def remove_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, language: str,
    ) -> None:
        self._not_wired()

    async def get_media(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey],
    ) -> tuple[XMediaInfo, ...]:
        self._not_wired()

    async def media_analytics(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey], *,
        start: datetime, end: datetime,
    ) -> tuple[Mapping[str, object], ...]:
        self._not_wired()

    async def add_to_media_library(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_from_media_library(
        self, ctx: Context, account_id: XAccountId, key: XMediaKey, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_media_upload_init(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        total_bytes: int, media_type: str,
    ) -> XUploadSession:
        self._not_wired()

    async def chat_media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        self._not_wired()

    async def chat_media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        self._not_wired()

    async def chat_media_download(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, media_hash_key: str,
    ) -> bytes:
        self._not_wired()

    async def dm_media_download(
        self, ctx: Context, account_id: XAccountId, dm_event: XDmEventRef, media: XMediaRef,
        resource: str,
    ) -> bytes:
        self._not_wired()

    async def me(self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None) -> XUser:
        self._ready()
        kwargs = _user_kwargs(fields)

        def work(client: object) -> object:
            return client.users.get_me(**kwargs)  # type: ignore[attr-defined]

        hit = await self._invoke(ctx, account_id, "getUsersMe", None, None, work, write=False)
        model = self._raise_read(hit, missing_is_none=False)
        found = _user(_data_of(model))
        if found is None:
            raise RefusedBeforeEffect(_UNAVAILABLE, reason="unavailable")
        return found

    async def get_user(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        self._ready()
        kwargs = _user_kwargs(fields)

        def work(client: object) -> object:
            return client.users.get_by_id(str(user), **kwargs)  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "getUsersById", {"id": str(user)}, None, work, write=False,
        )
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return None
        return _user(_data_of(model))

    async def get_users(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XUserRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        self._not_wired()

    async def get_user_by_username(
        self, ctx: Context, account_id: XAccountId, username: str, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        self._ready()
        if not username.strip():
            return None
        kwargs = _user_kwargs(fields)

        def work(client: object) -> object:
            return client.users.get_by_username(username, **kwargs)  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "getUsersByUsername", {"username": username}, None, work, write=False,
        )
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return None
        return _user(_data_of(model))

    async def get_users_by_usernames(
        self, ctx: Context, account_id: XAccountId, usernames: Sequence[str],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        self._not_wired()

    async def search_users(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def followers(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def following(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def follow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unfollow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def muted(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def mute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unmute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def blocked(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def block(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unblock(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def block_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unblock_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def affiliates(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def create_list(
        self, ctx: Context, account_id: XAccountId, spec: XListSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def update_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, spec: XListSpec,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def get_list(self, ctx: Context, account_id: XAccountId, list_ref: XListRef) -> XListInfo | None:
        self._not_wired()

    async def list_members(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def add_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def list_followers(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def list_posts(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def owned_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def followed_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def list_memberships(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        self._not_wired()

    async def pinned_lists(self, ctx: Context, account_id: XAccountId) -> tuple[XListInfo, ...]:
        self._not_wired()

    async def follow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unfollow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def pin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def unpin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def dm_events(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._ready()
        kwargs = _dm_kwargs(opts)

        def work(client: object) -> object:
            return _one(client.direct_messages.get_events(**kwargs))  # type: ignore[attr-defined]

        hit = await self._invoke(ctx, account_id, "getDirectMessagesEvents", None, None, work, write=False)
        model = self._raise_read(hit, missing_is_none=True)
        if model is None:
            return XPage()
        data = _data_of(model) or ()
        items = tuple(item for item in (_event(one) for one in data) if item is not None)
        return _page(items, model)

    async def dm_events_with(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._not_wired()

    async def dm_conversation_events(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        self._not_wired()

    async def dm_event(self, ctx: Context, account_id: XAccountId, event: XDmEventRef) -> XDmEvent | None:
        self._not_wired()

    async def send_dm(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, message: XDmMessage,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._ready()

        def work(client: object) -> object:
            return client.direct_messages.create_by_participant_id(  # type: ignore[attr-defined]
                str(participant), _dm_body(message),
            )

        hit = await self._invoke(
            ctx, account_id, "createDirectMessagesByParticipantId",
            {"participant_id": str(participant)}, None, work, write=True,
        )
        return self._effect(hit, effect_id)

    async def send_dm_to_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef,
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_dm_group(
        self, ctx: Context, account_id: XAccountId, participants: Sequence[XUserRef],
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_dm(
        self, ctx: Context, account_id: XAccountId, event: XDmEventRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_conversations(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        self._not_wired()

    async def chat_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> XChatConversationInfo | None:
        self._not_wired()

    async def chat_events(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XChatEvent]:
        self._not_wired()

    async def send_chat_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        encrypted: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def delete_chat_messages(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        messages: Sequence[XChatMessageRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def create_chat_group(
        self, ctx: Context, account_id: XAccountId, members: Sequence[XUserRef], title: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def add_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def remove_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def mark_chat_read(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def mark_chat_unread(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def send_typing_indicator(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()

    async def mute_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, muted: bool,
    ) -> None:
        self._not_wired()

    async def archive_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, archived: bool,
    ) -> None:
        self._not_wired()

    async def chat_message_requests(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        self._not_wired()

    async def accept_chat_message_request(
        self, ctx: Context, account_id: XAccountId, request: XChatRequestRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_settings(self, ctx: Context, account_id: XAccountId) -> Mapping[str, object]:
        self._not_wired()

    async def update_chat_settings(
        self, ctx: Context, account_id: XAccountId, settings: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def add_chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        keys: Mapping[str, object],
    ) -> None:
        self._not_wired()

    async def user_public_keys(
        self, ctx: Context, account_id: XAccountId, users: Sequence[XUserRef],
    ) -> Mapping[XUserRef, tuple[str, ...]]:
        self._not_wired()

    async def add_user_public_key(self, ctx: Context, account_id: XAccountId, public_key: str) -> None:
        self._not_wired()

    async def get_space(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XSpaceInfo | None:
        self._not_wired()

    async def get_spaces(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XSpaceRef],
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def spaces_by_creators(
        self, ctx: Context, account_id: XAccountId, creators: Sequence[XUserRef],
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def search_spaces(
        self, ctx: Context, account_id: XAccountId, query: str, *, state: str = "all",
    ) -> tuple[XSpaceInfo, ...]:
        self._not_wired()

    async def space_posts(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def space_buyers(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        self._not_wired()

    async def get_community(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef,
    ) -> XCommunityInfo | None:
        self._not_wired()

    async def search_communities(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XCommunityInfo]:
        self._not_wired()

    async def create_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def evaluate_note(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, text: str,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def notes_written(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XNoteInfo]:
        self._not_wired()

    async def posts_eligible_for_notes(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        self._not_wired()

    async def delete_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def trends(self, ctx: Context, account_id: XAccountId, woeid: XWoeid) -> tuple[XTrend, ...]:
        self._not_wired()

    async def trend_locations(self, ctx: Context, account_id: XAccountId) -> tuple[XTrendLocation, ...]:
        self._not_wired()

    async def personalized_trends(self, ctx: Context, account_id: XAccountId) -> tuple[XTrend, ...]:
        self._not_wired()

    async def search_news(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XNewsStory]:
        self._not_wired()

    async def get_news(self, ctx: Context, account_id: XAccountId, story: XNewsRef) -> XNewsStory | None:
        self._not_wired()

    async def usage(self, ctx: Context, account_id: XAccountId, *, days: int = 30) -> XUsage:
        self._ready()

        def work(client: object) -> object:
            return client.usage.get(days=days)  # type: ignore[attr-defined]

        hit = await self._invoke(
            ctx, account_id, "getUsage", None, XAuthKind.APP, work, write=False,
        )
        model = self._raise_read(hit, missing_is_none=False)
        if model is None or _data_of(model) is None:
            raise RefusedBeforeEffect(_UNAVAILABLE, reason="unavailable")
        return _usage(model)

    async def usage_credits(self, ctx: Context, account_id: XAccountId) -> XUsageCredits:
        self._not_wired()

    async def broadcasts(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XBroadcastInfo]:
        self._not_wired()

    async def schedule_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def go_live(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def end_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def send_broadcast_chat(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, text: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def mute_broadcast_chat_user(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, user: XUserRef,
        *, duration: timedelta | None = None, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def bots(self, ctx: Context, account_id: XAccountId) -> tuple[XBotInfo, ...]:
        self._not_wired()

    async def create_bot(
        self, ctx: Context, account_id: XAccountId, handle: str, display_name: str, *,
        org_only: bool = False, effect_id: EffectId,
    ) -> XTokenGrant:
        self._not_wired()

    async def rotate_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> XTokenGrant:
        self._not_wired()

    async def revoke_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> None:
        self._not_wired()

    async def delete_bot(
        self, ctx: Context, account_id: XAccountId, bot: XBotRef, *, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()
