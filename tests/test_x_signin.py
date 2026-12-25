"""Signing in with X, the app's bearer token, and X's webhook proofs. All names are made up.

The database here is a small stand-in that reads the statements the adapters send.
``test_schema_postgres.py`` is where the real tables are.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    CredentialsRefused, DeliveryNotStarted, DeliveryUnknown, NotWired, PolicyRefused,
    RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.modules.conversations.ports import AccountStatus
from kazsocial.modules.networks.x.adapters.app_bearer import AppBearerAuth
from kazsocial.modules.networks.x.adapters.oauth2_pkce import OAuth2PkceAuth
from kazsocial.modules.networks.x.adapters.webhooks import AccountActivityWebhooks, app_route_key
from kazsocial.modules.networks.x.ports import XActivityEventKind, XAuthKind
from kazsocial.modules.security.ports import OutboundResponse, SecretRef, SecretRefId, SecretValue

CALLBACK = "https://example.test/x/callback"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# -- the stand-ins --------------------------------------------------------------


class Database:
    """Single-table insert, select, update and ``on conflict`` as the adapters write them."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}
        self.statements: list[str] = []

    async def transaction(self, ctx, work, **_):
        return await work(_Session(self, ctx))


class _Session:
    def __init__(self, database: Database, ctx) -> None:
        self.db, self.ctx = database, ctx

    async def execute(self, sql, params=()):
        return len(self._run(sql, params))

    async def fetch_one(self, sql, params=()):
        rows = self._run(sql, params)
        return rows[0] if rows else None

    async def fetch_all(self, sql, params=()):
        return self._run(sql, params)

    async def fetch_value(self, sql, params=()):
        row = await self.fetch_one(sql, params)
        return None if row is None else next(iter(row.values()))

    def _run(self, sql, params):
        self.db.statements.append(sql)
        values = list(params)
        verb = sql.split()[0]
        if verb == "insert":
            table, columns, given = re.match(
                r"insert into (\w+) \((.*?)\) values \((.*?)\)", sql).groups()
            row = {}
            for column, item in zip(columns.split(", "), given.split(", ")):
                row[column] = values.pop(0) if item == "%s" else _literal(item)
            for column in ("status", "x_status", "last_failure_code", "revoked_at"):
                row.setdefault(column, {"status": "pending", "x_status": ""}.get(column))
            row["updated_at"] = _now()
            rows = self.db.tables.setdefault(table, [])
            conflict = re.search(r"on conflict \((.*?)\) do update set (.*)", sql)
            if conflict:
                keys = conflict.group(1).split(", ")
                for old in rows:
                    if all(old.get(key) == row.get(key) for key in keys):
                        for part in conflict.group(2).split(", "):
                            column, value = part.split(" = ")
                            old[column] = (
                                row.get(value[9:]) if value.startswith("excluded.")
                                else _literal(value))
                        return [old]
            rows.append(row)
            return [row]
        if verb == "select":
            columns, table, where = re.match(
                r"select (.*?) from (\w+) where (.*?)(?: for update)?$", sql).groups()
            stale = re.search(r"\(updated_at < now\(\) - interval '5 minutes'\) as stale", columns)
            found = self._where(table, where, values)
            if stale:
                columns = columns.replace(", " + stale.group(0), "")
            out = []
            for row in found:
                picked = {name: row.get(name) for name in columns.split(", ")} if columns != "1" else {"1": 1}
                if stale:
                    picked["stale"] = row["updated_at"] < _now() - timedelta(minutes=5)
                out.append(picked)
            return out
        assert verb == "update", sql
        table, sets, where, returning = re.match(
            r"update (\w+) set (.*?) where (.*?)(?: returning (.*))?$", sql).groups()
        changes = {}
        for part in sets.split(", "):
            column, value = part.split(" = ")
            changes[column] = (
                values.pop(0) if value == "%s" else _now() if value == "now()" else _literal(value))
        found = self._where(table, where, values)
        for row in found:
            row.update(changes)
            row["updated_at"] = _now()
        if returning:
            return [{name: row.get(name) for name in returning.split(", ")} for row in found]
        return found

    def _where(self, table, where, values):
        tests = []
        for part in where.split(" and "):
            if part.startswith("("):
                assert "last_failure_code" in part, part
                tests.append(lambda r: r["last_failure_code"] != "in_flight"
                             or r["updated_at"] < _now() - timedelta(minutes=5))
            elif part.endswith(" is null"):
                tests.append(lambda r, c=part[:-8]: r.get(c) is None)
            elif part == "expires_at > now()":
                tests.append(lambda r: r["expires_at"] > _now())
            else:
                column, value = part.split(" = ")
                wanted = values.pop(0) if value == "%s" else _literal(value)
                tests.append(lambda r, c=column, w=wanted: r.get(c) == w)
        return [row for row in self.db.tables.get(table, []) if all(t(row) for t in tests)]


def _literal(text):
    if text == "null":
        return None
    if text.isdigit():
        return int(text)
    return text.strip("'")


class Vault:
    def __init__(self) -> None:
        self.values: dict = {}

    async def put(self, ctx, name, value, *, purpose):
        ref = SecretRef(SecretRefId(uuid4()))
        self.values[ref.id] = value.reveal()
        return ref

    async def resolve(self, ctx, ref):
        return SecretValue(self.values[ref.id])

    async def resolve_accepted(self, ctx, ref):
        return (await self.resolve(ctx, ref),)

    async def delete(self, ctx, ref):
        self.values.pop(ref.id, None)


class Accounts:
    def __init__(self) -> None:
        self.rows: dict = {}

    async def save_account(self, ctx, account):
        for known in self.rows.values():
            if known.external_id == account.external_id:
                known.status, known.connected_at = account.status, account.connected_at
                return known.id
        self.rows[account.id] = SimpleNamespace(
            id=account.id, external_id=account.external_id, handle=account.handle,
            status=account.status, connected_at=account.connected_at, closed=False)
        return account.id

    async def get_account(self, ctx, account_id):
        return SimpleNamespace(**vars(self.rows[account_id]))

    async def require_sign_in(self, ctx, account_id, connected_at, *, withdrawn=False):
        self.rows[account_id].status = AccountStatus.NEEDS_REAUTH
        return True


class Routes:
    def __init__(self) -> None:
        self.rows: dict = {}

    async def add(self, ctx, kind, key):
        self.rows[(kind, key)] = ctx.tenant_id

    async def resolve(self, kind, key):
        return self.rows.get((kind, key))

    async def remove(self, ctx, kind, key):
        return self.rows.pop((kind, key), None) is not None


class Http:
    """Answers each address from a queue; an exception in the queue is raised."""

    def __init__(self) -> None:
        self.sent: list = []
        self.answers: dict[str, list] = {}

    def answer(self, path, status=200, **body):
        self.answers.setdefault(path, []).append((status, body))

    def fail(self, path, exc):
        self.answers.setdefault(path, []).append(exc)

    async def request(self, ctx, request):
        self.sent.append(request)
        await asyncio.sleep(0)
        item = self.answers[urlsplit(request.url).path].pop(0)
        if isinstance(item, BaseException):
            raise item
        return OutboundResponse(item[0], {}, json.dumps(item[1]).encode())


class World:
    def __init__(self) -> None:
        self.db, self.vault, self.accounts = Database(), Vault(), Accounts()
        self.routes, self.http = Routes(), Http()
        self.ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.MEMBER, uuid4()), trace_id="t",
            workspace_id=WorkspaceId(uuid4()))
        config = {
            "database": self.db, "secrets": self.vault, "store": self.accounts,
            "routes": self.routes, "http": self.http,
        }
        self.pkce = OAuth2PkceAuth(config)
        self.bearer = AppBearerAuth(config)
        self.hooks = AccountActivityWebhooks(config)
        self.app_id = uuid4()
        self.db.tables["x_apps"] = [{
            "id": self.app_id, "tenant_id": self.ctx.tenant_id, "status": "active",
            "client_id": "client-made-up", "client_secret_ref_id": self.secret("cs-made-up"),
            "consumer_key_ref_id": self.secret("ck"), "consumer_secret_ref_id": self.secret("cons"),
            "bearer_token_ref_id": None, "callback_urls": [CALLBACK],
        }]

    def secret(self, value):
        ref = uuid4()
        self.vault.values[ref] = value
        return ref

    async def start(self, **more):
        return await self.pkce.oauth2_authorize(
            self.ctx, self.app_id, CALLBACK, frozenset({"tweet.write"}), **more)

    def grant(self, user="1001", number=1):
        self.http.answer("/2/oauth2/token", access_token=f"access-{number}",
                         refresh_token=f"refresh-{number}", expires_in=7200, token_type="bearer",
                         scope="tweet.read users.read offline.access tweet.write")
        self.http.answer("/2/users/me", data={"id": user, "username": "made_up", "name": "Made Up"})

    async def connect(self, user="1001", number=1, **more):
        start = await self.start(**more)
        self.grant(user, number)
        callback = await self.pkce.parse_callback({"state": start.state, "code": "code-made-up"})
        await self.pkce.oauth2_exchange(self.ctx, callback)
        return next(a.id for a in self.accounts.rows.values() if a.external_id == user)

    def rows(self, table):
        return self.db.tables.get(table, [])


# -- sign-in ----------------------------------------------------------------


def test_the_state_and_verifier_are_not_kept_in_a_table() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        query = parse_qs(urlsplit(start.authorize_url).query)
        row = world.rows("x_auth_attempts")[0]
        verifier = world.vault.values[row["pkce_verifier_ref_id"]]
        assert row["state_hash"] == hashlib.sha256(start.state.encode()).digest()
        assert start.state not in str(row) and verifier not in str(row) + start.authorize_url
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        assert query["code_challenge"] == [challenge.decode().rstrip("=")]
        assert query["code_challenge_method"] == ["S256"] and query["state"] == [start.state]
        assert set(query["scope"][0].split()) == {
            "tweet.read", "tweet.write", "users.read", "offline.access"}
        assert await world.pkce.attempt_tenant(start.state) == world.ctx.tenant_id
        assert await world.pkce.attempt_tenant("another-state") is None

    asyncio.run(run())


def test_an_unlisted_callback_address_is_refused() -> None:
    async def run() -> None:
        world = World()
        with pytest.raises(PolicyRefused):
            await world.pkce.oauth2_authorize(
                world.ctx, world.app_id, "https://elsewhere.test/cb", frozenset())

    asyncio.run(run())


def test_a_state_works_once_and_tokens_stay_in_the_vault() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        world.grant()
        callback = await world.pkce.parse_callback({"state": start.state, "code": "c"})
        grant = await world.pkce.oauth2_exchange(world.ctx, callback)
        assert grant.x_user == "1001" and grant.kind is XAuthKind.OAUTH2_USER
        assert grant.access_ref.startswith("secret://")
        assert "access-1" not in str(world.db.tables) and "refresh-1" not in str(world.db.tables)
        assert world.http.sent[0].delivers_nothing is True
        with pytest.raises(PolicyRefused):
            await world.pkce.oauth2_exchange(world.ctx, callback)
        assert len(world.http.sent) == 2
        assert await world.pkce.attempt_tenant(start.state) is None

    asyncio.run(run())


def test_an_expired_state_is_refused_before_anything_is_sent() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        world.rows("x_auth_attempts")[0]["expires_at"] = _now() - timedelta(seconds=1)
        with pytest.raises(PolicyRefused):
            await world.pkce.oauth2_exchange(
                world.ctx, await world.pkce.parse_callback({"state": start.state, "code": "c"}))
        assert world.http.sent == []

    asyncio.run(run())


def test_signing_in_again_renews_and_another_account_is_refused() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        await world.connect(number=2, account_id=account)
        assert len(world.accounts.rows) == 1 and len(world.rows("x_tokens")) == 2
        assert "access-1" not in world.vault.values.values()
        with pytest.raises(PolicyRefused):
            await world.connect(user="2002", number=3, account_id=account)
        assert len(world.accounts.rows) == 1
        assert "access-3" not in world.vault.values.values()

    asyncio.run(run())


# -- refresh ------------------------------------------------------------------


def test_two_refreshes_at_once_send_one_request() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        world.http.answer("/2/oauth2/token", access_token="access-2", refresh_token="refresh-2",
                          expires_in=7200, scope="tweet.read")
        sent = len(world.http.sent)
        first, second = await asyncio.gather(
            world.pkce.oauth2_refresh(world.ctx, account),
            world.pkce.oauth2_refresh(world.ctx, account))
        assert len(world.http.sent) == sent + 1
        assert first.access_ref == second.access_ref
        assert "refresh-1" not in world.vault.values.values()

    asyncio.run(run())


@pytest.mark.parametrize("failure", [DeliveryUnknown("x"), RuntimeError("x"), 503, 400])
def test_a_refresh_that_may_have_happened_is_never_repeated(failure) -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        if isinstance(failure, int):
            world.http.answer("/2/oauth2/token", failure, error="invalid_request")
        else:
            world.http.fail("/2/oauth2/token", failure)
        with pytest.raises((DeliveryUnknown, CredentialsRefused)):
            await world.pkce.oauth2_refresh(world.ctx, account)
        sent = len(world.http.sent)
        with pytest.raises(CredentialsRefused):
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert len(world.http.sent) == sent
        assert world.accounts.rows[account].status is AccountStatus.NEEDS_REAUTH

    asyncio.run(run())


def test_a_refresh_that_never_left_may_run_again() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        world.http.fail("/2/oauth2/token", DeliveryNotStarted("x"))
        with pytest.raises(DeliveryNotStarted):
            await world.pkce.oauth2_refresh(world.ctx, account)
        world.http.answer("/2/oauth2/token", access_token="access-2", refresh_token="refresh-2",
                          expires_in=7200)
        await world.pkce.oauth2_refresh(world.ctx, account)
        assert world.accounts.rows[account].status is AccountStatus.CONNECTED

    asyncio.run(run())


def test_another_process_holding_the_claim_stops_a_second_refresh() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        row = next(r for r in world.rows("x_tokens") if r["kind"] == "oauth2_refresh")
        row["last_failure_code"] = "in_flight"
        sent = len(world.http.sent)
        with pytest.raises(RefusedBeforeEffect) as busy:
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert busy.value.reason == "refresh_in_progress"
        row["updated_at"] = _now() - timedelta(minutes=6)
        with pytest.raises(CredentialsRefused):
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert len(world.http.sent) == sent

    asyncio.run(run())


def test_the_header_is_only_for_x_and_revoke_ends_the_tokens() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        header = await world.pkce.authorization_header(
            world.ctx, account, XAuthKind.OAUTH2_USER, "GET", "https://api.x.com/2/users/me", {})
        assert header == "Bearer access-1"
        with pytest.raises(PolicyRefused):
            await world.pkce.authorization_header(
                world.ctx, account, XAuthKind.OAUTH2_USER, "GET", "https://api.x.com.test/2", {})
        world.http.answer("/2/oauth2/revoke", revoked=True)
        world.http.answer("/2/oauth2/revoke", revoked=True)
        await world.pkce.oauth2_revoke(world.ctx, account)
        assert not {"access-1", "refresh-1"} & set(world.vault.values.values())
        assert all(row["revoked_at"] for row in world.rows("x_tokens"))

    asyncio.run(run())


def test_the_oauth1_methods_stay_unwired() -> None:
    async def run() -> None:
        with pytest.raises(NotWired):
            await World().pkce.oauth1_sign(None, None, "GET", "u", {})

    asyncio.run(run())


# -- the app's bearer token ----------------------------------------------------


def test_the_bearer_token_is_fetched_once_and_invalidated() -> None:
    async def run() -> None:
        world = World()
        world.http.answer("/oauth2/token", token_type="bearer", access_token="bearer-made-up")
        ref = await world.bearer.app_bearer(world.ctx, world.app_id)
        assert await world.bearer.app_bearer(world.ctx, world.app_id) == ref
        assert len(world.http.sent) == 1
        assert world.http.sent[0].body == b"grant_type=client_credentials"
        basic = base64.b64encode(b"ck:cons").decode()
        assert world.http.sent[0].headers["authorization"] == f"Basic {basic}"
        world.http.answer("/oauth2/invalidate_token", access_token="bearer-made-up")
        await world.bearer.app_bearer_invalidate(world.ctx, world.app_id)
        assert world.rows("x_apps")[0]["bearer_token_ref_id"] is None
        assert "bearer-made-up" not in world.vault.values.values()

    asyncio.run(run())


# -- webhooks -------------------------------------------------------------------


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


async def _hooked() -> World:
    world = World()
    await world.routes.add(world.ctx, "network_webhook", app_route_key(world.app_id))
    return world


def test_the_crc_answer_and_only_a_crc_token_is_signed() -> None:
    async def run() -> None:
        world = await _hooked()
        token = "a" * 48
        answer = await world.hooks.answer_crc(world.app_id, token)
        assert answer == _sign("cs-made-up", token.encode())
        for forged in ('{"for_user_id":"1"}', "a" * 47, "a" * 48 + "\n"):
            with pytest.raises(PolicyRefused):
                await world.hooks.answer_crc(world.app_id, forged)
        with pytest.raises(PolicyRefused):
            await world.hooks.answer_crc(uuid4(), token)

    asyncio.run(run())


def test_the_signature_covers_the_raw_body() -> None:
    async def run() -> None:
        world = await _hooked()
        body = b'{"for_user_id": "1001",  "follow_events": [{"type": "follow"}]}'
        new = {"X-Twitter-Webhooks-Signature-OAuth2": _sign("cs-made-up", body)}
        old = {"x-twitter-webhooks-signature": _sign("cons", body)}
        assert await world.hooks.verify_signature(world.app_id, new, body)
        assert await world.hooks.verify_signature(world.app_id, old, body)
        assert not await world.hooks.verify_signature(world.app_id, new, body + b" ")
        assert not await world.hooks.verify_signature(world.app_id, {}, body)
        # A wrong new header is not rescued by a good old one.
        both = {**old, "X-Twitter-Webhooks-Signature-OAuth2": "sha256=AAAA"}
        assert not await world.hooks.verify_signature(world.app_id, both, body)
        with pytest.raises(PolicyRefused):
            await world.hooks.parse_events(world.app_id, {}, b"not even json")

    asyncio.run(run())


def test_both_delivery_shapes_are_parsed() -> None:
    async def run() -> None:
        world = await _hooked()

        async def parse(payload):
            body = json.dumps(payload).encode()
            headers = {"X-Twitter-Webhooks-Signature-OAuth2": _sign("cs-made-up", body)}
            return await world.hooks.parse_events(world.app_id, headers, body)

        old = await parse({"for_user_id": "1001", "follow_events": [{"type": "unfollow"}],
                           "tweet_create_events": [{"id_str": "5"}]})
        assert {(e.kind, e.for_user, e.event_id) for e in old} == {
            (XActivityEventKind.UNFOLLOW, "1001", ""), (XActivityEventKind.POST_CREATE, "1001", "5")}
        revoke = await parse({"user_event": {"revoke": {"source": {"user_id": "1001"}}}})
        assert [(e.kind, e.for_user) for e in revoke] == [(XActivityEventKind.USER_REVOKE, "1001")]
        new = await parse({"data": {"event_uuid": "9", "event_type": "post.mention.create",
                                    "filter": {"user_id": "1001"}, "payload": {"id": "6"}}})
        assert [(e.kind, e.for_user, e.event_id) for e in new] == [
            (XActivityEventKind.POST_CREATE, "1001", "9")]

    asyncio.run(run())
