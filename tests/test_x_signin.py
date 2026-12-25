"""Signing in with X, the app's bearer token, and X's webhook proofs. All names are made up.

The database here is a small stand-in that reads the statements the adapters send.
``test_schema_postgres.py`` is where the real tables are.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import hmac
import inspect
import json
import re
import socket
import textwrap
import types
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    CredentialsRefused, DeliveryNotStarted, DeliveryUnknown, NotWired,
    PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.modules.conversations.ports import AccountStatus
from kazsocial.modules.networks.x.adapters.app_bearer import AppBearerAuth
from kazsocial.modules.networks.x.adapters.oauth2_pkce import OAuth2PkceAuth
from kazsocial.modules.networks.x.adapters.records import PostgresXAccountRecords
from kazsocial.modules.networks.x.adapters.webhooks import AccountActivityWebhooks, app_route_key
from kazsocial.modules.networks.x.ports import (
    XAccountStatus, XActivityEventKind, XApiPlan, XAppKind, XAppRecord, XAuthAttemptStatus,
    XAuthKind,
)
from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

CALLBACK = "https://example.test/x/callback"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    # Not socket.connect: the event loop on Windows connects a pipe to itself.
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the sign-in test looked up a host")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def _xdk():
    return pytest.importorskip("xdk", reason="xdk is not installed (xdk==0.19.0).")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# -- the stand-ins --------------------------------------------------------------


class Database:
    """Single-table statements, as the adapters write them."""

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
        if sql.startswith("select pg_advisory_xact_lock"):
            return [{}]
        values = list(params)
        verb = sql.split()[0]
        if verb == "insert":
            table, columns, given = re.match(
                r"insert into (\w+) \((.*?)\) values \((.*?)\)", sql).groups()
            row = {}
            for column, item in zip(columns.split(", "), given.split(", ")):
                row[column] = values.pop(0) if item == "%s" else _literal(item)
            row["created_at"] = _now()
            if table == "x_apps":
                row.setdefault("status", "active")
            rows = self.db.tables.setdefault(table, [])
            conflict = re.search(r"on conflict \((.*?)\) do update set (.*)", sql)
            if conflict:
                keys = conflict.group(1).split(", ")
                for old in rows:
                    if all(old.get(key) == row.get(key) for key in keys):
                        for part in conflict.group(2).split(", "):
                            column, value = part.split(" = ")
                            old[column] = row.get(value.removeprefix("excluded."))
                        return [old]
            rows.append(row)
            return [row]
        if verb == "select":
            columns, table, where = re.match(
                r"select (.*?) from (\w+) where (.*?)(?: order by \w+)?(?: for update)?$",
                sql).groups()
            return [{name: row.get(name) for name in columns.split(", ")}
                    for row in self._where(table, where, values)]
        if verb == "delete":
            table, where = re.match(r"delete from (\w+) where (.*)", sql).groups()
            gone = self._where(table, where, values)
            self.db.tables[table] = [r for r in self.db.tables.get(table, []) if r not in gone]
            if table == "x_account_details":
                ids = {row["id"] for row in gone}
                self.db.tables["x_tokens"] = [
                    r for r in self.db.tables.get("x_tokens", []) if r["x_account_id"] not in ids]
            return gone
        assert verb == "update", sql
        table, sets, where = re.match(r"update (\w+) set (.*?) where (.*)", sql).groups()
        changes = []
        for column, value in re.findall(r"(\w+) = (coalesce\(%s, \w+\)|%s|now\(\)|null|'\w*')", sets):
            if value == "%s":
                changes.append((column, values.pop(0), False))
            elif value.startswith("coalesce"):
                changes.append((column, values.pop(0), True))
            else:
                changes.append((column, _now() if value == "now()" else _literal(value), False))
        found = self._where(table, where, values)
        for row in found:
            for column, value, keep in changes:
                if not (keep and value is None):
                    row[column] = value
        return found

    def _where(self, table, where, values):
        tests = []
        for part in where.split(" and "):
            if part.endswith(" is null"):
                tests.append(lambda r, c=part[:-8]: r.get(c) is None)
            elif part == "expires_at > now()":
                tests.append(lambda r: r["expires_at"] > _now())
            elif part.endswith(" < %s"):
                limit = values.pop(0)
                tests.append(lambda r, c=part[:-5], w=limit: r.get(c) is not None and r[c] < w)
            else:
                column, value = part.split(" = ")
                wanted = values.pop(0) if value == "%s" else _literal(value)
                tests.append(lambda r, c=column, w=wanted: r.get(c) == w)
        return [row for row in self.db.tables.get(table, []) if all(t(row) for t in tests)]


def _literal(text):
    if text == "null":
        return None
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
    """``conv_accounts`` as the conversation store answers it."""

    def __init__(self, database: Database) -> None:
        self.db = database
        self.db.tables["conv_accounts"] = []

    @property
    def rows(self) -> dict:
        return {row["id"]: self._read(row) for row in self.db.tables["conv_accounts"]}

    @staticmethod
    def _read(row):
        return SimpleNamespace(**{**row, "status": AccountStatus(row["status"])})

    async def save_account(self, ctx, account):
        for row in self.db.tables["conv_accounts"]:
            if row["external_id"] == account.external_id:
                row["status"], row["connected_at"] = str(account.status), account.connected_at
                return row["id"]
        self.db.tables["conv_accounts"].append({
            "id": account.id, "tenant_id": ctx.tenant_id, "network": "x.network",
            "workspace_id": account.workspace_id, "external_id": account.external_id,
            "handle": account.handle, "status": str(account.status),
            "connected_at": account.connected_at, "closed": False})
        return account.id

    async def get_account(self, ctx, account_id):
        return self.rows[account_id]

    async def require_sign_in(self, ctx, account_id, connected_at, *, withdrawn=False):
        for row in self.db.tables["conv_accounts"]:
            if row["id"] == account_id and row["status"] == "connected":
                row["status"] = "needs_reauth"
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


class Session:
    """The stand-in for the session X's SDK sends through. Nothing is opened."""

    def __init__(self, x: "X", delivers_nothing: bool) -> None:
        self.x, self.delivers_nothing = x, delivers_nothing

    def post(self, url, data=None, headers=None, auth=None, timeout=None, allow_redirects=True):
        return self._answer("POST", url, data, headers, auth, timeout, allow_redirects)

    def get(self, url, params=None, headers=None, timeout=None):
        return self._answer("GET", url, params, headers, None, timeout, True)

    def _answer(self, method, url, data, headers, auth, timeout, allow_redirects):
        import requests

        self.x.sent.append(SimpleNamespace(
            method=method, url=url, data=data, headers=dict(headers or {}), auth=auth,
            timeout=timeout, allow_redirects=allow_redirects,
            delivers_nothing=self.delivers_nothing))
        item = self.x.answers[urlsplit(url).path].pop(0)
        if isinstance(item, BaseException):
            raise item
        response = requests.Response()
        response.status_code, response.url = item[0], url
        response._content = json.dumps(item[1]).encode()
        return response

    def close(self) -> None:
        pass


class X:
    """The injected factory of ``xdk.Client``, and what X answers, per path, in turn."""

    def __init__(self) -> None:
        self.sent: list = []
        self.answers: dict[str, list] = {}

    def answer(self, path, status=200, **body):
        self.answers.setdefault(path, []).append((status, body))

    def fail(self, path, exc):
        self.answers.setdefault(path, []).append(exc)

    def client(self, ctx, *, access_token="", delivers_nothing=False):
        client = _xdk().Client(access_token=access_token or None, max_retries=0, timeout=30.0)
        client.session.close()
        client.session = Session(self, delivers_nothing)
        return client


class World:
    def __init__(self) -> None:
        self.db, self.vault, self.routes, self.x = Database(), Vault(), Routes(), X()
        self.accounts = Accounts(self.db)
        self.member = uuid4()
        self.ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.MEMBER, self.member),
            trace_id="t", workspace_id=WorkspaceId(uuid4()))
        config = {
            "database": self.db, "secrets": self.vault, "store": self.accounts,
            "routes": self.routes, "xdk_client": self.x.client,
        }
        self.records = PostgresXAccountRecords(config)
        config["records"] = self.records
        self.pkce = OAuth2PkceAuth(config)
        self.bearer = AppBearerAuth(config)
        self.hooks = AccountActivityWebhooks(config)
        self.app_id = uuid4()
        self.db.tables["x_apps"] = [{
            "id": self.app_id, "tenant_id": self.ctx.tenant_id, "status": "active",
            "name": "made-up app", "api_plan": "basic",
            "client_id": "client-made-up", "client_secret_ref_id": self.secret("cs-made-up"),
            "consumer_key_ref_id": self.secret("ck"), "consumer_secret_ref_id": self.secret("cons"),
            "bearer_token_ref_id": None, "callback_urls": [CALLBACK], "created_at": _now(),
        }]

    def secret(self, value):
        ref = uuid4()
        self.vault.values[ref] = value
        return ref

    def as_member(self, member=None, kind=ActorKind.MEMBER):
        return Context(
            tenant_id=self.ctx.tenant_id, actor=Actor(kind, member or uuid4()), trace_id="t",
            workspace_id=self.ctx.workspace_id)

    async def start(self, **more):
        return await self.pkce.oauth2_authorize(
            self.ctx, self.app_id, CALLBACK, frozenset({"tweet.write"}), **more)

    def grant(self, user="1001", number=1):
        self.x.answer("/2/oauth2/token", access_token=f"access-{number}",
                      refresh_token=f"refresh-{number}", expires_in=7200, token_type="bearer",
                      scope="tweet.read users.read offline.access tweet.write")
        self.x.answer("/2/users/me", data={"id": user, "username": "made_up", "name": "Made Up"})

    async def connect(self, user="1001", number=1, **more):
        start = await self.start(**more)
        self.grant(user, number)
        callback = await self.pkce.parse_callback({"state": start.state, "code": "code-made-up"})
        await self.pkce.oauth2_exchange(self.ctx, callback)
        return next(a.id for a in self.accounts.rows.values() if a.external_id == user)

    def rows(self, table):
        return self.db.tables.get(table, [])

    def token_row(self, kind):
        return next((r for r in self.rows("x_tokens") if r["kind"] == kind), None)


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
        token, me = world.x.sent
        assert token.url == "https://api.x.com/2/oauth2/token" and token.delivers_nothing
        assert token.timeout and token.allow_redirects is False
        assert me.url == "https://api.x.com/2/users/me"
        assert me.headers["Authorization"] == "Bearer access-1" and me.timeout
        with pytest.raises(PolicyRefused):
            await world.pkce.oauth2_exchange(world.ctx, callback)
        assert len(world.x.sent) == 2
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
        assert world.x.sent == []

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
        world.x.answer("/2/oauth2/token", access_token="access-2", refresh_token="refresh-2",
                          expires_in=7200, scope="tweet.read")
        sent = len(world.x.sent)
        first, second = await asyncio.gather(
            world.pkce.oauth2_refresh(world.ctx, account),
            world.pkce.oauth2_refresh(world.ctx, account))
        assert len(world.x.sent) == sent + 1
        assert first.access_ref == second.access_ref
        assert "refresh-1" not in world.vault.values.values()

    asyncio.run(run())


@pytest.mark.parametrize("failure", [DeliveryUnknown("x"), RuntimeError("x"), 503, 400])
def test_a_refresh_that_may_have_happened_is_never_repeated(failure) -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        if isinstance(failure, int):
            world.x.answer("/2/oauth2/token", failure, error="invalid_request")
        else:
            world.x.fail("/2/oauth2/token", failure)
        with pytest.raises((DeliveryUnknown, CredentialsRefused)):
            await world.pkce.oauth2_refresh(world.ctx, account)
        sent = len(world.x.sent)
        with pytest.raises(CredentialsRefused):
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert len(world.x.sent) == sent
        assert world.accounts.rows[account].status is AccountStatus.NEEDS_REAUTH

    asyncio.run(run())


def test_a_refresh_that_never_left_may_run_again() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        world.x.fail("/2/oauth2/token", DeliveryNotStarted("x"))
        with pytest.raises(DeliveryNotStarted):
            await world.pkce.oauth2_refresh(world.ctx, account)
        world.x.answer("/2/oauth2/token", access_token="access-2", refresh_token="refresh-2",
                          expires_in=7200)
        await world.pkce.oauth2_refresh(world.ctx, account)
        assert world.accounts.rows[account].status is AccountStatus.CONNECTED

    asyncio.run(run())


def test_another_process_holding_the_claim_stops_a_second_refresh() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        # What another process leaves while its request is out.
        world.rows("x_tokens").remove(world.token_row("oauth2_refresh"))
        world.token_row("oauth2_access")["refreshed_at"] = _now()
        sent = len(world.x.sent)
        with pytest.raises(RefusedBeforeEffect) as busy:
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert busy.value.reason == "refresh_in_progress"
        world.token_row("oauth2_access")["refreshed_at"] = _now() - timedelta(minutes=6)
        with pytest.raises(CredentialsRefused):
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert len(world.x.sent) == sent
        assert world.accounts.rows[account].status is AccountStatus.NEEDS_REAUTH

    asyncio.run(run())


def test_an_answer_with_the_old_refresh_token_is_not_whole() -> None:
    """X replaces the token at each use, and the SDK keeps the old one when none came."""
    async def run() -> None:
        world = World()
        account = await world.connect()
        world.x.answer("/2/oauth2/token", access_token="access-2", expires_in=7200)
        with pytest.raises(DeliveryUnknown):
            await world.pkce.oauth2_refresh(world.ctx, account)
        assert world.accounts.rows[account].status is AccountStatus.NEEDS_REAUTH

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
        world.x.answer("/2/oauth2/revoke", revoked=True)
        world.x.answer("/2/oauth2/revoke", revoked=True)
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
        world.x.answer("/oauth2/token", token_type="bearer", access_token="bearer-made-up")
        ref = await world.bearer.app_bearer(world.ctx, world.app_id)
        assert await world.bearer.app_bearer(world.ctx, world.app_id) == ref
        assert len(world.x.sent) == 1
        sent = world.x.sent[0]
        assert sent.url == "https://api.x.com/oauth2/token"
        assert sent.data == "grant_type=client_credentials" and sent.auth == ("ck", "cons")
        assert sent.timeout and sent.delivers_nothing
        world.x.answer("/oauth2/invalidate_token", access_token="bearer-made-up")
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


def _asked(token: str, nonce: str = "n-1", secret: str = "cs-made-up") -> dict:
    signed = _sign(secret, f"crc_token={token}&nonce={nonce}".encode())
    return {"headers": {"X-Twitter-Webhooks-Signature-OAuth2": signed}, "nonce": nonce}


def test_the_crc_is_answered_only_when_x_signed_the_question() -> None:
    async def run() -> None:
        world = await _hooked()
        token = "a" * 48
        answer = await world.hooks.answer_crc(world.app_id, token, **_asked(token))
        assert answer == _sign("cs-made-up", token.encode())
        for asked in ({}, {**_asked(token), "nonce": "n-2"}, _asked("b" * 48),
                      _asked(token, secret="other"), _asked(token, nonce="n&x=1")):
            with pytest.raises(PolicyRefused):
                await world.hooks.answer_crc(world.app_id, token, **asked)
        for forged in ('{"for_user_id":"1"}', "a" * 47, "a" * 48 + "\n"):
            with pytest.raises(PolicyRefused):
                await world.hooks.answer_crc(world.app_id, forged, **_asked(forged))
        with pytest.raises(PolicyRefused):
            await world.hooks.answer_crc(uuid4(), token, **_asked(token))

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


# -- the member who began ------------------------------------------------------


def test_only_the_member_who_began_finishes_a_sign_in() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        assert world.rows("x_auth_attempts")[0]["initiated_by"] == world.member
        callback = await world.pkce.parse_callback({"state": start.state, "code": "c"})
        for other in (world.as_member(), world.as_member(world.member, ActorKind.SYSTEM)):
            with pytest.raises(PolicyRefused):
                await world.pkce.oauth2_exchange(other, callback)
        assert world.x.sent == []
        # The attempt is not spent by the refusal.
        world.grant()
        await world.pkce.oauth2_exchange(world.ctx, callback)

    asyncio.run(run())


def test_a_system_actor_cannot_begin_a_sign_in() -> None:
    async def run() -> None:
        world = World()
        with pytest.raises(PolicyRefused):
            await world.pkce.oauth2_authorize(
                world.as_member(kind=ActorKind.SYSTEM), world.app_id, CALLBACK, frozenset())

    asyncio.run(run())


def test_xs_answer_is_not_in_the_error() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        world.x.answer("/2/oauth2/token", 400, error_description="echo-of-the-code")
        callback = await world.pkce.parse_callback({"state": start.state, "code": "c"})
        with pytest.raises(RefusedBeforeEffect) as refused:
            await world.pkce.oauth2_exchange(world.ctx, callback)
        assert "echo" not in str(refused.value)
        assert refused.value.__cause__ is None and refused.value.__context__ is None

    asyncio.run(run())


# -- the records ----------------------------------------------------------------


def test_expired_attempts_lose_their_verifier_and_route() -> None:
    async def run() -> None:
        world = World()
        start = await world.start()
        verifier = world.rows("x_auth_attempts")[0]["pkce_verifier_ref_id"]
        world.rows("x_auth_attempts")[0]["expires_at"] = _now() - timedelta(seconds=1)
        assert await world.records.expire_auth_attempts(world.ctx, _now()) == 1
        assert verifier not in world.vault.values and not world.routes.rows
        assert world.rows("x_auth_attempts")[0]["status"] == "expired"
        with pytest.raises(PolicyRefused):
            await world.records.finish_auth_attempt(
                world.ctx, start.attempt_id, XAuthAttemptStatus.COMPLETED)

    asyncio.run(run())


def test_a_connected_account_is_found_by_its_x_user_and_carries_its_status() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        assert await world.records.route_x_user("1001") == (world.ctx.tenant_id, account)
        assert await world.records.route_x_user("2002") is None
        await world.records.set_account_status(world.ctx, account, XAccountStatus.LOCKED)
        assert world.accounts.rows[account].status is AccountStatus.RESTRICTED
        assert (await world.records.get_account(world.ctx, account)).x_status == "locked"
        locked = frozenset({XAccountStatus.LOCKED})
        assert [a.id for a in await world.records.list_accounts(world.ctx, None, locked)] == [account]
        with pytest.raises(PolicyRefused):
            await world.records.set_account_status(world.ctx, account, XAccountStatus.PENDING)
        with pytest.raises(PolicyRefused):
            await world.records.delete_account(world.ctx, account)
        await world.records.set_account_status(world.ctx, account, XAccountStatus.DISCONNECTED)
        assert await world.records.route_x_user("1001") is None
        await world.records.delete_account(world.ctx, account)
        assert not world.rows("x_account_details") and not world.rows("x_tokens")
        assert not {"access-1", "refresh-1"} & set(world.vault.values.values())

    asyncio.run(run())


def test_tokens_are_listed_and_revoked_through_the_records() -> None:
    async def run() -> None:
        world = World()
        account = await world.connect()
        later = _now() + timedelta(hours=3)
        (found,) = await world.records.tokens_expiring(world.ctx, later)
        assert found.account_id == account and found.refresh_ref
        assert await world.records.revoke_tokens(world.ctx, account) == 2
        assert await world.records.current_token(world.ctx, account, XAuthKind.OAUTH2_USER) is None
        assert not {"access-1", "refresh-1"} & set(world.vault.values.values())

    asyncio.run(run())


def test_apps_are_kept_whole_or_refused() -> None:
    async def run() -> None:
        world = World()
        other = XAppRecord(id=uuid4(), kind=XAppKind.OWN, name="second", plan=XApiPlan.PRO,
                           callback_urls=(CALLBACK,))
        await world.records.save_app(world.ctx, other)
        assert await world.records.get_app(world.ctx, other.id) == other
        assert len(await world.records.list_apps(world.ctx)) == 2
        for bad in (XAppRecord(id=uuid4(), kind=XAppKind.SHARED, name="s", plan=XApiPlan.PRO),
                    XAppRecord(id=uuid4(), kind=XAppKind.OWN, name="u")):
            with pytest.raises(PolicyRefused):
                await world.records.save_app(world.ctx, bad)
        await world.records.delete_app(world.ctx, other.id)
        assert await world.records.get_app(world.ctx, other.id) is None

    asyncio.run(run())


# -- the pinned SDK -------------------------------------------------------------


@pytest.mark.parametrize("name", ["exchange_code", "refresh_token"])
def test_the_sdks_token_functions_still_call_requests_post_once(name) -> None:
    """The adapter swaps the one name ``requests`` in these two for one call.

    A new SDK that sends any other way fails here.
    """
    xdk = _xdk()
    from xdk.oauth2_auth import OAuth2PKCEAuth

    assert xdk.__version__ == "0.19.0"
    function = getattr(OAuth2PKCEAuth, name)
    assert function.__closure__ is None and "requests" in function.__code__.co_names
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    used = [node for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.value.id == "requests"]
    assert [node.attr for node in used] == ["post"]
    calls: list = []

    class Shim:
        def post(self, url, **kwargs):
            calls.append(url)
            answer = SimpleNamespace(ok=True, json=lambda: {"access_token": "made-up"})
            return answer

    run = types.FunctionType(
        function.__code__, {**function.__globals__, "requests": Shim()}, name,
        function.__defaults__)
    auth = OAuth2PKCEAuth(client_id="made-up", redirect_uri=CALLBACK)
    run(auth, "made-up", *(["made-up-verifier"] if name == "exchange_code" else []))
    assert calls == ["https://api.x.com/2/oauth2/token"]
