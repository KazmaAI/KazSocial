"""YouTube comments through the Data API v3. All HTTP goes through HttpClientPort."""

from __future__ import annotations

import json
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import NAMESPACE_OID, UUID, uuid4, uuid5

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, ContentGone, CredentialsRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, ConnectStart, EventEffect,
    FetchResult, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
    ReceivedInteraction, ReplyWindow, Visibility,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, SecretRef, SecretRefId, SecretValue,
)
from kazsocial_youtube_network.kinds import FLOORS, INTAKE

_LOG = logging.getLogger(__name__)
_API = "https://www.googleapis.com/youtube/v3"
_TOKEN = "https://oauth2.googleapis.com/token"
_REVOKE = "https://oauth2.googleapis.com/revoke"
_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
_NETWORK = "youtube.network"
_ACTIONS = ("youtube.reply", "conversations.reply")
_OVERLAP = timedelta(minutes=10)
_WINDOW = timedelta(days=30)
_STALE = timedelta(days=29)
_RECHECK = timedelta(hours=24)
_MAX_PAGES = 5


def _stamp(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _next_reset(now: datetime) -> datetime:
    """Midnight Pacific, when the daily quota returns."""
    try:
        from zoneinfo import ZoneInfo

        zone = ZoneInfo("America/Los_Angeles")
    except Exception:  # no zone data: standard time is never too early
        zone = timezone(timedelta(hours=-8))
    local = now.astimezone(zone) + timedelta(days=1)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _reason(body: bytes) -> str:
    try:
        return str(json.loads(body)["error"]["errors"][0]["reason"])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def _ref(value: object) -> SecretRef:
    return SecretRef(SecretRefId(UUID(str(value))))


class _Invalid(Exception):
    """The API refused a page token."""


class YoutubeNetwork(Adapter, NetworkPort):
    """Poll comments under the organisation's videos and answer them."""

    option_id = _NETWORK
    POLL_INTERVAL_S = 300
    EVENT_EFFECTS = {"youtube.removed": EventEffect.DELETES}
    runtime_needs = {"store": ("save_account", "get_account"), "journal": ("get",)}

    def __init__(self, config=None) -> None:
        super().__init__(config)
        self._access: dict[tuple[str, str], tuple[str, float]] = {}
        # One Google project serves every organisation, so one count for all.
        # It lives in this process only: see STUCK.md.
        self._day = None
        self._used = 0
        self._blocked_until: datetime | None = None

    @classmethod
    def for_check(cls):
        from kazsocial_youtube_network.simulator import for_check_simulator

        return {"http": for_check_simulator()}

    # -- helpers ------------------------------------------------------------

    def _now(self) -> datetime:
        return datetime.fromtimestamp(float(self.config.get("now", time.time())), timezone.utc)

    def _spend(self, units: int, *, send: bool = False) -> None:
        now = self._now()
        if self._blocked_until is not None and now < self._blocked_until:
            raise RefusedBeforeEffect(
                "The YouTube quota is used up. نفدت حصة يوتيوب.",
                reason="rate_limited", not_before=self._blocked_until)
        day = _next_reset(now)
        if day != self._day:
            self._day, self._used = day, 0
        cap = int(self.config.get("daily_units", 10000))
        if not send:
            cap -= int(self.config.get("reserve_units", 1000))
        if self._used + units > cap:
            raise RefusedBeforeEffect(
                "The daily YouTube quota is kept for replies. حصة يوتيوب اليومية محجوزة للردود.",
                reason="rate_limited", not_before=day)
        self._used += units

    async def _http(self, ctx, method: str, url: str, headers=None, body=None):
        return await self.config["http"].request(ctx, OutboundRequest(
            method=method, url=url, headers=headers or {}, body=body,
            timeout_s=float(self.config.get("timeout_s", 15.0)),
            allow_http=url.startswith("http://"),
            allow_private=bool(self.config.get("allow_private", False)),
        ))

    def _url(self, path: str, query: dict[str, str]) -> str:
        return f"{self.config.get('base_url', _API)}/{path}?{urlencode(query)}"

    async def _sql(self, ctx, how: str, sql: str, args: tuple = ()):
        async def work(session):
            return await getattr(session, how)(sql, args)

        return await self.config["database"].transaction(ctx, work)

    async def _token_row(self, ctx, account_id):
        return await self._sql(
            ctx, "fetch_one",
            "select refresh_ref, purge from youtube_tokens where account_id = %s",
            (account_id,))

    async def _mark_purge(self, ctx, account_id) -> None:
        self._access.pop((str(ctx.tenant_id), str(account_id)), None)
        await self._sql(
            ctx, "execute", "update youtube_tokens set purge = true where account_id = %s",
            (account_id,))

    async def _access_token(self, ctx, account_id) -> str:
        """A live access token, renewed from the refresh token when it has run out."""
        key = (str(ctx.tenant_id), str(account_id))
        now = self._now().timestamp()
        held = self._access.get(key)
        if held is not None and held[1] > now + 60:
            return held[0]
        row = await self._token_row(ctx, account_id)
        if row is None or row["purge"]:
            raise CredentialsRefused(
                "The YouTube sign-in was removed. أزيل تسجيل الدخول إلى يوتيوب.",
                reason="credentials_refused")
        refresh = await self.config["secrets"].resolve(ctx, _ref(row["refresh_ref"]))
        found = await self._http(
            ctx, "POST", self.config.get("token_url", _TOKEN),
            {"content-type": "application/x-www-form-urlencoded"},
            urlencode({
                "grant_type": "refresh_token", "refresh_token": refresh.reveal(),
                "client_id": self.config.get("client_id", ""),
                "client_secret": self.config.get("client_secret", ""),
            }).encode())
        if found.status == 400 and b"invalid_grant" in found.body:
            raise CredentialsRefused(
                "Google refused the sign-in. رفضت Google تسجيل الدخول.",
                reason="credentials_refused")
        if found.status != 200:
            raise ConfigError("Google's token service failed. تعذرت خدمة رموز Google.")
        data = json.loads(found.body)
        token = str(data.get("access_token", "made-up"))
        self._access[key] = (token, now + float(data.get("expires_in", 3600)))
        return token

    async def _get(self, ctx, account_id, path: str, query: dict[str, str], *, send: bool = False):
        """One read, one unit. Returns (status, body)."""
        for attempt in (0, 1):
            token = await self._access_token(ctx, account_id)
            self._spend(1, send=send)
            found = await self._http(
                ctx, "GET", self._url(path, query), {"authorization": f"Bearer {token}"})
            if found.status != 401 or attempt:
                break
            self._access.pop((str(ctx.tenant_id), str(account_id)), None)
        if found.status == 401:
            raise CredentialsRefused(
                "YouTube refused the sign-in. رفض يوتيوب تسجيل الدخول.",
                reason="credentials_refused")
        if found.status == 200:
            return 200, json.loads(found.body)
        reason = _reason(found.body)
        self._refusals(reason)
        return found.status, {"reason": reason}

    def _refusals(self, reason: str) -> None:
        """Quota and rate answers: nothing was done, come back later."""
        if reason == "quotaExceeded":
            self._blocked_until = _next_reset(self._now())
            raise RefusedBeforeEffect(
                "The YouTube quota is used up. نفدت حصة يوتيوب.",
                reason="rate_limited", not_before=self._blocked_until)
        if reason == "rateLimitExceeded":
            raise RefusedBeforeEffect(
                "YouTube asks us to slow down. يطلب يوتيوب التمهل.",
                reason="rate_limited", not_before=self._now() + timedelta(seconds=90))

    @staticmethod
    def _bad(what: str, status: int, body: dict) -> ConfigError:
        return ConfigError(
            f"YouTube {what} failed: {status} {body.get('reason', '')}. تعذر طلب يوتيوب.")

    async def _replies(self, ctx, account_id, parent: str, *, send: bool = False) -> list[dict]:
        found: list[dict] = []
        page = ""
        for _ in range(_MAX_PAGES):
            query = {"part": "snippet", "parentId": parent, "maxResults": "100",
                     "textFormat": "plainText"}
            if page:
                query["pageToken"] = page
            status, body = await self._get(ctx, account_id, "comments", query, send=send)
            if status == 404:
                return found
            if status != 200:
                raise self._bad("comments.list", status, body)
            found.extend(body.get("items", []))
            page = body.get("nextPageToken", "")
            if not page:
                break
        return found

    async def _by_id(self, ctx, account_id, ids: list[str], *, send: bool = False) -> dict[str, dict]:
        """The comments among *ids* that still exist."""
        status, body = await self._get(
            ctx, account_id, "comments",
            {"part": "snippet", "id": ",".join(ids), "textFormat": "plainText"}, send=send)
        if status == 404:
            if len(ids) == 1:
                return {}
            found: dict[str, dict] = {}
            for one in ids:  # one gone id fails the whole request
                found.update(await self._by_id(ctx, account_id, [one], send=send))
            return found
        if status != 200:
            raise self._bad("comments.list", status, body)
        return {item["id"]: item for item in body.get("items", [])}

    # -- intake -------------------------------------------------------------

    def _removed(self, account, external_id: str) -> ReceivedInteraction:
        return ReceivedInteraction(
            network=NetworkId(_NETWORK), external_account_id=account.external_id,
            kind="youtube.removed", external_id=external_id, external_user_id="",
            occurred_at=self._now(), visibility=Visibility.PUBLIC)

    def _message(self, account, item: dict, parent: str) -> ReceivedInteraction:
        snippet = item["snippet"]
        author = (snippet.get("authorChannelId") or {}).get("value", "")
        published = _stamp(snippet["publishedAt"])
        updated = _stamp(snippet.get("updatedAt") or snippet["publishedAt"])
        name = str(snippet.get("authorDisplayName", ""))
        return ReceivedInteraction(
            network=NetworkId(_NETWORK), external_account_id=account.external_id,
            kind="conversations.mention", external_id=item["id"],
            external_user_id=author or f"unknown:{item['id']}", occurred_at=published,
            visibility=Visibility.PUBLIC,
            text=snippet.get("textOriginal") or snippet.get("textDisplay", ""),
            handle=name.lstrip("@"), display_name=name,
            conversation_external_id=parent,
            in_reply_to_external_id=parent if parent != item["id"] else None,
            edited_at=updated if updated > published else None)

    async def _track(self, ctx, account_id, external_id: str, version: datetime) -> None:
        await self._sql(
            ctx, "execute",
            "insert into youtube_comments (id, tenant_id, account_id, external_id, version,"
            " checked_at) values (%s, %s, %s, %s, %s, %s) on conflict (tenant_id, account_id,"
            " external_id) do update set version = excluded.version,"
            " checked_at = excluded.checked_at",
            (uuid4(), ctx.tenant_id, account_id, external_id, version, self._now()))

    async def _verify(self, ctx, account) -> list[ReceivedInteraction]:
        """Refresh or delete what is tracked: edits and deletions are not reported by YouTube."""
        rows = await self._sql(
            ctx, "fetch_all",
            "select external_id, version, checked_at from youtube_comments where account_id = %s"
            " and checked_at < %s order by checked_at limit 50",
            (account.id, self._now() - _RECHECK))
        if not rows:
            return []
        out: list[ReceivedInteraction] = []
        try:
            live = await self._by_id(ctx, account.id, [row["external_id"] for row in rows])
        except RefusedBeforeEffect as exc:
            stale = [row for row in rows if row["checked_at"] < self._now() - _STALE]
            if isinstance(exc, CredentialsRefused) or not stale:
                raise
            return [self._removed(account, row["external_id"]) for row in stale]
        for row in rows:
            item = live.get(row["external_id"])
            if item is None or item["snippet"].get("moderationStatus") == "rejected":
                out.append(self._removed(account, row["external_id"]))
                continue
            if item["snippet"].get("moderationStatus"):
                continue
            updated = _stamp(item["snippet"].get("updatedAt") or item["snippet"]["publishedAt"])
            if updated != row["version"]:
                parent = item["snippet"].get("parentId") or item["id"]
                out.append(self._message(account, item, parent))
            await self._track(ctx, account.id, row["external_id"], updated)
        return out

    async def _threads(self, ctx, account, since: datetime) -> list[tuple[dict, str]]:
        """(comment, thread id) of the channel's newest threads, back to the window."""
        floor = min(since - _OVERLAP, self._now() - _WINDOW)
        for restart in (0, 1):
            found: list[tuple[dict, str]] = []
            page = ""
            try:
                for _ in range(_MAX_PAGES):
                    query = {
                        "part": "snippet,replies", "textFormat": "plainText", "order": "time",
                        "maxResults": "100",
                        "allThreadsRelatedToChannelId": account.external_id,
                    }
                    if page:
                        query["pageToken"] = page
                    status, body = await self._get(ctx, account.id, "commentThreads", query)
                    if status == 400 and body.get("reason") == "invalidPageToken" and page:
                        raise _Invalid
                    if status == 403 and body.get("reason") == "commentsDisabled":
                        raise RefusedBeforeEffect(
                            "Comments are off for this channel. التعليقات متوقفة في هذه القناة.",
                            reason="comments_disabled",
                            not_before=self._now() + timedelta(hours=6))
                    if status != 200:
                        raise self._bad("commentThreads.list", status, body)
                    oldest = None
                    for thread in body.get("items", []):
                        top = thread["snippet"]["topLevelComment"]
                        oldest = _stamp(top["snippet"]["publishedAt"])
                        replies = (thread.get("replies") or {}).get("comments", [])
                        if thread["snippet"].get("totalReplyCount", 0) > len(replies):
                            replies = await self._replies(ctx, account.id, top["id"])
                        found.extend((item, top["id"]) for item in (top, *replies))
                    page = body.get("nextPageToken", "")
                    if not page or (oldest is not None and oldest < floor):
                        return found
                _LOG.warning("YouTube: older threads than the page limit were not read.")
                return found
            except _Invalid:
                if restart:
                    raise ConfigError("The page token was refused twice. رُفض رمز الصفحة.") from None
        return []

    async def fetch_new(self, ctx, account_id, cursor):
        account = await self.config["store"].get_account(ctx, account_id)
        state = await self._token_row(ctx, account_id)
        if state is not None and not state["purge"]:
            try:
                return await self._poll(ctx, account, cursor)
            except CredentialsRefused:
                await self._mark_purge(ctx, account_id)
        # The consent is gone. A raised CredentialsRefused stops polling for good,
        # so every tracked comment is reported deleted first.
        rows = await self._sql(
            ctx, "fetch_all",
            "select external_id from youtube_comments where account_id = %s limit 500",
            (account_id,))
        if rows:
            return FetchResult(
                tuple(self._removed(account, row["external_id"]) for row in rows), cursor)
        raise CredentialsRefused(
            "The YouTube sign-in was removed. أزيل تسجيل الدخول إلى يوتيوب.",
            reason="credentials_refused")

    async def _poll(self, ctx, account, cursor) -> FetchResult:
        started = self._now()
        try:
            held = json.loads(cursor) if cursor else {}
            baseline, since = _stamp(held["baseline"]), _stamp(held["since"])
        except (ValueError, KeyError, TypeError):
            if cursor:
                _LOG.warning("YouTube: the cursor could not be read; starting from now.")
            baseline = since = None
        out = await self._verify(ctx, account)
        if baseline is None:
            now = started.isoformat()
            return FetchResult(tuple(out), json.dumps({"baseline": now, "since": now}))
        rows = await self._sql(
            ctx, "fetch_all",
            "select external_id, version from youtube_comments where account_id = %s",
            (account.id,))
        known = {row["external_id"]: row["version"] for row in rows}
        fresh: list[ReceivedInteraction] = []
        for item, parent in await self._threads(ctx, account, since):
            snippet = item["snippet"]
            if (snippet.get("authorChannelId") or {}).get("value") == account.external_id:
                continue
            published = _stamp(snippet["publishedAt"])
            updated = _stamp(snippet.get("updatedAt") or snippet["publishedAt"])
            if published < baseline or snippet.get("moderationStatus"):
                continue
            if known.get(item["id"]) == updated and published < since - _OVERLAP:
                continue
            fresh.append(self._message(account, item, parent))
            await self._track(ctx, account.id, item["id"], updated)
        fresh.sort(key=lambda entry: (entry.occurred_at, entry.external_id))
        return FetchResult(
            tuple(out + fresh),
            json.dumps({"baseline": baseline.isoformat(), "since": started.isoformat()}))

    # -- sending ------------------------------------------------------------

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        effect = content.extras.get("effect_id") if content is not None else None
        effect_id = UUID(str(effect)) if effect else uuid4()

        def refused(detail: str) -> EffectResult:
            return EffectResult(outcome=Outcome.REFUSED, effect_id=effect_id, detail=detail)

        if not isinstance(permit, Permit) or ctx is None or not any(
            permit.allows(ctx.tenant_id, action, _NETWORK, str(account_id),
                          datetime.now(timezone.utc))
            for action in _ACTIONS if action == permit.action
        ):
            return refused("No permit covers this reply.")
        live = (await self._by_id(
            ctx, account_id, [in_reply_to_external_id], send=True)).get(in_reply_to_external_id)
        if live is None:
            raise ContentGone(
                "The comment no longer exists. لم يعد التعليق موجودا.", reason="content_gone")
        snippet = live["snippet"]
        if snippet.get("moderationStatus"):
            return refused("The comment is held or rejected. التعليق محجوز أو مرفوض.")
        row = await self._sql(
            ctx, "fetch_one",
            "select version from youtube_comments where account_id = %s and external_id = %s",
            (account_id, in_reply_to_external_id))
        updated = _stamp(snippet.get("updatedAt") or snippet["publishedAt"])
        if row is None or row["version"] != updated:
            return refused("The comment changed after it was read. تغير التعليق بعد قراءته.")
        parent = snippet.get("parentId") or in_reply_to_external_id
        token = await self._access_token(ctx, account_id)
        await self._sql(
            ctx, "execute",
            "insert into youtube_sends (id, tenant_id, account_id, external_id, digest)"
            " values (%s, %s, %s, %s, %s) on conflict (id) do nothing",
            (effect_id, ctx.tenant_id, account_id, parent, uuid5(NAMESPACE_OID, content.text)))
        self._spend(50, send=True)
        body = json.dumps(
            {"snippet": {"parentId": parent, "textOriginal": content.text}}).encode()

        def unknown(detail: str) -> EffectResult:
            return EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id, detail=detail)

        try:
            found = await self._http(
                ctx, "POST", self._url("comments", {"part": "snippet"}),
                {"authorization": f"Bearer {token}", "content-type": "application/json"}, body)
        except ConfigError:
            return unknown("No answer arrived.")
        if found.status == 200:
            try:
                return EffectResult(
                    outcome=Outcome.DONE, effect_id=effect_id,
                    external_id=str(json.loads(found.body)["id"]))
            except (ValueError, KeyError, TypeError):
                return unknown("The answer could not be read.")
        reason = _reason(found.body)
        if found.status == 401:
            self._access.pop((str(ctx.tenant_id), str(account_id)), None)
            raise RefusedBeforeEffect(
                "The access token had run out. انتهت صلاحية رمز الوصول.",
                reason="could_not_tell")
        self._refusals(reason)
        if reason == "parentCommentNotFound":
            raise ContentGone(
                "The comment no longer exists. لم يعد التعليق موجودا.", reason="content_gone")
        if found.status in (400, 403, 404) and reason != "processingFailure":
            return refused(f"YouTube refused the reply: {reason}")
        return unknown(f"YouTube answered {found.status}.")

    async def reconcile(self, ctx, account_id, effect_id):
        unknown = EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id)
        row = await self._sql(
            ctx, "fetch_one", "select external_id, digest from youtube_sends where id = %s",
            (effect_id,))
        if row is None:
            return unknown
        record = await self.config["journal"].get(ctx, effect_id)
        account = await self.config["store"].get_account(ctx, account_id)
        after = None
        if record is not None:
            after = (record.started_at or record.created_at) - timedelta(minutes=5)
        matches = [
            item for item in await self._replies(ctx, account_id, row["external_id"])
            if (item["snippet"].get("authorChannelId") or {}).get("value") == account.external_id
            and uuid5(NAMESPACE_OID, item["snippet"].get("textOriginal", "")) == row["digest"]
            and after is not None and _stamp(item["snippet"]["publishedAt"]) >= after
        ]
        if not matches:  # absence is no proof: it may be held or late
            return unknown
        return EffectResult(
            outcome=Outcome.DONE, effect_id=effect_id, external_id=matches[0]["id"])

    # -- connecting ---------------------------------------------------------

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        state = secrets.token_urlsafe(32)
        expires = self._now() + timedelta(minutes=10)
        ref = await self.config["secrets"].put(
            ctx, f"youtube-redirect-{uuid4()}", SecretValue(redirect_uri), purpose="network")
        await self._sql(
            ctx, "execute",
            "insert into youtube_oauth (id, tenant_id, workspace_id, redirect_ref, expires_at)"
            " values (%s, %s, %s, %s, %s)",
            (uuid5(NAMESPACE_OID, state), ctx.tenant_id, workspace_id, ref.id, expires))
        url = f"{self.config.get('auth_url', _AUTH)}?" + urlencode({
            "client_id": self.config.get("client_id", ""), "redirect_uri": redirect_uri,
            "response_type": "code", "scope": _SCOPE, "access_type": "offline",
            "prompt": "consent", "state": state,
        })
        return ConnectStart(authorization_url=url, state=state, expires_at=expires)

    async def finish_connect(self, ctx, state, code):
        key = uuid5(NAMESPACE_OID, state)
        row = await self._sql(
            ctx, "fetch_one",
            "select workspace_id, redirect_ref, expires_at from youtube_oauth where id = %s",
            (key,))
        if row is None or row["expires_at"] < self._now():
            raise RefusedBeforeEffect(
                "This sign-in is unknown or too old. تسجيل الدخول غير معروف أو قديم.",
                reason="bad_state")
        await self._sql(ctx, "execute", "delete from youtube_oauth where id = %s", (key,))
        redirect = await self.config["secrets"].resolve(ctx, _ref(row["redirect_ref"]))
        found = await self._http(
            ctx, "POST", self.config.get("token_url", _TOKEN),
            {"content-type": "application/x-www-form-urlencoded"},
            urlencode({
                "grant_type": "authorization_code", "code": code,
                "redirect_uri": redirect.reveal(),
                "client_id": self.config.get("client_id", ""),
                "client_secret": self.config.get("client_secret", ""),
            }).encode())
        data = json.loads(found.body) if found.status == 200 else {}
        if found.status != 200:
            raise RefusedBeforeEffect(
                "Google refused the code. رفضت Google الرمز.", reason="bad_code")
        self._spend(1, send=True)
        mine = await self._http(
            ctx, "GET", self._url("channels", {"part": "snippet", "mine": "true"}),
            {"authorization": f"Bearer {data.get('access_token', '')}"})
        items = json.loads(mine.body).get("items", []) if mine.status == 200 else []
        if not items:
            raise RefusedBeforeEffect(
                "This sign-in has no channel. لا قناة لهذا الحساب.", reason="no_channel")
        snippet = items[0].get("snippet", {})
        account = ConnectedAccount(
            id=ConnectedAccountId(uuid4()), workspace_id=row["workspace_id"],
            network=NetworkId(_NETWORK), external_id=items[0]["id"],
            handle=str(snippet.get("customUrl", "")).lstrip("@"),
            display_name=str(snippet.get("title", "")), status=AccountStatus.CONNECTED,
            connected_at=self._now(), reply_window=ReplyWindow.NONE)
        saved = await self.config["store"].save_account(ctx, account)
        await self.save_refresh_token(ctx, saved or account.id, data.get("refresh_token", ""))
        return await self.config["store"].get_account(ctx, saved or account.id)

    async def save_refresh_token(self, ctx, account_id, refresh_token: str) -> None:
        """Seal the refresh token in the vault and keep its reference."""
        ref = await self.config["secrets"].put(
            ctx, f"youtube-refresh-{uuid4()}", SecretValue(refresh_token), purpose="network")
        await self._sql(
            ctx, "execute",
            "insert into youtube_tokens (id, tenant_id, account_id, refresh_ref)"
            " values (%s, %s, %s, %s) on conflict (tenant_id, account_id) do update set"
            " refresh_ref = excluded.refresh_ref, purge = false",
            (uuid4(), ctx.tenant_id, account_id, ref.id))

    async def disconnect(self, ctx, account_id):
        row = await self._token_row(ctx, account_id)
        if row is None:
            return
        await self._mark_purge(ctx, account_id)
        ref = _ref(row["refresh_ref"])
        value = await self.config["secrets"].resolve(ctx, ref)
        found = await self._http(
            ctx, "POST", self.config.get("revoke_url", _REVOKE),
            {"content-type": "application/x-www-form-urlencoded"},
            urlencode({"token": value.reveal()}).encode())
        if found.status not in (200, 400):
            raise ConfigError("Google did not take the revocation. لم تقبل Google سحب الموافقة.")
        await self.config["secrets"].delete(ctx, ref)

    # -- pure decisions -----------------------------------------------------

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId(_NETWORK), public_replies=True, public_posts=False,
            private_messages=False, edits=False, deletes=False, reply_window=None,
            extras={"intake": INTAKE})

    async def floors(self, ctx):
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, ("youtube.reply",), item.notes) for item in FLOORS)

    async def check(self, ctx, proposed):
        reader = self.config.get("settings")
        consent = False
        if reader is not None and ctx is not None:
            consent = await reader.value(ctx, "youtube.automation.consent") == "given"
        engaged = bool(getattr(proposed, "answered_kind", None))
        allowed = {"youtube.floor.consent": consent, "youtube.floor.engaged": engaged}
        return tuple(FloorVerdict(item.id, allowed[item.id]) for item in FLOORS)

    async def verify_webhook(self, headers, body):
        del headers, body
        return False

    async def accept_challenge(self, query):
        del query
        return None

    async def receive(self, headers, body):
        del headers, body
        return ()

    # -- what comments do not have -------------------------------------------

    async def conversation(self, ctx, account_id, external_id):
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        self._not_wired()

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        self._not_wired()
