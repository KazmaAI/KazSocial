"""Receiving from X: X Activity subscriptions, deliveries, revoked access and the records.

Nothing here calls X or a database. The stand-ins record what they are asked to do.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import types
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import DeliveryUnknown, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, Visibility,
)
from kazsocial.modules.networks.x.adapters.records import (
    PostgresXAccountRecords, PostgresXIntegrationRecords,
)
from kazsocial.modules.networks.x.adapters.webhooks import AccountActivityWebhooks
from kazsocial.modules.networks.x.ports import (
    XAccountRecord, XActivityEventId, XActivityEventKind, XActivityEventRecord,
    XActivitySubscription, XAppId, XUserRef, XWebhookEvent, XWebhookRef,
)
from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

TENANT = TenantId(uuid4())
APP = XAppId(uuid4())
ACCOUNT = ConnectedAccountId(uuid4())
SECRET_REF = uuid4()
SECRET = "made-up-client-secret"
ME = "900"
HOOK = "https://example.test/x"
CONNECTED_AT = datetime(2026, 5, 1, tzinfo=timezone.utc)
SRC = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"


def _ctx() -> Context:
    return Context(tenant_id=TENANT, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="test")


def _signed(body: bytes) -> dict[str, str]:
    mac = base64.b64encode(hmac.new(SECRET.encode(), body, hashlib.sha256).digest()).decode()
    return {"X-Twitter-Webhooks-Signature-OAuth2": f"sha256={mac}"}


def _delivery(event_type: str, payload: dict, includes: dict | None = None) -> bytes:
    return json.dumps({"data": {
        "event_uuid": "1", "event_type": event_type, "created_at": "2026-05-02T10:00:00.000Z",
        "filter": {} if event_type == "oauth.revoke" else {"user_id": ME},
        "payload": payload, "includes": includes or {},
    }}).encode()


def _post(post_id: str = "p1", author: str = "7") -> dict:
    return {"id": post_id, "author_id": author, "text": "made-up words",
            "created_at": "2026-05-02T09:59:00.000Z", "conversation_id": "c1", "lang": "en"}


_USERS = {"users": [{"id": "7", "username": "someone", "name": "Some One"}]}


class Database:
    """Answers the one query the adapter makes for an app's secrets."""

    async def transaction(self, ctx, work):
        class Session:
            async def fetch_one(_self, sql, params):
                assert "from x_apps" in sql and params == (TENANT, APP)
                return {"client_secret_ref_id": SECRET_REF, "consumer_secret_ref_id": None}

        return await work(Session())


class Vault:
    async def resolve(self, ctx, ref):
        return SecretValue(SECRET if ref.id == SECRET_REF else "made-up-bearer")

    async def resolve_accepted(self, ctx, ref):
        return (await self.resolve(ctx, ref),)


class Routes:
    def __init__(self, log):
        self.log, self.held = log, set()

    async def resolve(self, kind, key):
        return TENANT

    async def add(self, ctx, kind, key):
        self.log.append("route.add")
        self.held.add(key)

    async def remove(self, ctx, kind, key):
        self.log.append("route.remove")
        self.held.discard(key)


class Records:
    def __init__(self, log, app_id=APP):
        self.log, self.app_id = log, app_id

    async def route_x_user(self, user):
        return (TENANT, ACCOUNT) if str(user) == ME else None

    async def get_account(self, ctx, account_id):
        return XAccountRecord(id=account_id, x_app_id=self.app_id)

    async def get_app(self, ctx, app_id):
        return types.SimpleNamespace(id=app_id)

    async def revoke_tokens(self, ctx, account_id):
        self.log.append("revoke_tokens")
        return 2

    async def set_account_status(self, ctx, account_id, status, detail=""):
        self.log.append(f"status:{status}")


class Store:
    def __init__(self, log):
        self.log = log

    async def get_account(self, ctx, account_id):
        return ConnectedAccount(
            id=account_id, workspace_id=WorkspaceId(uuid4()), network=NetworkId("x.network"),
            external_id=ME, handle="us", status=AccountStatus.CONNECTED, connected_at=CONNECTED_AT)

    async def require_sign_in(self, ctx, account_id, connected_at, *, withdrawn=False):
        assert connected_at == CONNECTED_AT
        self.log.append(f"close:{withdrawn}")
        return True


class Integration:
    def __init__(self):
        self.rows = {}

    async def save_webhook_subscription(self, ctx, row):
        self.rows[row.id] = row

    async def webhook_subscriptions(self, ctx, app_id=None):
        return tuple(self.rows.values())


class Auth:
    async def app_bearer(self, ctx, app_id):
        return SecretRef(SecretRefId(uuid4())).uri()


def _model(**values):
    return types.SimpleNamespace(**values)


class X:
    """The SDK client's webhooks and activity parts, as far as they are used."""

    def __init__(self, log):
        self.log, self.hooks_at_x, self.subscriptions = log, [], []
        self.fail = None  # a status X answers a write with

    def __call__(self, ctx, *, access_token="", delivers_nothing=False):
        assert access_token == "made-up-bearer"
        session = types.SimpleNamespace(hooks={}, close=lambda: None)

        def write(name):
            self.log.append(name)
            if self.fail is not None:
                for hook in session.hooks["response"]:
                    hook(types.SimpleNamespace(status_code=self.fail))
                raise RuntimeError("made-up answer body")

        def create(body):
            write("x.create_webhook")
            made = _model(id="h1", url=body.url, valid=True, created_at=None)
            self.hooks_at_x.append(made)
            return _model(data=made)

        def subscribe(body):
            write("x.subscribe")
            made = _model(
                subscription_id=f"s{len(self.subscriptions) + 1}", event_type=body.event_type,
                filter=_model(user_id=body.filter.user_id), tag=body.tag, webhook_id=body.webhook_id,
                expires_at=None)
            self.subscriptions.append(made)
            return _model(data=_model(subscription=made))

        def unsubscribe(subscription_id):
            write("x.unsubscribe")
            self.subscriptions = [s for s in self.subscriptions
                                  if s.subscription_id != subscription_id]
            return _model(data=None)

        return types.SimpleNamespace(
            session=session,
            webhooks=types.SimpleNamespace(
                get=lambda: _model(data=list(self.hooks_at_x)), create=create),
            activity=types.SimpleNamespace(
                get_subscriptions=lambda user_id=None: iter([_model(data=list(self.subscriptions))]),
                create_subscription=subscribe, delete_subscription=unsubscribe),
        )


def _adapter(app_id=APP):
    log: list[str] = []
    x = X(log)
    adapter = AccountActivityWebhooks({
        "database": Database(), "secrets": Vault(), "routes": Routes(log),
        "records": Records(log, app_id), "store": Store(log), "integration": Integration(),
        "auth": Auth(), "xdk_client": x,
    })
    return adapter, x, log


def _receive(adapter, body, headers=None):
    return asyncio.run(adapter.receive_delivery(APP, headers or _signed(body), body))


@pytest.mark.parametrize(("event_type", "kind"), [
    ("post.mention.create", "conversations.mention"),
    ("post.reply.create", "conversations.public_reply"),
])
def test_a_post_that_engages_the_account_becomes_an_item(event_type, kind) -> None:
    adapter, _, log = _adapter()
    (item,) = _receive(adapter, _delivery(event_type, _post(), _USERS))
    assert (item.kind, item.external_id, item.external_user_id) == (kind, "p1", "7")
    assert (item.external_account_id, str(item.network)) == (ME, "x.network")
    assert (item.handle, item.visibility) == ("someone", Visibility.PUBLIC)
    assert log == []


def test_the_accounts_own_post_is_not_an_item() -> None:
    adapter, _, _ = _adapter()
    assert _receive(adapter, _delivery("post.mention.create", _post(author=ME))) == ()


def test_a_direct_message_to_the_account_is_private_and_answered_to_its_sender() -> None:
    def message(message_id, sender):
        return {"type": "message_create", "id": message_id, "created_timestamp": "1777629900000",
                "message_create": {"sender_id": sender, "target": {"recipient_id": ME},
                                   "message_data": {"text": "made-up hello"}}}

    adapter, _, _ = _adapter()
    body = _delivery("dm.received", {
        "direct_message_events": [message("d1", "7"), message("d1", "7"), message("d2", ME)],
        "users": {"7": {"data": {"id": "7", "username": "someone", "name": "Some One"}}}})
    (item,) = _receive(adapter, body)  # the repeat counts once, and our own not at all
    assert (item.kind, item.external_id, item.conversation_external_id) == (
        "conversations.private_message", "d1", "7")
    assert (item.visibility, item.handle) == (Visibility.PRIVATE, "someone")


def test_a_deleted_post_is_reported_without_words() -> None:
    adapter, _, _ = _adapter()
    (item,) = _receive(adapter, _delivery("post.delete", {"id": "p1", "author_id": ME}))
    assert (item.kind, item.external_id, item.text) == ("x.post_deleted", "p1", "")


def test_a_delivery_x_did_not_sign_is_refused() -> None:
    adapter, _, log = _adapter()
    body = _delivery("oauth.revoke", {"user_id": ME})
    with pytest.raises(PolicyRefused):
        _receive(adapter, body, _signed(body + b" "))
    assert log == []


def test_revoked_access_closes_the_connection_for_good() -> None:
    adapter, _, log = _adapter()
    body = _delivery("oauth.revoke", {"user_id": ME, "date_time": "2026-05-02T10:00:00+00:00"})
    assert _receive(adapter, body) == ()
    assert log == ["revoke_tokens", "close:True", "status:disconnected"]


def test_an_old_revocation_sent_again_leaves_a_later_sign_in_alone() -> None:
    adapter, _, log = _adapter()
    body = _delivery("oauth.revoke", {"user_id": ME, "date_time": "2026-04-01T00:00:00+00:00"})
    _receive(adapter, body)
    assert log == []


def test_one_apps_signature_closes_no_other_apps_account() -> None:
    adapter, _, log = _adapter(app_id=XAppId(uuid4()))
    _receive(adapter, _delivery("oauth.revoke", {"user_id": ME}))
    assert log == []


def test_registering_routes_the_app_before_x_asks_and_only_once() -> None:
    adapter, x, log = _adapter()

    async def run():
        first = await adapter.register_webhook(_ctx(), ACCOUNT, HOOK)
        again = await adapter.register_webhook(_ctx(), ACCOUNT, HOOK)
        return first, again

    first, again = asyncio.run(run())
    assert first.id == again.id == XWebhookRef("h1")
    assert log.index("route.add") < log.index("x.create_webhook")
    assert log.count("x.create_webhook") == 1
    assert len(adapter.config["integration"].rows) == 1


@pytest.mark.parametrize("url", ["http://example.test/x", "https://example.test:8443/x", "x"])
def test_an_address_x_would_not_take_is_refused_before_x(url) -> None:
    adapter, _, log = _adapter()
    with pytest.raises(PolicyRefused):
        asyncio.run(adapter.register_webhook(_ctx(), ACCOUNT, url))
    assert log == []


@pytest.mark.parametrize(("status", "error", "routed"), [
    (403, RefusedBeforeEffect, False), (503, DeliveryUnknown, True),
])
def test_a_failed_registration_is_not_retried(status, error, routed) -> None:
    adapter, x, log = _adapter()
    x.fail = status
    with pytest.raises(error) as raised:
        asyncio.run(adapter.register_webhook(_ctx(), ACCOUNT, HOOK))
    assert "made-up answer body" not in str(raised.value)
    assert log.count("x.create_webhook") == 1
    assert bool(adapter.config["routes"].held) is routed


def test_an_accounts_events_are_subscribed_once_and_removed() -> None:
    adapter, x, log = _adapter()

    async def run():
        hook = await adapter.register_webhook(_ctx(), ACCOUNT, HOOK)
        wanted = XActivitySubscription("dm.received", {"user_id": ME}, webhook=hook.id)
        first = await adapter.create_activity_subscription(_ctx(), ACCOUNT, wanted)
        again = await adapter.create_activity_subscription(_ctx(), ACCOUNT, wanted)
        assert first.id == again.id
        assert len(adapter.config["integration"].rows) == 2
        await adapter.delete_activity_subscriptions(_ctx(), ACCOUNT, [first.id, "not-ours"])
        return await adapter.activity_subscriptions(_ctx(), ACCOUNT)

    assert asyncio.run(run()) == ()
    assert (log.count("x.subscribe"), log.count("x.unsubscribe")) == (1, 1)
    gone = [r for r in adapter.config["integration"].rows.values() if r.activity_subscription]
    assert [r.active for r in gone] == [False]


@pytest.mark.parametrize(("event_type", "user"), [
    ("dm.received", "7"), ("like.create", ME), ("follow.follow", ME),
])
def test_nobody_elses_events_and_no_others_are_subscribed(event_type, user) -> None:
    adapter, _, log = _adapter()
    wanted = XActivitySubscription(event_type, {"user_id": user}, webhook=XWebhookRef("h1"))

    async def run():
        await adapter.register_webhook(_ctx(), ACCOUNT, HOOK)  # only the event or user is wrong
        await adapter.create_activity_subscription(_ctx(), ACCOUNT, wanted)

    with pytest.raises(PolicyRefused):
        asyncio.run(run())
    assert "x.subscribe" not in log


class Sql:
    """One table's worth of answers: the statements made, and a repeated key refused."""

    def __init__(self):
        self.said, self.keys = [], set()

    async def transaction(self, ctx, work):
        return await work(self)

    async def execute(self, sql, params):
        self.said.append((sql, params))
        return 1

    async def fetch_one(self, sql, params):
        self.said.append((sql, params))
        if sql.startswith("insert into x_account_activity_events"):
            key = params[4]
            if key in self.keys:
                return None
            self.keys.add(key)
            return {"id": params[0]}
        return None

    async def fetch_all(self, sql, params):
        self.said.append((sql, params))
        return []


def test_an_event_is_stored_once_and_without_its_words() -> None:
    database = Sql()
    records = PostgresXIntegrationRecords({"database": database})

    def event(event_id):
        return XActivityEventRecord(
            XActivityEventId(uuid4()), ACCOUNT, XWebhookEvent(
                XActivityEventKind.POST_CREATE, XUserRef(ME), CONNECTED_AT, event_id=event_id,
                payload={"event_type": "post.mention.create", "payload": _post()}))

    async def run():
        return [await records.save_activity_event(_ctx(), event(n)) for n in ("1", "2")]

    assert asyncio.run(run()) == [True, False]
    assert "made-up words" not in str(database.said)


def test_removing_an_account_removes_its_events_first() -> None:
    log: list[str] = []
    database = Sql()

    class Closed(Store):
        async def get_account(self, ctx, account_id):
            found = await super().get_account(ctx, account_id)
            return replace(found, status=AccountStatus.DISCONNECTED)

    class One(PostgresXAccountRecords):
        async def get_account(self, ctx, account_id):
            return XAccountRecord(id=account_id, x_app_id=APP)

    records = One({"database": database, "store": Closed(log), "routes": Routes(log),
                   "secrets": Vault()})
    asyncio.run(records.delete_account(_ctx(), ACCOUNT))
    deletes = [sql.split()[2] for sql, _ in database.said if sql.startswith("delete")]
    assert deletes == ["x_account_activity_events", "x_account_details"]


def test_disconnecting_drops_the_users_route_and_names_no_platform() -> None:
    found = list((SRC / "conversations" / "migrations").glob("*_user_route.sql"))
    assert len(found) == 1
    sql = found[0].read_text(encoding="utf-8")
    assert "kazsocial_drop_tenant_route(OLD.tenant_id, 'network_user_id'" in sql
    assert "x.network" not in sql
