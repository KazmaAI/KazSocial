"""The staff screens' routes: fakes only, no socket, no database. Every name,
address and secret here is made up."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.api.decode import build
from kazsocial.api.http import ApiError
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.identity.services.accounts import AccountService
from kazsocial.modules.identity.services.sessions import SessionService
from kazsocial.modules.moderation.ports import Blocklist
from kazsocial.modules.security.ports import SecretRef, SecretRefId
from test_start import run
from test_web_api import MEMBER, TENANT, USER, _app, _call
from test_web_api_2 import Approvals

CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")


def _key(number: int = 0):
    return [("idempotency-key", f"made-up-key-{number}")]


def test_a_body_names_only_what_it_may_set() -> None:
    with pytest.raises(ApiError):
        build(Blocklist, {"name": "n", "kind": "word", "id": str(uuid4())}, ("name", "kind"), id=uuid4())
    with pytest.raises(ApiError):
        build(Blocklist, {"name": 3, "kind": "word"}, ("name", "kind"), id=uuid4())


def test_a_file_that_is_not_clean_is_not_kept() -> None:
    held: dict = {}

    class Objects:
        async def put(self, ctx, key, data, options=None):
            held[key] = data

        async def delete(self, ctx, key):
            held.pop(key)

    class Ingest:
        async def scan(self, ctx, media):
            return False

    async def scenario() -> None:
        app = _app(ingest=Ingest(), objects=Objects(), knowledge_store=object())
        status, _, body = await _call(app, "POST", "/v1/knowledge/documents", {
            "collection_id": str(uuid4()), "title": "made up", "format": "txt",
            "content_base64": base64.b64encode(b"made up").decode()}, headers=_key())
        assert (status, body["code"]) == (409, "file_not_clean")
        assert held == {}

    run(scenario())


def test_a_large_body_is_not_read_for_a_stranger() -> None:
    async def scenario() -> None:
        status, _, body = await _call(
            _app(), "POST", "/v1/knowledge/documents", {"title": "x" * 100_000},
            cookie=False, headers=_key())
        assert (status, body["code"]) == (401, "no_session")

    run(scenario())


def test_turning_the_second_step_off_needs_password_and_code() -> None:
    removed: list = []

    class Totp:
        async def enrolled(self, user_id):
            return True

        async def verify(self, user_id, code):
            return code == "000000"

        async def remove(self, user_id):
            removed.append(user_id)

    class Passwords:
        async def verify_password(self, user_id, password):
            return password == "made up"

    class Users:
        async def get_user(self, user_id):
            return SimpleNamespace(id=USER, disabled=False)

    class Members:
        async def get_member(self, ctx, member_id):
            return SimpleNamespace(user_id=USER)

    class Limiter:
        async def hit(self, ctx, rule, key):
            return SimpleNamespace(allowed=True)

    service = AccountService(Users(), Passwords(), None, None, Totp(), None, None,
                             members=Members(), limiter=Limiter())

    async def scenario() -> None:
        for password, code in (("wrong", "000000"), ("made up", "111111")):
            with pytest.raises(PolicyRefused):
                await service.remove_totp(CTX, password, code)
        assert removed == []
        await service.remove_totp(CTX, "made up", "000000")
        assert removed == [USER]

    run(scenario())


def test_another_persons_session_is_not_ended() -> None:
    ended: list = []

    class Store:
        async def list_sessions(self, ctx, user_id):
            return (SimpleNamespace(id=uuid4()),)

        async def revoke(self, ctx, session_id):
            ended.append(session_id)

    class Members:
        async def get_member(self, ctx, member_id):
            return SimpleNamespace(user_id=USER)

    async def scenario() -> None:
        service = SessionService(Store(), None, None, None, None, members=Members())
        with pytest.raises(PolicyRefused):
            await service.revoke_session(CTX, uuid4())
        assert ended == []

    run(scenario())


def test_a_failed_wake_does_not_fail_the_approval() -> None:
    def wake(ctx):
        raise RuntimeError("made up")

    async def scenario() -> None:
        app = _app(approvals=Approvals(), wake=wake)
        status, _, _ = await _call(
            app, "POST", f"/v1/approval-requests/{uuid4()}/approve", {},
            headers=[*_key(), ("if-match", '"3"')])
        assert status == 200

    run(scenario())


def test_a_providers_key_and_its_place_are_never_given_back() -> None:
    reference = SecretRef(SecretRefId(uuid4()))

    class Models:
        async def providers(self, ctx):
            return (SimpleNamespace(
                id=uuid4(), option_id="made.up", name="made up", kind="chat", base_url=None,
                secret_ref=reference, region=None, residency="any", enabled=True),)

    async def scenario() -> None:
        status, _, body = await _call(_app(model_store=Models()), "GET", "/v1/models/providers")
        assert status == 200 and body["items"][0]["has_key"] is True
        assert str(reference.id) not in str(body)

    run(scenario())


def test_a_rule_route_gives_the_service_only_the_rights_held() -> None:
    seen: list = []

    class Policies:
        async def templates(self, ctx):
            seen.append(ctx.permissions)
            return ()

        async def floors(self, ctx):
            return ()

    async def scenario() -> None:
        for allowed, held in ((True, {"approval.view"}), (False, None)):
            app = _app(allowed=allowed, approval_policies=Policies())
            status, _, _ = await _call(app, "GET", "/v1/approval-policies/templates")
            assert status == (200 if allowed else 403)
            assert seen == ([frozenset(held)] if allowed else [frozenset({"approval.view"})])

    run(scenario())


def test_a_key_of_another_member_is_not_revoked_as_ones_own() -> None:
    revoked: list = []
    other = SimpleNamespace(id=uuid4(), member_id=uuid4())

    class Keys:
        async def list_api_keys(self, ctx, page):
            return SimpleNamespace(items=(other,), next_cursor=None)

        async def revoke_api_key(self, ctx, key_id):
            revoked.append(key_id)

    async def scenario() -> None:
        app = _app(machine_access=Keys())
        status, _, _ = await _call(app, "DELETE", f"/v1/me/api-keys/{other.id}")
        assert status == 404 and revoked == []

    run(scenario())
