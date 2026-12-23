"""The Reddit adapter: poll the inbox, watch for edits and deletions, reply.

Reddit's address, field names and limits used here are recalled from memory.
Its documentation refused automated reading on 23 December 2026: confirm them
against the platform before a real account is connected.
"""

from __future__ import annotations

import base64
import json
import re
import time
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from uuid import UUID, uuid4

from kazmax.kernel.base import Adapter
from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError, RefusedBeforeEffect
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import (
    AccountStatus, EventEffect, FetchResult, FloorVerdict, NetworkCapabilities, NetworkFloor,
    NetworkId, NetworkPort, ReceivedInteraction, Visibility, is_opt_out,
)
from kazmax.modules.security.ports import OutboundRequest, SecretRef, SecretValue, parse_secret_uri
from kazmax_reddit_network.kinds import ENGAGED_KINDS, FLOORS, INTAKE
from kazmax_reddit_network.ports import RedditPort

_NETWORK = NetworkId("reddit.network")
_API = "https://oauth.reddit.com"
_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
_PAGE = 100
_MAX_PAGES = 10
#: An item can reach the inbox after a newer one, so look back this far.
_OVERLAP_S = 900.0
_INBOX_TYPES = {
    "username_mention": "reddit.mention",
    "comment_reply": "reddit.comment_reply",
    "post_reply": "reddit.comment_reply",
}
_GONE_BODIES = ("[deleted]", "[removed]")
_DISCLOSURE = {
    "en": "\n\n---\nThis is an automated account.",
    "ar": "\n\n---\nهذا حساب آلي.",
}


def _say(english: str, arabic: str, reason: str, not_before: datetime | None = None):
    return RefusedBeforeEffect(f"{english} {arabic}", reason=reason, not_before=not_before)


def _ref(value: object) -> SecretRef:
    return parse_secret_uri(f"secret://{value}")


def _header(headers: Mapping[str, str], name: str) -> float | None:
    for key, value in headers.items():
        if key.lower() == name:
            try:
                return float(value)
            except (TypeError, ValueError):
                return None
    return None


class _CheckVault:
    """Only for the module check, whose own vault stand-in cannot store a secret."""

    async def put(self, ctx, name, value, *, purpose):
        return SecretRef(uuid4())

    async def resolve(self, ctx, ref):
        return SecretValue("made-up")

    async def delete(self, ctx, ref):
        return None


class RedditNetwork(Adapter, NetworkPort, RedditPort):
    """Reddit through its OAuth Data API."""

    option_id = "reddit.network"
    runtime_needs = {"store": ("get_account", "get_person", "save_account")}
    EVENT_EFFECTS = {"reddit.deleted": EventEffect.DELETES}

    @classmethod
    def for_check(cls):
        return {
            "reddit.client_id": "made-up-client", "reddit.user_agent": "kazmax-check/0.1",
            "secrets": _CheckVault(),
        }

    # -- pure answers ---------------------------------------------------------

    async def verify_webhook(self, headers, body):
        """Reddit sends no webhook, so nothing verifies."""
        del headers, body
        return False

    async def accept_challenge(self, query):
        del query
        return None

    async def receive(self, headers, body):
        del headers, body
        return ()

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=_NETWORK, public_replies=True, max_text_length=10000,
            extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(NetworkFloor(item.id, item.title, ("reddit.reply",), item.notes) for item in FLOORS)

    async def check(self, ctx, proposed):
        kind = getattr(proposed, "answered_kind", None)
        engaged = (
            getattr(proposed, "action", "") in ("reddit.reply", "conversations.reply")
            and getattr(proposed, "interaction_id", None) is not None
            and kind in ENGAGED_KINDS
        )
        verdicts = {
            "reddit.floor.engaged_first": engaged,
            "reddit.floor.opted_out": await self._not_opted_out(ctx, proposed),
        }
        refusals = {
            "reddit.floor.engaged_first": Bilingual(
                "Reddit replies answer only a person who engaged first.",
                "لا يرد على ريديت إلا على من بادر بالتفاعل."),
            "reddit.floor.opted_out": Bilingual(
                "This person asked us to stop, or that could not be read.",
                "طلب هذا الشخص التوقف، أو تعذّرت قراءة ذلك."),
        }
        return tuple(
            FloorVerdict(item.id, verdicts[item.id], None if verdicts[item.id] else refusals[item.id])
            for item in FLOORS
        )

    async def _not_opted_out(self, ctx, proposed) -> bool:
        store, database = self.config.get("store"), self.config.get("database")
        person_id = getattr(proposed, "person_id", None)
        if store is None or database is None or person_id is None:
            return False
        person = await store.get_person(ctx, person_id)
        if person is None:
            return False
        return not await self._is_opted_out(ctx, person.account_id, person.external_user_id)

    # -- plumbing --------------------------------------------------------------

    def _now(self) -> float:
        return float(self.config.get("now") or time.time())

    async def _rows(self, ctx, sql, params=()):
        async def work(session):
            return await session.fetch_all(sql, params)

        return await self.config["database"].read(ctx, work)

    async def _write(self, ctx, sql, params=()):
        async def work(session):
            return await session.execute(sql, params)

        return await self.config["database"].transaction(ctx, work)

    async def _is_opted_out(self, ctx, account_id, user: str) -> bool:
        return bool(await self._rows(
            ctx, "select id from reddit_opted_out where account_id = %s and external_id = %s",
            (account_id, user)))

    async def _opt_out(self, ctx, account_id, user: str) -> None:
        if user:
            await self._write(
                ctx, "insert into reddit_opted_out (tenant_id, account_id, external_id) "
                "values (%s, %s, %s) on conflict do nothing", (ctx.tenant_id, account_id, user))

    async def save_credentials(self, ctx, account_id, client_secret, refresh_token):
        vault = self.config["secrets"]
        secret = await vault.put(ctx, f"reddit-client-{account_id}", client_secret, purpose="network")
        refresh = await vault.put(ctx, f"reddit-refresh-{account_id}", refresh_token, purpose="network")
        await self._write(
            ctx, "insert into reddit_tokens (tenant_id, account_id, client_secret_ref, refresh_token_ref) "
            "values (%s, %s, %s, %s) on conflict (tenant_id, account_id) do update set "
            "client_secret_ref = excluded.client_secret_ref, "
            "refresh_token_ref = excluded.refresh_token_ref, access_token_ref = null, expires_at = null",
            (ctx.tenant_id, account_id, secret.id, refresh.id))

    async def _call(self, ctx, account_id, method: str, url: str, headers, body: bytes | None = None):
        """One request, after the rate limit. Keeps what the headers say."""
        limits = self.__dict__.setdefault("_blocked", {})
        key = (ctx.tenant_id, account_id)
        until = limits.get(key, 0.0)
        if self._now() < until:
            raise _say("Reddit's rate limit is used up.", "استُنفد حد معدل ريديت.", "rate_limited",
                       datetime.fromtimestamp(until, timezone.utc))
        agent = self.config.get("reddit.user_agent")
        if not agent:
            raise _say("No User-Agent is configured for Reddit.", "لم يُضبط معرّف العميل لريديت.",
                       "not_configured")
        response = await self.config["http"].request(ctx, OutboundRequest(
            method=method, url=url, headers={"user-agent": str(agent), **headers}, body=body,
            timeout_s=float(self.config.get("timeout_s", 30.0)),
            allow_private=bool(self.config.get("allow_private", False)),
            allow_http=url.startswith("http://127.0.0.1"),
        ))
        remaining = _header(response.headers, "x-ratelimit-remaining")
        reset = _header(response.headers, "x-ratelimit-reset")
        retry = _header(response.headers, "retry-after")
        if response.status == 429:
            limits[key] = self._now() + (retry or reset or 60.0)
        elif remaining is not None and remaining < 1 and reset:
            limits[key] = self._now() + reset
        return response

    async def _token(self, ctx, account_id) -> str:
        """The access token from the vault, renewed a minute before it ends."""
        store = self.config.get("secrets")
        rows = await self._rows(
            ctx, "select client_secret_ref, refresh_token_ref, access_token_ref, expires_at "
            "from reddit_tokens where account_id = %s", (account_id,))
        if store is None or not rows:
            raise _say("This Reddit account has no credentials.", "لا بيانات دخول لهذا الحساب.",
                       "not_connected")
        row = rows[0]
        if row.get("access_token_ref") and (row.get("expires_at") or 0) > self._now() + 60:
            return (await store.resolve(ctx, _ref(row["access_token_ref"]))).reveal()
        client_id = self.config.get("reddit.client_id")
        if not client_id:
            raise _say("No Reddit client id is configured.", "لم يُضبط معرف تطبيق ريديت.",
                       "not_configured")
        secret = (await store.resolve(ctx, _ref(row["client_secret_ref"]))).reveal()
        refresh = (await store.resolve(ctx, _ref(row["refresh_token_ref"]))).reveal()
        base = self.config.get("base_url")
        url = self.config.get("reddit.token_url") or (
            f"{base}/api/v1/access_token" if base else _TOKEN_URL)
        basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        response = await self._call(
            ctx, account_id, "POST", url,
            {"authorization": f"Basic {basic}", "content-type": "application/x-www-form-urlencoded"},
            urlencode({"grant_type": "refresh_token", "refresh_token": refresh}).encode())
        answer = self._json(response.body)
        token = answer.get("access_token")
        if response.status != 200 or not token:
            if response.status in (400, 401, 403):
                await self._needs_reauth(ctx, account_id)
            raise _say("Reddit did not renew the access token.", "لم يجدّد ريديت رمز الدخول.",
                       "could_not_tell")
        expires = self._now() + float(answer.get("expires_in") or 3600)
        ref = await store.put(
            ctx, f"reddit-access-{account_id}-{uuid4().hex}", SecretValue(token), purpose="network")
        await self._write(
            ctx, "update reddit_tokens set access_token_ref = %s, expires_at = %s where account_id = %s",
            (ref.id, expires, account_id))
        if row.get("access_token_ref"):
            await store.delete(ctx, _ref(row["access_token_ref"]))
        return token

    async def _needs_reauth(self, ctx, account_id) -> None:
        from dataclasses import replace

        store = self.config.get("store")
        if store is not None:
            account = await store.get_account(ctx, account_id)
            if account is not None:
                await store.save_account(ctx, replace(account, status=AccountStatus.NEEDS_REAUTH))

    @staticmethod
    def _json(body: bytes) -> dict:
        try:
            value = json.loads(body)
        except (ValueError, TypeError):
            return {}
        return value if isinstance(value, dict) else {}

    async def _get(self, ctx, account_id, path: str, query: dict) -> list[dict]:
        """One listing: the ``data`` of each child, its kind added as ``_kind``."""
        token = await self._token(ctx, account_id)
        base = self.config.get("base_url") or _API
        response = await self._call(
            ctx, account_id, "GET", f"{base}{path}?{urlencode({**query, 'raw_json': 1})}",
            {"authorization": f"bearer {token}"})
        data = self._json(response.body).get("data")
        if response.status == 401:
            await self._write(ctx, "update reddit_tokens set expires_at = null where account_id = %s",
                              (account_id,))
        if response.status != 200 or not isinstance(data, dict):
            raise _say(f"Reddit answered {response.status}.", f"أجاب ريديت بالرمز {response.status}.",
                       "rate_limited" if response.status == 429 else "could_not_tell")
        return [{**item.get("data", {}), "_kind": item.get("kind")} for item in data.get("children", [])]

    async def _info(self, ctx, account_id, names: list[str]) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for start in range(0, len(names), _PAGE):
            for item in await self._get(
                    ctx, account_id, "/api/info", {"id": ",".join(names[start:start + _PAGE])}):
                found[item.get("name", "")] = item
        return found

    # -- intake ----------------------------------------------------------------

    async def fetch_new(self, ctx, account_id, cursor):
        account = await self.config["store"].get_account(ctx, account_id)
        if account is None:
            return FetchResult(interactions=(), cursor=cursor)
        state = self._json(cursor.encode()) if cursor else {}
        seq = int(state.get("seq", 0))
        connected = getattr(account, "connected_at", None)  # the check's stand-in has none
        since = connected.timestamp() if connected else 0.0
        mark = max(float(state.get("mark", since)), since)
        await self._confirm(ctx, account_id, seq)

        listed, newest = await self._inbox(ctx, account_id, max(mark - _OVERLAP_S, since))
        watched = {
            row["external_id"]: row for row in await self._rows(
                ctx, "select external_id, kind, edited_at, next_seq, gone from reddit_watched "
                "where account_id = %s", (account_id,))
        }
        fresh = [
            item for item in listed
            if item["name"] not in watched or watched[item["name"]]["next_seq"] is not None
        ]
        again = [
            row["external_id"] for row in await self._rows(
                ctx, "select external_id from reddit_watched where account_id = %s "
                "order by next_seq nulls last, checked_at limit %s", (account_id, _PAGE))
        ]
        names = list(dict.fromkeys([item["name"] for item in fresh if item["_kind"] == "t1"] + again))
        info = await self._info(ctx, account_id, names) if names else {}

        out: list[ReceivedInteraction] = []
        for item in sorted(fresh, key=lambda entry: entry.get("created_utc", 0)):
            if item["_kind"] == "t4":  # a private message is read only for the opt-out word
                if is_opt_out(str(item.get("body", ""))):
                    await self._opt_out(ctx, account_id, str(item.get("author_fullname", "")))
                continue
            current = info.get(item["name"])
            if current is None or self._gone(current):
                continue
            made = await self._interaction(ctx, account, item["name"], _INBOX_TYPES[item["type"]], current)
            if made is None:
                continue
            out.append(made)
            await self._write(
                ctx, "insert into reddit_watched (tenant_id, account_id, external_id, kind, "
                "next_edited_at, next_seq, checked_at) values (%s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, account_id, external_id) do update set "
                "next_seq = excluded.next_seq, next_edited_at = excluded.next_edited_at",
                (ctx.tenant_id, account_id, item["name"], made.kind,
                 current.get("edited") or None, seq + 1, self._now()))
        sent = {made.external_id for made in out}
        for name in again:
            row = watched.get(name)
            if row is None:
                continue
            current = info.get(name)
            await self._write(
                ctx, "update reddit_watched set checked_at = %s where account_id = %s and external_id = %s",
                (self._now(), account_id, name))
            if current is None or row["gone"] or self._gone(current):
                out.append(ReceivedInteraction(
                    network=_NETWORK, external_account_id=account.external_id, kind="reddit.deleted",
                    external_id=name, external_user_id="",
                    occurred_at=datetime.fromtimestamp(self._now(), timezone.utc),
                    visibility=Visibility.PUBLIC))
                await self._write(
                    ctx, "update reddit_watched set gone = true, next_seq = %s "
                    "where account_id = %s and external_id = %s", (seq + 1, account_id, name))
                continue
            edited = float(current.get("edited") or 0)
            if name not in sent and edited > float(row["edited_at"] or 0):
                made = await self._interaction(
                    ctx, account, name, row["kind"], current, edited_at=edited, keep_opted_out=True)
                if made is not None:
                    out.append(made)
                    await self._write(
                        ctx, "update reddit_watched set next_edited_at = %s, next_seq = %s "
                        "where account_id = %s and external_id = %s", (edited, seq + 1, account_id, name))
        next_cursor = json.dumps({"mark": max(mark, newest), "seq": seq + 1})
        return FetchResult(interactions=tuple(out), cursor=next_cursor)

    async def _confirm(self, ctx, account_id, seq: int) -> None:
        """A cursor numbered *seq* was stored, so every report it carried was too."""
        await self._write(
            ctx, "delete from reddit_watched where account_id = %s and gone and next_seq <= %s",
            (account_id, seq))
        await self._write(
            ctx, "update reddit_watched set edited_at = coalesce(next_edited_at, edited_at), "
            "next_edited_at = null, next_seq = null where account_id = %s and next_seq <= %s",
            (account_id, seq))

    async def _inbox(self, ctx, account_id, floor: float) -> tuple[list[dict], float]:
        """Inbox items created at or after *floor*, newest page first."""
        found: list[dict] = []
        newest = 0.0
        after = None
        for _ in range(_MAX_PAGES):
            query = {"limit": _PAGE, **({"after": after} if after else {})}
            page = await self._get(ctx, account_id, "/message/inbox", query)
            for item in page:
                created = float(item.get("created_utc", 0))
                newest = max(newest, created)
                wanted = item["_kind"] == "t4" or (
                    item["_kind"] == "t1" and item.get("type") in _INBOX_TYPES)
                if created >= floor and wanted:
                    found.append(item)
            if len(page) < _PAGE or float(page[-1].get("created_utc", 0)) < floor:
                break
            after = page[-1]["name"]
        return found, newest

    @staticmethod
    def _gone(item: dict) -> bool:
        return item.get("body") in _GONE_BODIES or item.get("author") == "[deleted]"

    async def _interaction(self, ctx, account, name, kind, item, *, edited_at=None, keep_opted_out=False):
        """The record for one comment, or None when nobody should answer it."""
        author, user = str(item.get("author", "")), str(item.get("author_fullname", ""))
        text = str(item.get("body", ""))
        if not user or author.lower() in (account.handle.lower(), "automoderator"):
            return None
        said = re.sub(rf"^\s*/?u/{re.escape(account.handle)}[\s,:!.-]*", "", text, flags=re.I)
        if is_opt_out(said):
            await self._opt_out(ctx, account.id, user)
        if not keep_opted_out and await self._is_opted_out(ctx, account.id, user):
            return None
        return ReceivedInteraction(
            network=_NETWORK, external_account_id=account.external_id, kind=kind, external_id=name,
            external_user_id=user, handle=author, text=text, visibility=Visibility.PUBLIC,
            occurred_at=datetime.fromtimestamp(float(item.get("created_utc", 0)), timezone.utc),
            conversation_external_id=item.get("link_id"),
            in_reply_to_external_id=item.get("parent_id"),
            edited_at=datetime.fromtimestamp(edited_at, timezone.utc) if edited_at else None)

    # -- sending ---------------------------------------------------------------

    def _covered(self, permit, ctx, account_id) -> bool:
        tenant = getattr(ctx, "tenant_id", None)
        if not isinstance(permit, Permit) or tenant is None:
            return False
        action = getattr(permit, "action", "")
        return action in ("reddit.reply", "conversations.reply") and permit.allows(
            tenant, action, "reddit.network", str(account_id), datetime.now(timezone.utc))

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        given = getattr(content, "extras", {}).get("effect_id")
        effect = UUID(str(given)) if given else uuid4()

        def refused(detail: str) -> EffectResult:
            return EffectResult(outcome=Outcome.REFUSED, effect_id=effect, detail=detail)

        if not self._covered(permit, ctx, account_id):
            return refused("no permit covers this reply / لا تصريح يغطي هذا الرد")
        language = "ar" if str(getattr(content, "language", "")).startswith("ar") else "en"
        text = content.text + _DISCLOSURE[language]
        settings = self.config.get("settings")
        if settings is None:
            raise _say("The length limit is unknown.", "حد الطول غير معروف.", "could_not_tell")
        if len(text) > await settings.value(ctx, "reddit.reply.max_chars"):
            raise _say("The reply is longer than your organisation allows.",
                       "الرد أطول مما تسمح به جهتك.", "reply_too_long")
        parent = str(in_reply_to_external_id)
        current = (await self._info(ctx, account_id, [parent])).get(parent)
        if current is None or self._gone(current):
            return refused("the comment is gone / التعليق لم يعد موجودا")
        if await self._is_opted_out(ctx, account_id, str(current.get("author_fullname", ""))):
            return refused("the person opted out / طلب الشخص التوقف")
        token = await self._token(ctx, account_id)
        base = self.config.get("base_url") or _API
        await self._write(
            ctx, "insert into reddit_sends (id, tenant_id, account_id, external_id) "
            "values (%s, %s, %s, %s) on conflict do nothing", (effect, ctx.tenant_id, account_id, parent))
        unknown = EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect,
                               detail="no usable answer from Reddit / لا جواب يعتمد من ريديت")
        try:
            response = await self._call(
                ctx, account_id, "POST", f"{base}/api/comment",
                {"authorization": f"bearer {token}", "content-type": "application/x-www-form-urlencoded"},
                urlencode({"api_type": "json", "thing_id": parent, "text": text}, quote_via=quote).encode())
        except ConfigError:
            return unknown
        until = self.__dict__.get("_blocked", {}).get((ctx.tenant_id, account_id))
        not_before = datetime.fromtimestamp(until, timezone.utc) if until else None
        if response.status == 429:
            raise _say("Reddit's rate limit is used up.", "استُنفد حد معدل ريديت.",
                       "rate_limited", not_before)
        if response.status == 401:
            await self._write(ctx, "update reddit_tokens set expires_at = null where account_id = %s",
                              (account_id,))
            raise _say("Reddit refused the access token.", "رفض ريديت رمز الدخول.", "could_not_tell")
        if 400 <= response.status < 500:
            return refused(f"Reddit answered {response.status} / رفض ريديت")
        answer = self._json(response.body).get("json")
        if response.status != 200 or not isinstance(answer, dict):
            return unknown
        errors = [str(entry[0]) for entry in answer.get("errors") or [] if entry]
        if "RATELIMIT" in errors:
            raise _say("Reddit asks us to wait.", "يطلب ريديت الانتظار.", "rate_limited",
                       not_before or datetime.now(timezone.utc) + timedelta(minutes=10))
        if errors:
            return refused(", ".join(errors)[:200])
        try:
            name = answer["data"]["things"][0]["data"]["name"]
        except (KeyError, IndexError, TypeError):
            return unknown
        return EffectResult(outcome=Outcome.DONE, effect_id=effect, external_id=name)

    async def reconcile(self, ctx, account_id, effect_id):
        """Only reads. Reddit takes no idempotency key, so look for our answer to that comment."""
        rows = await self._rows(
            ctx, "select external_id from reddit_sends where id = %s and account_id = %s",
            (effect_id, account_id))
        if not rows:  # the row is written before the request, so nothing left
            return EffectResult(outcome=Outcome.REFUSED, effect_id=effect_id, detail="never sent")
        account = await self.config["store"].get_account(ctx, account_id)
        if account is None:
            return EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id)
        for item in await self._get(
                ctx, account_id, f"/user/{quote(account.handle)}/comments", {"limit": _PAGE}):
            if item.get("parent_id") == rows[0]["external_id"]:
                return EffectResult(outcome=Outcome.DONE, effect_id=effect_id,
                                    external_id=item.get("name"))
        return EffectResult(outcome=Outcome.UNKNOWN, effect_id=effect_id)

    # -- not offered -----------------------------------------------------------

    async def conversation(self, ctx, account_id, external_id):
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        self._not_wired()

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        self._not_wired()
