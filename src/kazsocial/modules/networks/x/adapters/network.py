"""X as a network. The class implements conversations' NetworkPort and,
for a reply or a quote, ``AnsweredWordsPort``.

Reads and sends go through ``XApiPort``. The class option is wired.
``fetch_new`` has its own option, and that option is wired because the
method works.

``ports.py`` of this module holds only what X alone has. The floors are
``kinds.FLOORS``. ``floors`` returns them.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, DeliveryNotStarted, DeliveryUnknown, KazSocialError, NotWired, PolicyRefused,
    QuotaExceeded, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    DeletionKind,
    FetchResult,
    FloorVerdict,
    NetworkCapabilities,
    NetworkDeletion,
    NetworkFloor,
    AnsweredText,
    AnsweredWordsPort,
    NetworkId,
    NetworkPort,
    OutgoingContent,
    PersonProfile,
    ProposedAction,
    ReceivedInteraction,
    ReplyWindow,
    Visibility,
    is_opt_out,
)
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAuthCallback, XDmMessage, XPage, XPostRef, XPostRequest, XPublicationKind,
    XReadOptions, XUserRef, end_activity_subscriptions,
)
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.storage.ports import could_not_tell
from kazsocial.modules.networks.x.adapters.webhooks import EVENT_EFFECTS

#: X's standard post, in weighted characters. Premium is longer; this module
#: does not guess a plan. ``text_length`` counts in these units, so
#: ``max_text_length`` can be 280 again.
_WEIGHTED_MAX = 280
_URL_WEIGHT = 23
_URL = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
_WWW = re.compile(r"(?<![\w./])www\.[^\s<>]+", re.IGNORECASE)
_TRAIL = ".,;:!?"

_NO_PERMIT = "The permit does not cover this. التصريح لا يغطي هذا."
_NO_EFFECT = "The send has no effect id. الإرسال بلا معرّف إجراء."
_NOT_CONNECTED = "This account is not connected. هذا الحساب غير متصل."
_TOO_LONG = (
    "The post is longer than X's weighted count. المنشور أطول من العدّ المرجّح لدى X."
)
_QUOTA_FULL = "No post is left in the ledger. لم تبقَ منشورات في السجل."
_CANNOT = "It cannot be proved from our posts. لا يُثبَت من منشوراتنا."

_DRAFT_SQL = "select text, reply_to from kazsocial_draft_of_effect(%s, %s, %s, %s)"
_STORED_POSTS = (
    "select x_post_id from x_posts "
    "where tenant_id = %s and x_account_id = %s and deleted_on_x_at is null "
    "order by x_post_id"
)
_NOT_FOUND = "resource-not-found"
_READ_BOUND = 100
_UNKNOWN_CLOSE = (
    "X did not say whether the account was closed there. "
    "لم يقل X ما إذا أُغلق الحساب هناك."
)


def _weight_one(cp: int) -> bool:
    """twitter-text v3: these code points weigh 1. Everything else weighs 2."""
    return cp <= 4351 or 8192 <= cp <= 8205 or 8208 <= cp <= 8223 or 8242 <= cp <= 8247


def _emoji_base(cp: int) -> bool:
    return (
        0x231A <= cp <= 0x231B or 0x23E9 <= cp <= 0x23F3 or 0x23F8 <= cp <= 0x23FA
        or cp == 0x24C2 or 0x25AA <= cp <= 0x25AB or cp in {0x25B6, 0x25C0}
        or 0x25FB <= cp <= 0x25FE or 0x2600 <= cp <= 0x27BF or 0x2934 <= cp <= 0x2935
        or 0x2B05 <= cp <= 0x2B07 or 0x2B1B <= cp <= 0x2B1C or cp in {0x2B50, 0x2B55}
        or cp in {0x3030, 0x303D, 0x3297, 0x3299} or 0x1F000 <= cp <= 0x1FAFF
    )


def _modifier(cp: int) -> bool:
    return cp in {0xFE0E, 0xFE0F} or 0x1F3FB <= cp <= 0x1F3FF


def _emoji_end(text: str, index: int) -> int:
    """One emoji sequence, or *index* when this is not one. The whole sequence weighs 2."""
    cp = ord(text[index])
    if text[index] in "#*0123456789":
        cursor = index + 1
        if cursor < len(text) and ord(text[cursor]) == 0xFE0F:
            cursor += 1
        if cursor < len(text) and ord(text[cursor]) == 0x20E3:
            return cursor + 1
    if 0x1F1E6 <= cp <= 0x1F1FF:
        if index + 1 < len(text) and 0x1F1E6 <= ord(text[index + 1]) <= 0x1F1FF:
            return index + 2
        return index + 1
    if not _emoji_base(cp):
        return index
    cursor = index + 1
    while cursor < len(text) and _modifier(ord(text[cursor])):
        cursor += 1
    while cursor + 1 < len(text) and ord(text[cursor]) == 0x200D and _emoji_base(ord(text[cursor + 1])):
        cursor += 2
        while cursor < len(text) and _modifier(ord(text[cursor])):
            cursor += 1
    if cursor < len(text) and 0xE0020 <= ord(text[cursor]) <= 0xE007F:
        while cursor < len(text) and 0xE0020 <= ord(text[cursor]) <= 0xE007F:
            cursor += 1
    return cursor


def _trim_url(url: str) -> str:
    while url and url[-1] in _TRAIL:
        url = url[:-1]
    if url.endswith(")") and url.count("(") < url.count(")"):
        url = url[:-1]
    return url


def _url_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for found in list(_URL.finditer(text)) + list(_WWW.finditer(text)):
        raw = found.group(0)
        kept = _trim_url(raw)
        if kept:
            spans.append((found.start(), found.start() + len(kept)))
    spans.sort()
    return spans


def weighted_length(text: str) -> int:
    """X's weighted count. An address counts 23. Some characters count two.

    The text is normalised to NFC first, as X's counting page says. The weights
    are twitter-text v3, which that page points at: code points through U+10FF
    and three punctuation ranges count 1, and the rest count 2. An emoji
    sequence, a skin tone and a family included, counts 2 altogether.
    """
    text = unicodedata.normalize("NFC", text)
    spans = _url_spans(text)
    total = 0
    index = 0
    while index < len(text):
        cover = next((end for start, end in spans if start <= index < end), None)
        if cover is not None:
            if any(start == index for start, _end in spans):
                total += _URL_WEIGHT
            index = cover
            continue
        end = _emoji_end(text, index)
        if end > index:
            total += 2
            index = end
            continue
        total += 1 if _weight_one(ord(text[index])) else 2
        index += 1
    return total


def _newer(left: str, right: str) -> bool:
    """Whether *left* is a later snowflake than *right*. An empty right is earlier."""
    if not right:
        return bool(left)
    if left.isdigit() and right.isdigit():
        return int(left) > int(right)
    return left > right


def _cursor(raw: str | None) -> dict[str, dict[str, str]]:
    empty = {"m": {"since": "", "page": "", "high": ""}, "d": {"since": "", "page": "", "high": ""}}
    if not raw:
        return empty
    try:
        found = json.loads(raw)
    except (ValueError, TypeError):
        return empty
    if not isinstance(found, dict) or found.get("v") != 1:
        return empty
    for name in ("m", "d"):
        item = found.get(name)
        if not isinstance(item, dict):
            continue
        for key in ("since", "page", "high"):
            value = item.get(key)
            if isinstance(value, str):
                empty[name][key] = value
    return empty


def _dump(state: dict[str, dict[str, str]]) -> str:
    return json.dumps({"v": 1, "m": state["m"], "d": state["d"]}, separators=(",", ":"))


def _names(includes: object) -> dict[str, Mapping[str, object]]:
    raw = includes if isinstance(includes, Mapping) else {}
    rows = raw.get("users") if isinstance(raw, Mapping) else ()
    out: dict[str, Mapping[str, object]] = {}
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, Mapping) and row.get("id"):
                out[str(row["id"])] = row
    return out


class XNetwork(Adapter, NetworkPort, AnsweredWordsPort):
    """X, behind NetworkPort. The methods here run; a port method with no body is not on this class."""

    #: A deletion in a delivery is not a message.
    EVENT_EFFECTS = EVENT_EFFECTS

    option_id = "x.network"
    #: What build_runtime lends this adapter, and no more.
    runtime_needs = {
        "store": ("save_account", "get_account", "get_person", "get_interaction"),
        "journal": ("get",),
        "flows": ("runs_for_interaction",),
    }

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """A recording client for the check. It stays in the process and does not call X."""

        class _Recorded:
            async def reply_to_post(
                self, ctx: Context, account_id: object, post: object, request: object,
                *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id, post, request
                return EffectResult(Outcome.DONE, effect_id, external_id="sim-reply")

            async def create_post(
                self, ctx: Context, account_id: object, request: object, *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id, request
                return EffectResult(Outcome.DONE, effect_id, external_id="sim-post")

            async def delete_post(
                self, ctx: Context, account_id: object, post: object, *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id
                return EffectResult(Outcome.DONE, effect_id, external_id=str(post))

            async def send_dm(
                self, ctx: Context, account_id: object, person: object, message: object,
                *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id, person, message
                return EffectResult(Outcome.DONE, effect_id, external_id="sim-dm")

            async def mentions(self, ctx: Context, account_id: object, user: object, *, opts: object = None):
                del ctx, account_id, user, opts
                return XPage()

            async def dm_events(self, ctx: Context, account_id: object, *, opts: object = None):
                del ctx, account_id, opts
                return XPage()

            async def get_post(
                self, ctx: Context, account_id: object, post: object, *, fields: object = None,
            ):
                del ctx, account_id, post, fields
                return None

            async def get_user(
                self, ctx: Context, account_id: object, user: object, *, fields: object = None,
            ):
                del ctx, account_id, user, fields
                return None

        class _SignIn:
            async def start_connection(self, ctx: Context, workspace_id: object, **kwargs: object):
                from kazsocial.modules.networks.x.ports import (
                    XAppId, XAuthAttemptId, XAuthKind, XAuthorizationStart,
                )

                del ctx, workspace_id, kwargs
                return XAuthorizationStart(
                    "http://127.0.0.1/signin", "check-state", XAuthAttemptId(new_id()),
                    XAuthKind.OAUTH2_USER, datetime.now(timezone.utc) + timedelta(minutes=10),
                )

            async def complete_connection(self, ctx: Context, callback: object):
                from kazsocial.modules.networks.x.ports import XAccountRecord, XAppId

                del ctx, callback
                return XAccountRecord(id=XAccountId(new_id()), x_app_id=XAppId(new_id()))

        from kazsocial.modules.networks.x.ports import XAppId

        return {"api": _Recorded(), "signin": _SignIn(), "app_id": XAppId(new_id())}

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        remaining = await _posts_remaining(self, ctx, account_id)
        extras: dict[str, object] = {
            "intake": "polling",
            "weighted_maximum": _WEIGHTED_MAX, "url_weight": _URL_WEIGHT,
        }
        if remaining is not None:
            extras["posts_remaining"] = remaining
        # Create Post allows more for Premium and names no account field.
        return NetworkCapabilities(
            network=NetworkId("x.network"), public_replies=True, private_messages=True,
            public_posts=True, extras=extras, max_text_length=280,
        )

    async def text_length(self, ctx: Context, text: str) -> int:
        """X's weighted count, the same units as ``max_text_length``."""
        del ctx
        return weighted_length(text if isinstance(text, str) else "")

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        known = {item.id: item for item in _FLOORS}
        return tuple(
            known.get(floor_id) or NetworkFloor(
                id=floor_id, title=Bilingual("A floor of this network", "قاعدة من هذه الشبكة"),
                actions=(),
            )
            for floor_id in _DECLARED_FLOORS
        )

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        if not isinstance(proposed, ProposedAction):
            return tuple(
                _verdict(floor_id, False, "The proposal is missing.", "الاقتراح غير موجود.")
                for floor_id in _DECLARED_FLOORS
            )
        return await _check(self, ctx, proposed)

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        if _simulator(self):
            del ctx, redirect_uri
            state = str(new_id())
            self.config.setdefault("states", {})[state] = workspace_id
            return ConnectStart(
                authorization_url=f"http://127.0.0.1/sim/{state}", state=state,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            )
        service = self.config.get("signin")
        app_id = self.config.get("app_id")
        if service is None or app_id is None:
            raise ConfigError("Name the sign-in and the app. حدّد تسجيل الدخول والتطبيق.")
        if callable(app_id):  # the organisation's own, looked up now
            app_id = await app_id(ctx)
        started = await service.start_connection(  # type: ignore[attr-defined]
            ctx, workspace_id, app_id=app_id, redirect_uri=redirect_uri,
        )
        expires = started.expires_at or datetime.now(timezone.utc) + timedelta(minutes=10)
        return ConnectStart(started.authorize_url, started.state, expires)

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        if _simulator(self):
            del code
            workspace_id = self.config.get("states", {}).get(state)
            if workspace_id is None:
                raise ConfigError("The connect state is unknown. حالة الربط غير معروفة.")
            owner = getattr(self.config.get("api"), "_sim", {}).get("owner")
            if owner is None:
                raise ConfigError("Seed the simulator account first. ازرع حساب المحاكي أولا.")
            account = ConnectedAccount(
                id=ConnectedAccountId(new_id()), workspace_id=workspace_id,
                network=NetworkId("x.network"), external_id=str(owner.id), handle=owner.username,
                status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
                display_name=owner.name,
                # X states no time limit. Its limit is the interaction: _asked.
                reply_window=ReplyWindow.NONE,
            )
            saved = await self.config["store"].save_account(ctx, account)
            account = await self.config["store"].get_account(ctx, saved)
            await _x_details(self, ctx, account)
            return account
        service = self.config.get("signin")
        if service is None:
            raise ConfigError("Name the sign-in. حدّد تسجيل الدخول.")
        record = await service.complete_connection(  # type: ignore[attr-defined]
            ctx, XAuthCallback(state=state, code=code),
        )
        return await self.config["store"].get_account(ctx, ConnectedAccountId(record.id))

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        """Close the account here first. X is told after, and an unknown answer is said."""
        account = await self.config["store"].get_account(ctx, account_id)
        if account.status is not AccountStatus.DISCONNECTED:
            await self.config["store"].save_account(
                ctx, replace(account, status=AccountStatus.DISCONNECTED),
            )
        _word, unknown = await end_activity_subscriptions(
            self.config.get("activity"), ctx, account_id,
        )
        auth = self.config.get("auth")
        if auth is not None:
            try:
                await auth.oauth2_revoke(ctx, XAccountId(account_id))
            except DeliveryUnknown:
                unknown = True
            except (DeliveryNotStarted, RefusedBeforeEffect):
                pass
            except Exception:
                unknown = True
        if unknown:
            raise DeliveryUnknown(_UNKNOWN_CLOSE)

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        """An empty or unproved signature is false. This does not call X."""
        del headers, body
        return False

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        """X's poll path has no handshake echo."""
        del query
        return None

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        """No payload is parsed into an interaction. Nothing is invented."""
        del headers, body
        return ()

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        account = await self.config["store"].get_account(ctx, account_id)
        if account.closed:
            raise PolicyRefused(
                "The consent of this account was withdrawn: its platform is not asked. "
                "سُحبت موافقة هذا الحساب: لا تُسأل منصته.",
                policy_id="conversations.account.closed",
            )
        state = _cursor(cursor)
        if account.status is not AccountStatus.CONNECTED:
            return FetchResult((), _dump(state))
        mentions, mention_state, done = await _read_mentions(self, ctx, account, state["m"])
        state["m"] = mention_state
        if not done:
            return FetchResult(tuple(mentions), _dump(state))
        messages, dm_state = await _read_messages(self, ctx, account, state["d"])
        state["d"] = dm_state
        return FetchResult(tuple(mentions) + tuple(messages), _dump(state))

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        """The exchange around one post, at most 100 messages, oldest first."""
        account = await self.config["store"].get_account(ctx, account_id)
        if account.closed:
            raise PolicyRefused(
                "The consent of this account was withdrawn: its platform is not asked. "
                "سُحبت موافقة هذا الحساب: لا تُسأل منصته.",
                policy_id="conversations.account.closed",
            )
        if account.status is not AccountStatus.CONNECTED:
            return ()
        post = await self.config["api"].get_post(ctx, account_id, XPostRef(external_id))
        if post is None:
            return ()
        await _count_read(self, ctx, account_id, "getPostsById", 1)
        root = str(post.conversation_id or post.id)
        response = await self.config["api"].call(
            ctx, XAccountId(account_id), "searchPostsRecent", {
                "query": f"conversation_id:{root}", "max_results": _READ_BOUND,
                "post.fields": "id,text,author_id,created_at,conversation_id",
                "expansions": "author_id",
            },
        )
        read_at = datetime.now(timezone.utc)
        await _count_read(self, ctx, account_id, "searchPostsRecent", _listed(response))
        data = response.data if isinstance(getattr(response, "data", None), list) else []
        found: list[ReceivedInteraction] = []
        seen: set[str] = set()
        for item in data:
            if not isinstance(item, Mapping) or not item.get("id"):
                continue
            one = _from_map(account, item, read_at)
            seen.add(one.external_id)
            found.append(one)
        if str(post.id) not in seen:
            found.append(_received_post(account, post, {}, read_at))
        found.sort(key=lambda item: (item.occurred_at, item.external_id))
        return tuple(found[:_READ_BOUND])

    async def answered(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[AnsweredText, ...]:
        """The post a reply or a quote answers. One read, and nothing is stored."""
        try:
            account = await self.config["store"].get_account(ctx, account_id)
            if account.closed or account.status is not AccountStatus.CONNECTED:
                return ()
        except KazSocialError as exc:
            if could_not_tell(exc):
                raise
            return ()
        try:
            response = await self.config["api"].call(
                ctx, XAccountId(account_id), "getPostsById", {
                    "id": str(external_id),
                    "post.fields": ["text", "note_post"],
                    "expansions": ["referenced_posts", "author_id"],
                },
            )
        except KazSocialError:
            return ()
        data = response.data if isinstance(getattr(response, "data", None), Mapping) else {}
        status = getattr(response, "status", 0)
        included = _included_posts(getattr(response, "includes", None))
        if not isinstance(status, int) or status < 200 or status >= 300:
            return ()
        await _count_read(self, ctx, account_id, "getPostsById", _read_units(data, included))
        return _answered_of(data, included, account.external_id)

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        effect = _as_effect(content)

        async def call(effect_id: EffectId) -> EffectResult:
            return await self.config["api"].create_post(
                ctx, account_id, XPostRequest(text=content.text), effect_id=effect_id,
            )

        return await _send(
            self, ctx, permit, account_id, effect, "conversations.publish",
            XPublicationKind.POST, content.text, call,
        )

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        effect = _as_effect(content)

        async def call(effect_id: EffectId) -> EffectResult:
            return await self.config["api"].reply_to_post(
                ctx, account_id, XPostRef(in_reply_to_external_id), XPostRequest(text=content.text),
                effect_id=effect_id,
            )

        return await _send(
            self, ctx, permit, account_id, effect, "conversations.reply",
            XPublicationKind.REPLY, content.text, call,
        )

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        effect = _as_effect(content)

        async def call(effect_id: EffectId) -> EffectResult:
            return await self.config["api"].send_dm(
                ctx, account_id, XUserRef(conversation_external_id), XDmMessage(text=content.text),
                effect_id=effect_id,
            )

        return await _send(
            self, ctx, permit, account_id, effect, "conversations.send_private", None, "", call,
        )

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        effect = EffectId(new_id())
        if not _covered(ctx, permit, "conversations.delete", account_id):
            return EffectResult(Outcome.REFUSED, effect, detail=_NO_PERMIT)
        account = await self.config["store"].get_account(ctx, account_id)
        if account.closed or account.status is not AccountStatus.CONNECTED:
            return EffectResult(Outcome.REFUSED, effect, detail=_NOT_CONNECTED)

        result = await self.config["api"].delete_post(
            ctx, account_id, XPostRef(external_id), effect_id=effect,
        )
        if result.outcome is Outcome.DONE and result.external_id and self.config.get("quota") is not None:
            try:
                await self.config["quota"].mark_post_deleted(  # type: ignore[attr-defined]
                    ctx, XAccountId(account_id), XPostRef(result.external_id),
                )
            except Exception:
                pass
        return result

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        record = await self.config["journal"].get(ctx, effect_id)
        if record is None:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_CANNOT)
        account = await self.config["store"].get_account(ctx, account_id)
        external = record.external_id
        if external:
            try:
                post = await self.config["api"].get_post(ctx, account_id, XPostRef(external))
            except (DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect):
                return EffectResult(Outcome.UNKNOWN, effect_id, detail=_CANNOT)
            if post is not None:
                await _count_read(self, ctx, account_id, "getPostsById", 1)
            ours = post is not None and (post.author is None or str(post.author) == account.external_id)
            if ours:
                if "delete" in record.kind:
                    return EffectResult(
                        Outcome.REFUSED, effect_id, detail="The post is still there. المنشور ما زال موجودا.",
                    )
                return EffectResult(Outcome.DONE, effect_id, external_id=str(post.id))
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_CANNOT)
        if "delete" in record.kind:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_CANNOT)
        found = await _our_post(self, ctx, account, record)
        if found is None:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail=_CANNOT)
        post_id, text = found
        quota = self.config.get("quota")
        if quota is not None:
            kind = XPublicationKind.REPLY if "reply" in record.kind else XPublicationKind.POST
            try:
                await quota.record_external(  # type: ignore[attr-defined]
                    ctx, XAccountId(account_id), kind, XPostRef(post_id), text,
                    at=datetime.now(timezone.utc),
                )
            except Exception:
                pass
        return EffectResult(Outcome.DONE, effect_id, external_id=post_id)

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        """What X says about this user id. Nothing is inferred."""
        account = await self.config["store"].get_account(ctx, account_id)
        if account.closed or account.status is not AccountStatus.CONNECTED:
            return None
        user = await self.config["api"].get_user(ctx, XAccountId(account_id), XUserRef(external_user_id))
        if user is None:
            return None
        await _count_read(self, ctx, account_id, "getUsersById", 1)
        kind = str(getattr(user, "verified_type", "") or "")
        return PersonProfile(
            external_user_id=str(user.id), handle=str(user.username or ""),
            display_name=str(user.name or ""), verified=kind not in {"", "none"},
            suspected_bot=False,
        )

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        """Posts we stored that a successful read proves are gone.

        Batch compliance is an app-bearer job that does not finish in this
        call, and its adapter is still a stub. A read that fails adds nothing.
        """
        read_at = datetime.now(timezone.utc)
        began = since if since.tzinfo is not None else since.replace(tzinfo=timezone.utc)
        if read_at < began:
            return ()
        database = self.config.get("database")
        if database is None:
            return ()
        account = await self.config["store"].get_account(ctx, account_id)
        if account.closed or account.status is not AccountStatus.CONNECTED:
            return ()

        async def work(session):
            return await session.fetch_all(_STORED_POSTS, (ctx.tenant_id, account_id))

        try:
            rows = await database.transaction(ctx, work)
        except (DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect):
            return ()
        ids = [
            str(row.get("x_post_id") or "")
            for row in rows or ()
            if isinstance(row, Mapping) and row.get("x_post_id")
        ]
        gone: list[NetworkDeletion] = []
        for start in range(0, len(ids), _READ_BOUND):
            batch = ids[start:start + _READ_BOUND]
            try:
                response = await self.config["api"].call(
                    ctx, XAccountId(account_id), "getPostsByIds", {"ids": batch},
                )
            except (DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect, ConfigError):
                continue
            if getattr(response, "status", 0) != 200:
                continue
            await _count_read(self, ctx, account_id, "getPostsByIds", _listed(response))
            for error in getattr(response, "errors", ()) or ():
                if not isinstance(error, Mapping):
                    continue
                if _NOT_FOUND not in str(error.get("type") or ""):
                    continue
                post_id = str(error.get("resource_id") or "")
                if post_id in batch:
                    gone.append(NetworkDeletion(DeletionKind.CONTENT, post_id, read_at))
        return tuple(gone)


def _as_effect(content: OutgoingContent) -> EffectId | None:
    raw = (content.extras or {}).get("effect_id")
    if raw is None:
        return None
    try:
        return EffectId(UUID(str(raw)))
    except (ValueError, TypeError, AttributeError):
        return None


def _covered(ctx: Context, permit: Permit, action: str, account_id: ConnectedAccountId) -> bool:
    if not isinstance(permit, Permit):
        return False
    return permit.allows(ctx.tenant_id, action, "x.network", str(account_id), datetime.now(timezone.utc))


def _refused(effect: EffectId | None, detail: str) -> EffectResult:
    return EffectResult(Outcome.REFUSED, effect or EffectId(new_id()), detail=detail)


async def _release(adapter, ctx: Context, reservation: object, reason: str) -> None:
    quota = adapter.config.get("quota")
    if quota is None or reservation is None:
        return
    try:
        await quota.release(ctx, reservation.id, reason)
    except Exception:
        return


async def _send(adapter, ctx, permit, account_id, effect, action, kind, text, call) -> EffectResult:
    if effect is None:
        return _refused(None, _NO_EFFECT)
    if not _covered(ctx, permit, action, account_id):
        return _refused(effect, _NO_PERMIT)
    account = await adapter.config["store"].get_account(ctx, account_id)
    if account.closed or account.status is not AccountStatus.CONNECTED:
        return _refused(effect, _NOT_CONNECTED)
    if kind is not None and weighted_length(text) > _WEIGHTED_MAX:
        return _refused(effect, _TOO_LONG)
    quota = adapter.config.get("quota")
    reservation = None
    if quota is not None and kind is not None:
        try:
            reservation = await quota.reserve(
                ctx, XAccountId(account_id), kind, text, at=datetime.now(timezone.utc),
            )
        except NotWired:
            reservation = None
        except QuotaExceeded:
            return _refused(effect, _QUOTA_FULL)
        except RefusedBeforeEffect as exc:
            return _refused(effect, exc.safe_message)
    try:
        result = await call(effect)
    except (DeliveryNotStarted, RefusedBeforeEffect):
        await _release(adapter, ctx, reservation, "not_sent")
        raise
    if reservation is None or quota is None:
        return result
    if result.outcome is Outcome.DONE and result.external_id:
        try:
            await quota.confirm(ctx, reservation.id, XPostRef(result.external_id))
        except Exception:
            return result
    elif result.outcome is Outcome.REFUSED:
        await _release(adapter, ctx, reservation, "refused")
    return result


_LINK = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


def _media_flags(text: str, keys: object) -> tuple[bool, bool]:
    """An attachment is media keys. Unreadable when nothing but a link remains."""
    attached = bool(keys)
    left = _LINK.sub(" ", text or "")
    return attached, attached and not left.strip()


def _occurred(when: datetime | None, read_at: datetime) -> datetime:
    """A missing time is when we read it. Nothing is marked older than that."""
    if isinstance(when, datetime):
        if when.tzinfo is None:
            return when.replace(tzinfo=timezone.utc)
        return when
    return read_at


def _received_post(account, post, names: dict[str, Mapping[str, object]], read_at: datetime):
    author = "" if post.author is None else str(post.author)
    person = names.get(author, {})
    reply_to = None
    kind = "conversations.mention"
    if post.referenced:
        reply_to = str(post.referenced[0].post)
        if post.referenced[0].kind == "replied_to":
            kind = "conversations.public_reply"
        else:
            kind = "conversations.summon"
    attached, hidden = _media_flags(post.text or "", getattr(post, "media_keys", ()))
    return ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id, kind=kind,
        external_id=str(post.id), external_user_id=author,
        occurred_at=_occurred(post.created_at, read_at), visibility=Visibility.PUBLIC,
        text=post.text or "", handle=str(person.get("username") or ""),
        display_name=str(person.get("name") or ""), language=post.lang,
        conversation_external_id=None if post.conversation_id is None else str(post.conversation_id),
        in_reply_to_external_id=reply_to, has_attachment=attached, unreadable=hidden,
        automated=person.get("org_only") is True,
    )


def _from_map(account, item: Mapping[str, object], read_at: datetime) -> ReceivedInteraction:
    when = _when_post(item.get("created_at"))
    conversation = item.get("conversation_id")
    attachments = item.get("attachments") if isinstance(item.get("attachments"), Mapping) else {}
    keys = attachments.get("media_keys") if isinstance(attachments, Mapping) else ()
    attached, hidden = _media_flags(str(item.get("text") or ""), keys)
    return ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.mention", external_id=str(item.get("id") or ""),
        external_user_id=str(item.get("author_id") or ""),
        occurred_at=_occurred(when, read_at), visibility=Visibility.PUBLIC,
        text=str(item.get("text") or ""),
        conversation_external_id=None if not conversation else str(conversation),
        has_attachment=attached, unreadable=hidden,
    )


def _received_dm(account, event, names: dict[str, Mapping[str, object]], read_at: datetime):
    sender = "" if event.sender is None else str(event.sender)
    person = names.get(sender, {})
    attached, hidden = _media_flags(event.text or "", getattr(event, "media_keys", ()))
    return ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id=account.external_id,
        kind="conversations.private_message", external_id=str(event.id), external_user_id=sender,
        occurred_at=_occurred(event.created_at, read_at), visibility=Visibility.PRIVATE,
        text=event.text or "", handle=str(person.get("username") or ""),
        display_name=str(person.get("name") or ""),
        conversation_external_id=None if event.conversation is None else str(event.conversation),
        has_attachment=attached, unreadable=hidden,
        automated=person.get("org_only") is True,
    )


async def _read_mentions(adapter, ctx, account, stream: dict[str, str]):
    since = stream.get("since") or ""
    page = stream.get("page") or ""
    high = stream.get("high") or since
    items = []
    own = account.external_id
    read_at = datetime.now(timezone.utc)
    start = account.connected_at if not since and not page else None
    for _page in range(20):
        opts = XReadOptions(
            max_results=100, page_token=page or None,
            since_id=XPostRef(since) if since else None, start_time=start,
        )
        try:
            found = await adapter.config["api"].mentions(
                ctx, XAccountId(account.id), XUserRef(own), opts=opts,
            )
        except DeliveryUnknown:
            if items or page:
                return items, {"since": since, "page": page, "high": high}, False
            raise
        names = _names(getattr(found, "includes", None))
        await _count_read(adapter, ctx, account.id, "getUsersMentions", len(found.items or ()))
        for post in found.items or ():
            post_id = str(post.id)
            if _newer(post_id, high):
                high = post_id
            if since and not _newer(post_id, since):
                continue
            if post.author is not None and str(post.author) == own:
                continue
            if post.created_at is not None and post.created_at < account.connected_at:
                continue
            items.append(_received_post(account, post, names, read_at))
        nxt = getattr(found, "next_token", None)
        if not nxt:
            return items, {"since": high, "page": "", "high": ""}, True
        page = str(nxt)
    return items, {"since": since, "page": page, "high": high}, False


async def _read_messages(adapter, ctx, account, stream: dict[str, str]):
    since = stream.get("since") or ""
    page = stream.get("page") or ""
    high = stream.get("high") or since
    items = []
    read_at = datetime.now(timezone.utc)
    for _page in range(20):
        opts = XReadOptions(max_results=100, page_token=page or None)
        found = await adapter.config["api"].dm_events(ctx, XAccountId(account.id), opts=opts)
        names = _names(getattr(found, "includes", None))
        await _count_read(
            adapter, ctx, account.id, "getDirectMessagesEvents", len(found.items or ()),
        )
        passed = False
        for event in found.items or ():
            event_id = str(event.id)
            if _newer(event_id, high):
                high = event_id
            if since and not _newer(event_id, since):
                passed = True
                break
            if event.kind != "MessageCreate":
                continue
            if event.sender is not None and str(event.sender) == account.external_id:
                continue
            if event.created_at is not None and event.created_at < account.connected_at:
                continue
            items.append(_received_dm(account, event, names, read_at))
        nxt = getattr(found, "next_token", None)
        if passed or not nxt:
            return items, {"since": high, "page": "", "high": ""}
        page = str(nxt)
    return items, {"since": since, "page": page, "high": high}


def _when_post(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        found = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if found.tzinfo is None:
        return found.replace(tzinfo=timezone.utc)
    return found


def _sent_version(key: str) -> int | None:
    """The version in an effect key: action:target[:draft]:version[:eRevision]."""
    parts = str(key or "").split(":")
    if parts and parts[-1].startswith("e") and parts[-1][1:].isdigit():
        parts = parts[:-1]
    if not parts or not parts[-1].isdigit():
        return None
    return int(parts[-1])


def _simulator(adapter) -> bool:
    return getattr(adapter.config.get("api"), "_sim", None) is not None


async def _our_post(adapter, ctx, account, record) -> tuple[str, str] | None:
    database = adapter.config.get("database")
    version = _sent_version(getattr(record, "idempotency_key", ""))
    if database is None or version is None:
        return None

    async def work(session):
        return await session.fetch_one(
            _DRAFT_SQL, (ctx.tenant_id, record.id, account.id, version),
        )

    try:
        row = await database.transaction(ctx, work)
    except (DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect):
        return None
    if not isinstance(row, Mapping) or not isinstance(row.get("text"), str):
        return None
    wanted = fold(row["text"])
    reply_to = row.get("reply_to") if isinstance(row.get("reply_to"), str) else None
    try:
        response = await adapter.config["api"].call(
            ctx, XAccountId(account.id), "getUsersPosts", {
                "id": account.external_id, "max_results": 100,
                "start_time": record.created_at,
                "post.fields": "created_at,text,referenced_posts",
                "expansions": "author_id,referenced_posts",
            },
        )
    except (DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect, ConfigError):
        return None
    await _count_read(adapter, ctx, account.id, "getUsersPosts", _listed(response))
    data = response.data if isinstance(getattr(response, "data", None), list) else []
    matches: list[str] = []
    for item in data:
        if not isinstance(item, Mapping):
            continue
        if str(item.get("author_id") or "") != account.external_id:
            continue
        when = _when_post(item.get("created_at"))
        began = record.created_at
        if began is not None and began.tzinfo is None:
            began = began.replace(tzinfo=timezone.utc)
        if when is None or (began is not None and when < began):
            continue
        if fold(str(item.get("text") or "")) != wanted:
            continue
        if reply_to:
            refs = item.get("referenced_posts") or ()
            if not any(isinstance(ref, Mapping) and str(ref.get("id") or "") == reply_to for ref in refs):
                continue
        post_id = str(item.get("id") or "")
        if post_id:
            matches.append(post_id)
    if len(matches) == 1:
        return matches[0], str(row["text"])
    return None


#: The same ids as ``kinds.FLOORS``. An adapter may not import ``kinds``.
_DECLARED_FLOORS = (
    "x.floor.engaged_first",
    "x.floor.one_reply",
    "x.floor.post_quota",
    "x.floor.no_uninvited_mention",
    "x.floor.private_after_contact",
    "x.floor.user_initiated_like",
    "x.floor.user_initiated_follow",
    "x.floor.user_initiated_list",
    "x.floor.user_initiated_hide",
    "x.floor.automated_label",
    "x.floor.show_before_send",
    "x.floor.no_impersonation",
    "x.floor.no_sensitive_event",
)


def _cover(found: tuple[FloorVerdict, ...]) -> tuple[FloorVerdict, ...]:
    """One verdict for every floor this network declares.

    A floor this action does not evaluate is allowed. The evaluated floors
    stay first, so the first refusal is still the floor that failed.
    """
    seen = {item.floor_id for item in found}
    rest = tuple(_verdict(floor_id, True, "", "") for floor_id in _DECLARED_FLOORS if floor_id not in seen)
    return found + rest


def _verdict(floor_id: str, allowed: bool, en: str, ar: str) -> FloorVerdict:
    reason = None if allowed else Bilingual(en, ar)
    return FloorVerdict(floor_id=floor_id, allowed=allowed, reason=reason)


def _floor(floor_id: str, en: str, ar: str, actions: tuple[str, ...]) -> NetworkFloor:
    return NetworkFloor(id=floor_id, title=Bilingual(en, ar), actions=actions)


_FLOORS = (
    _floor("x.floor.engaged_first", "Reply only after the person engaged",
           "الرد فقط بعد أن يبدأ الشخص", ("conversations.reply",)),
    _floor("x.floor.one_reply", "One reply per interaction", "رد واحد لكل تفاعل",
           ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.post_quota", "The post quota is not used up", "حصة المنشورات لم تنفد",
           ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.automated_label", "The account is labelled as automated",
           "الحساب موسوم بأنه آلي", ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.no_uninvited_mention", "No uninvited mention", "لا إشارة بدون دعوة",
           ("conversations.reply", "conversations.publish")),
    _floor("x.floor.private_after_contact", "A private message only after they wrote",
           "رسالة خاصة فقط بعد أن يكتب الشخص", ("conversations.send_private",)),
    _floor("conversations.floor.private_opt_out", "Opt-out words stop private messages",
           "كلمات إيقاف الرسائل الخاصة توقفها", ("conversations.send_private",)),
)

_ENGAGED = frozenset({
    "conversations.mention", "conversations.summon", "conversations.public_reply",
})
_AT = re.compile(r"@([^\s@]+)")


def _db(adapter):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _included_posts(includes: object) -> dict[str, Mapping[str, object]]:
    raw = includes if isinstance(includes, Mapping) else {}
    rows = raw.get("posts") if isinstance(raw, Mapping) else ()
    out: dict[str, Mapping[str, object]] = {}
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, Mapping) and row.get("id"):
                out[str(row["id"])] = row
    return out


def _post_words(raw: Mapping[str, object]) -> str:
    note = raw.get("note_post")
    if isinstance(note, Mapping):
        full = note.get("text")
        if isinstance(full, str) and full.strip():
            return full.strip()
    text = raw.get("text")
    return text.strip() if isinstance(text, str) else ""


def _read_units(data: object, included: Mapping[str, Mapping[str, object]]) -> int:
    """Posts this one lookup returned. X bills each of them."""
    ids = set(included)
    if isinstance(data, Mapping) and data.get("id"):
        ids.add(str(data["id"]))
    return len(ids)


def _answered_of(
    data: object, included: Mapping[str, Mapping[str, object]], external_id: str,
) -> tuple[AnsweredText, ...]:
    refs = data.get("referenced_posts") if isinstance(data, Mapping) else ()
    replied: list[str] = []
    quoted: list[str] = []
    if isinstance(refs, list):
        for item in refs:
            if not isinstance(item, Mapping) or not item.get("id"):
                continue
            kind = str(item.get("type") or "")
            if kind == "replied_to":
                replied.append(str(item["id"]))
            elif kind == "quoted":
                quoted.append(str(item["id"]))
    found: list[AnsweredText] = []
    for post_id in replied + quoted:
        row = included.get(post_id)
        if row is None:
            continue
        text = _post_words(row)
        if not text:
            continue
        author = str(row.get("author_id") or "")
        found.append(AnsweredText(text, ours=bool(author) and author == str(external_id)))
    return tuple(found)


def _listed(response: object) -> int:
    """Posts a successful response returned. A failed read counts as nothing."""
    status = getattr(response, "status", 0)
    if not isinstance(status, int) or status < 200 or status >= 300:
        return 0
    data = getattr(response, "data", None)
    if not isinstance(data, list):
        return 0
    return sum(1 for item in data if isinstance(item, Mapping) and item.get("id"))


async def _count_read(adapter, ctx, account_id, operation: str, units: int) -> None:
    """Count what this read returned. A fault here stops nothing."""
    quota = adapter.config.get("quota")
    if quota is None or units <= 0:
        return
    try:
        await quota.record_read(ctx, XAccountId(account_id), operation, units)
    except Exception:
        return


async def _posts_remaining(adapter, ctx, account_id):
    """Posts still allowed. The quota port wins: it is the ledger composition gives."""
    quota = adapter.config.get("quota")
    ask = None if quota is None else getattr(quota, "quota_status", None)
    if ask is not None:
        status = await ask(ctx, XAccountId(account_id))
        left: list[int] = []
        if getattr(status, "limit", None) is not None:
            left.append(int(status.limit) - int(status.used))
        cap, month = getattr(status, "monthly_posts_cap", None), getattr(status, "monthly_posts_used", None)
        if cap is not None and month is not None:
            left.append(int(cap) - int(month))
        return None if not left else max(0, min(left))
    if adapter.config.get("database") is None:
        return None

    async def work(session):
        return await session.fetch_value(
            "select remaining from x_quota_ledger where x_account_id = %s and kind = 'post_cap' "
            "and window_end > now() order by window_end limit 1",
            (account_id,),
        )

    found = await _db(adapter).transaction(ctx, work)
    return None if found is None else int(found)


async def _x_details(adapter, ctx, account: ConnectedAccount) -> None:
    label = str(adapter.config.get("automated_label", "present"))
    checked = None if label == "unknown" else datetime.now(timezone.utc)
    app_id = new_id()

    async def work(session):
        await session.execute(
            "insert into x_apps (id, tenant_id, name, workspace_id, environment, api_plan) "
            "values (%s, %s, %s, %s, 'development', 'basic')",
            (app_id, ctx.tenant_id, f"sim-{account.id}", account.workspace_id),
        )
        await session.execute(
            "insert into x_account_details (id, tenant_id, network, x_app_id, automated_label, "
            "label_checked_at) values (%s, %s, 'x.network', %s, %s, %s)",
            (account.id, ctx.tenant_id, app_id, label, checked),
        )

    await _db(adapter).transaction(ctx, work)


async def _check(adapter, ctx, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
    store = adapter.config["store"]
    if proposed.action == "conversations.send_private":
        asked = await _asked(adapter, ctx, proposed)
        held = await _slot_held(adapter, ctx, proposed.interaction_id)
        opted = False
        if proposed.person_id is not None:
            person = await store.get_person(ctx, proposed.person_id)
            opted = "never_reply" in person.tags or is_opt_out(proposed.text)
        return _cover((
            _verdict("x.floor.private_after_contact", asked,
                     "A private message only answers one they sent.",
                     "الرسالة الخاصة ترد فقط على رسالة أرسلها الشخص."),
            _verdict("x.floor.one_reply", not held, "One reply per interaction.", "رد واحد لكل تفاعل."),
            _verdict("conversations.floor.private_opt_out", not opted,
                     "Opt-out words stop private messages.", "كلمات إيقاف الرسائل الخاصة توقفها."),
            await _label(adapter, ctx, proposed.account_id),
            await _quota(adapter, ctx, proposed.account_id),
        ))
    if proposed.action == "conversations.delete":
        return _cover(())  # nothing is said to anyone, and no post is counted
    interaction = None
    if proposed.interaction_id is not None:
        interaction = await store.get_interaction(ctx, proposed.interaction_id)
    # "Engaged first" is about replies. A new post answers nobody, and may
    # still mention nobody but the account itself.
    engaged = (
        proposed.action == "conversations.publish" and proposed.interaction_id is None
    ) or (interaction is not None and interaction.kind in _ENGAGED)
    held = await _slot_held(adapter, ctx, proposed.interaction_id)
    handles = set()
    account = await store.get_account(ctx, proposed.account_id)
    handles.add(fold(account.handle))
    if interaction is not None and interaction.person_id is not None:
        person = await store.get_person(ctx, interaction.person_id)
        handles.add(fold(person.handle))
    return _cover((
        _verdict("x.floor.engaged_first", engaged,
                 "Reply only after the person engaged.", "الرد فقط بعد أن يبدأ الشخص."),
        _verdict("x.floor.one_reply", not held, "One reply per interaction.", "رد واحد لكل تفاعل."),
        await _label(adapter, ctx, proposed.account_id),
        await _quota(adapter, ctx, proposed.account_id),
        _uninvited(proposed.text, handles),
    ))


def _uninvited(text: str, allowed: set[str]) -> FloorVerdict:
    bad = any(fold(handle) not in allowed for handle in _AT.findall(text))
    return _verdict(
        "x.floor.no_uninvited_mention", not bad, "No uninvited mention.", "لا إشارة بدون دعوة.",
    )


async def _quota(adapter, ctx, account_id) -> FloorVerdict:
    remaining = await _posts_remaining(adapter, ctx, account_id)
    return _verdict(
        "x.floor.post_quota", remaining is None or remaining > 0,
        "The post quota is used up.", "حصة المنشورات نفدت.",
    )


async def _label(adapter, ctx, account_id) -> FloorVerdict:
    async def work(session):
        return await session.fetch_value(
            "select automated_label from x_account_details where id = %s", (account_id,),
        )

    found = await _db(adapter).transaction(ctx, work)
    return _verdict(
        "x.floor.automated_label", found == "present",
        "The account is labelled as automated.", "الحساب موسوم بأنه آلي.",
    )


async def _slot_held(adapter, ctx, interaction_id) -> bool:
    if interaction_id is None:
        return False
    flows = adapter.config.get("flows")
    if flows is None:
        return False
    holding = {"queued", "running", "done", "unknown"}
    actions = {"flows.answer", "flows.send_private"}
    runs = await flows.runs_for_interaction(ctx, interaction_id)
    return any(run.action_id in actions and run.status.value in holding for run in runs)


async def _asked(adapter, ctx, proposed: ProposedAction) -> bool:
    """Whether this send answers a private message this person sent this account.

    X: once an interaction the person started has ended, no follow-up without
    their permission. An earlier private message is therefore no permission.
    """
    if proposed.person_id is None or proposed.interaction_id is None:
        return False
    found = await adapter.config["store"].get_interaction(ctx, proposed.interaction_id)
    return (
        found.kind == "conversations.private_message"
        and found.person_id == proposed.person_id
        and found.account_id == proposed.account_id
    )
