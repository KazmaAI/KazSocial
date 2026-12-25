"""Connecting Instagram, Messenger and WhatsApp from the accounts page, and the
first organisation, once.

The platform is a stand-in that answers as its server would. No call leaves
the process. Names, addresses and tokens are made up.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from kazsocial.api.handlers import Deps
from kazsocial.api.http import Application
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, ConnectStart, NetworkId, ReplyWindow,
)
from kazsocial.modules.conversations.services.accounts import AccountConnectService
from kazsocial.modules.effects.services.idempotency import IdempotencyService
from kazsocial.modules.tenancy.ports import MemberStatus
from kazsocial.modules.networks.instagram.adapters.network import InstagramNetwork
from kazsocial.modules.networks.instagram.simulator import InstagramSimulator
from kazsocial.modules.networks.messenger.adapters.network import MessengerNetwork
from kazsocial.modules.networks.messenger.simulator import MessengerSimulator
from kazsocial.modules.networks.whatsapp.adapters.network import WhatsAppNetwork
from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
from kazsocial.modules.security.ports import OutboundResponse
from kazsocial.options.gates import lent_stand_ins
from test_start import run
from test_web_api import ORIGIN, Keys, _call

TOKEN = "typed-token-9f3a"
_REF = "secret://00000000-0000-7000-8000-0000000000bb"


def _now() -> datetime:
    """The clock of this test run, fixed once per scenario so a sign-in's
    expiry is measured against the moment the test runs, not import time."""
    return datetime.now(timezone.utc)


class _Store:
    def __init__(self) -> None:
        self.notes: list = []

    async def note_account_action(self, ctx, permission, workspace_id, account_id, action):
        self.notes.append(action)

    async def accounts(self, ctx, workspace_id, network):
        return ()


class _SignIn:
    """A platform sign-in that records whether it was asked to finish."""

    def __init__(self, expires_at: datetime | None = None) -> None:
        self.expires_at = expires_at or (_now() + timedelta(minutes=10))
        self.finished: list = []
        self.state = "made-up-state"
        self.workspace = None

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        self.workspace = workspace_id
        return ConnectStart(
            "http://127.0.0.1/signin", self.state, self.expires_at)

    async def finish_connect(self, ctx, state, code):
        self.finished.append((state, code))
        return _account(workspace_id=self.workspace)

    async def disconnect(self, ctx, account_id):
        return None


def _account(workspace_id=None) -> ConnectedAccount:
    return ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=workspace_id or uuid4(),
        network=NetworkId("made.network"), external_id="100", handle="made",
        status=AccountStatus.CONNECTED, connected_at=_now(), reply_window=ReplyWindow.NONE,
    )


class _Nets:
    def __init__(self, adapter, intake: str = "polling") -> None:
        self._adapter, self._intake = adapter, intake

    def network(self, network_id):
        return self._adapter

    def intake(self, network_id):
        return self._intake


class _Sessions:
    def __init__(self) -> None:
        self.rows: dict = {}

    async def resolve(self, token):
        return self.rows.get(token)


class _Members:
    def __init__(self) -> None:
        self.rows: dict = {}

    async def member_for_user(self, ctx, user_id):
        return self.rows.get(user_id)


def _person(sessions, members, tenant, name: str):
    user, member, session = uuid4(), uuid4(), uuid4()
    sessions.rows[name] = type("S", (), {"id": session, "user_id": user, "tenant_id": tenant})()
    members.rows[user] = type("M", (), {"id": member, "status": MemberStatus.ACTIVE})()
    return member, session


def _service(adapter, attempts, intake: str = "polling") -> AccountConnectService:
    from kazsocial.modules.conversations.adapters.connect_attempts import MemoryConnectAttempts

    held = attempts if attempts is not None else MemoryConnectAttempts()

    async def opened(ctx, account_id):
        return "https://social.example.test/hooks/made"

    return AccountConnectService(_Nets(adapter, intake), _Store(), opened, attempts=held)


def _app(service, sessions, members):
    async def may(ctx, member_id, permission, workspace_id):
        return True

    return Application(Deps(
        public_origin=ORIGIN, limiter=InProcessRateLimiter({}), sessions=sessions,
        members=members, may=may, idempotency=IdempotencyService(Keys()),
        account_connect=service))


def _ctx(tenant, member) -> Context:
    return Context(
        tenant_id=TenantId(tenant), actor=Actor(ActorKind.MEMBER, member), trace_id="t")


def _post(app, path, body, cookie: str):
    return _call(
        app, "POST", path, body,
        headers=[("idempotency-key", uuid4().hex), ("cookie", f"__Host-kazsocial_session={cookie}")],
        cookie=False)


def test_a_sign_in_is_finished_only_by_who_began_it_in_that_session() -> None:
    """A foreign member, a foreign session, a second use and an expired state
    store nothing. The member who began it, in the same session, still can."""
    tenant = uuid4()
    sessions, members = _Sessions(), _Members()
    owner, _session = _person(sessions, members, tenant, "owner")
    other, _other_session = _person(sessions, members, tenant, "other")
    platform = _SignIn()
    service = _service(platform, None)
    app = _app(service, sessions, members)
    workspace = str(uuid4())
    start = {
        "workspace_id": workspace,
        "redirect_uri": f"{ORIGIN}/network-accounts",
    }

    async def scenario() -> None:
        status, _, begun = await _post(app, "/v1/networks/made.network/accounts/start", start, "owner")
        assert status == 200 and begun["state"]
        finish = {
            "state": begun["state"], "code": "made-up-code", "workspace_id": workspace,
        }
        path = "/v1/networks/made.network/accounts/finish"
        status, _, body = await _post(app, path, finish, "other")
        assert status == 409 and "Another member" in body["detail"] and platform.finished == [], body
        sessions.rows["again"] = type("S", (), {
            "id": uuid4(), "user_id": sessions.rows["owner"].user_id, "tenant_id": tenant,
        })()
        status, _, body = await _post(app, path, finish, "again")
        assert status == 409 and "browser session" in body["detail"] and platform.finished == [], body
        status, _, body = await _post(app, path, finish, "owner")
        assert status == 201 and len(platform.finished) == 1
        status, _, body = await _post(app, path, finish, "owner")
        assert status == 409 and "already used" in body["detail"] and len(platform.finished) == 1
        expired = _SignIn(expires_at=_now() - timedelta(minutes=1))
        late = _app(_service(expired, None), sessions, members)
        status, _, begun = await _post(late, "/v1/networks/made.network/accounts/start", start, "owner")
        assert status == 200
        status, _, body = await _post(late, path, {
            "state": begun["state"], "code": "made-up-code", "workspace_id": workspace,
        }, "owner")
        assert status == 409 and "expired" in body["detail"] and expired.finished == []

    run(scenario())


def _network(cls, http):
    config = lent_stand_ins(cls)
    config.update(http=http, base_url="http://127.0.0.1:9", allow_private=True,
                  app_id="1", app_secret_ref=_REF, verify_token_ref=_REF)
    return cls(config)


class _Numbers:
    """WhatsApp's phone-number list, answered here. Nothing is opened."""

    async def request(self, ctx, request):
        return OutboundResponse(
            status=200, headers={},
            body=json.dumps({"data": [{"id": "100", "display_phone_number": "100"}]}).encode())


def test_each_platform_connects_against_a_made_up_server_and_the_token_stays_out() -> None:
    tenant = uuid4()
    sessions, members = _Sessions(), _Members()
    _person(sessions, members, tenant, "owner")
    workspace = str(uuid4())
    caught: list[str] = []

    class Grab(logging.Handler):
        def emit(self, record):
            caught.append(record.getMessage())

    handler = Grab()
    logging.getLogger().addHandler(handler)

    async def scenario() -> None:
        for cls, http, network in (
            (InstagramNetwork, InstagramSimulator(), "instagram.network"),
            (MessengerNetwork, MessengerSimulator(), "messenger.network"),
        ):
            adapter = _network(cls, http)
            app = _app(_service(adapter, None, "webhook"), sessions, members)
            status, _, begun = await _post(app, f"/v1/networks/{network}/accounts/start", {
                "workspace_id": workspace, "redirect_uri": f"{ORIGIN}/network-accounts",
            }, "owner")
            assert status == 200 and begun["url"].startswith("https://"), begun
            status, _, body = await _post(app, f"/v1/networks/{network}/accounts/finish", {
                "state": begun["state"], "code": "made-up-code", "workspace_id": workspace,
            }, "owner")
            assert status == 201 and body["account"]["external_id"], body
            shown = json.dumps(body)
            assert "made-up-page-token" not in shown and "made-up-user-token" not in shown
        whatsapp = _network(WhatsAppNetwork, _Numbers())
        app = _app(_service(whatsapp, None, "webhook"), sessions, members)
        status, _, body = await _post(app, "/v1/networks/whatsapp.network/accounts/keys", {
            "workspace_id": workspace,
            "keys": {
                "external_id": "100", "messaging_account_id": "200",
                "access_token": TOKEN, "app_secret": "made-up-app-secret",
            },
        }, "owner")
        shown = json.dumps(body)
        assert status == 201 and body["account"]["external_id"] == "100", body
        assert TOKEN not in shown and "made-up-app-secret" not in shown
        assert body["webhook_address"] and body["verify_word"]
        assert TOKEN not in "\n".join(caught)

    try:
        run(scenario())
    finally:
        logging.getLogger().removeHandler(handler)
