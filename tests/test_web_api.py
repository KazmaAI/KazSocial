"""The web application, called directly as ASGI: no socket, no database. Every
name, address and secret here is made up."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.api.handlers import Deps
from kazsocial.api.http import COOKIE, Application
from kazsocial.modules.effects.ports import IdempotencyStorePort, Reservation, ReserveState
from kazsocial.modules.effects.services.idempotency import IdempotencyService
from kazsocial.modules.identity.ports import SessionGrant, SignInOutcome
from kazsocial.modules.identity.services.sign_in import SignInStep
from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
from kazsocial.modules.tenancy.ports import MemberStatus
from test_start import run

ORIGIN = "https://social.example.test"
TENANT, MEMBER, USER = uuid4(), uuid4(), uuid4()


class Keys(IdempotencyStorePort):
    def __init__(self) -> None:
        self.rows: dict = {}

    async def reserve(self, ctx, scope, key, request_digest, *, ttl_s=86400.0):
        row = self.rows.get((scope, key))
        if row is None:
            self.rows[(scope, key)] = [request_digest, None]
            return Reservation(ReserveState.NEW)
        if row[0] != request_digest:
            return Reservation(ReserveState.MISMATCH)
        if row[1] is None:
            return Reservation(ReserveState.IN_PROGRESS)
        return Reservation(ReserveState.REPLAY, row[1])

    async def complete(self, ctx, scope, key, response):
        self.rows[(scope, key)][1] = response

    async def release(self, ctx, scope, key):
        self.rows.pop((scope, key), None)

    async def purge_expired(self, ctx):
        return 0


class Sessions:
    async def resolve(self, token):
        if token != "good":
            return None
        return SimpleNamespace(id=uuid4(), user_id=USER, tenant_id=TENANT)


class Members:
    async def member_for_user(self, ctx, user_id):
        return SimpleNamespace(id=MEMBER, status=MemberStatus.ACTIVE)


class Suspending:
    def __init__(self) -> None:
        self.calls = 0

    async def suspend(self, ctx, member_id, reason):
        self.calls += 1
        return {"status": "suspended"}


class SigningIn:
    mail = None

    async def sign_in_password(self, email, password, device):
        if password != "made-up password":
            return SignInStep(SignInOutcome.FAILED)
        later = datetime.now(timezone.utc) + timedelta(hours=1)
        return SignInStep(SignInOutcome.SUCCEEDED, SessionGrant(uuid4(), "made-up-token", later))


def _app(allowed: bool = True, **more):
    async def may(ctx, member_id, permission, workspace_id):
        return allowed

    return Application(Deps(
        public_origin=ORIGIN, limiter=InProcessRateLimiter({}), sessions=Sessions(),
        members=Members(), may=may, idempotency=IdempotencyService(Keys()), **more))


async def _call(app, method, path, body=None, *, headers=(), cookie=True, origin=ORIGIN):
    sent: list = []
    raw = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
    found = [(b"content-type", b"application/json")] if raw else []
    if cookie:
        found.append((b"cookie", f"{COOKIE}=good".encode()))
    if origin:
        found.append((b"origin", origin.encode()))
    found += [(k.encode(), v.encode()) for k, v in headers]
    chunks = [{"type": "http.request", "body": raw, "more_body": False}]

    async def receive():
        return chunks.pop(0)

    async def send(message):
        sent.append(message)

    await app({"type": "http", "method": method, "path": path, "query_string": b"",
               "headers": found, "client": ("192.0.2.9", 1)}, receive, send)
    head = {k.decode(): v.decode() for k, v in sent[0]["headers"]}
    data = sent[1]["body"]
    return sent[0]["status"], head, json.loads(data) if data else None


def test_errors_are_problems_in_the_callers_language_with_security_headers() -> None:
    async def scenario() -> None:
        status, head, body = await _call(
            _app(), "GET", "/v1/members", cookie=False, headers=[("accept-language", "ar")])
        assert (status, body["code"]) == (401, "no_session")
        assert head["content-type"] == "application/problem+json"
        assert body["title"] == "سجّل الدخول أولا."
        assert head["x-request-id"] == body["request_id"]
        assert head["referrer-policy"] == "no-referrer" and "ratelimit" in head

    run(scenario())


def test_an_unbuilt_route_answers_501_with_its_option() -> None:
    async def scenario() -> None:
        status, _, body = await _call(_app(), "GET", "/v1/channel-messages")
        assert (status, body["option_id"]) == (501, "api.v1.channels")

    run(scenario())


def test_another_sites_form_changes_nothing() -> None:
    async def scenario() -> None:
        service = Suspending()
        app = _app(member_service=service)
        path = f"/v1/members/{uuid4()}/suspend"
        key = [("idempotency-key", "made-up-key-1")]
        for origin in ("https://evil.example.test", None):
            status, _, _ = await _call(
                app, "POST", path, {"reason": "x"}, headers=key, origin=origin)
            assert status == 403
        status, _, _ = await _call(
            app, "POST", path, b"reason=x", headers=key + [("content-type", "text/plain")])
        assert status == 415
        assert service.calls == 0

    run(scenario())


def test_a_repeat_with_one_key_does_the_work_once() -> None:
    async def scenario() -> None:
        service = Suspending()
        app = _app(member_service=service)
        path = f"/v1/members/{uuid4()}/suspend"
        key = [("idempotency-key", "made-up-key-2")]
        first = await _call(app, "POST", path, {"reason": "x"}, headers=key)
        again = await _call(app, "POST", path, {"reason": "x"}, headers=key)
        assert first[0] == again[0] == 200 and first[2] == again[2]
        assert service.calls == 1
        other = await _call(app, "POST", path, {"reason": "y"}, headers=key)
        assert other[0] == 409
        assert (await _call(app, "POST", path, {"reason": "x"}))[0] == 400

    run(scenario())


def test_a_permission_not_held_and_a_body_too_large_are_refused() -> None:
    async def scenario() -> None:
        assert (await _call(_app(False), "GET", "/v1/members"))[0] == 403
        status, _, _ = await _call(
            _app(), "POST", "/v1/auth/password", b"x" * 70_000, cookie=False,
            headers=[("content-length", "1")])
        assert status == 413

    run(scenario())


def test_signing_in_sets_a_locked_down_cookie_and_never_shows_the_token() -> None:
    async def scenario() -> None:
        app = _app(sign_in=SigningIn())
        given = {"email": "a@example.test", "password": "made-up password"}
        status, head, body = await _call(app, "POST", "/v1/auth/password", given, cookie=False)
        cookie = head["set-cookie"]
        assert status == 200 and cookie.startswith(f"{COOKIE}=made-up-token;")
        for part in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
            assert part in cookie
        assert "made-up-token" not in json.dumps(body)
        status, _, _ = await _call(
            app, "POST", "/v1/auth/password", {**given, "password": "wrong"}, cookie=False)
        assert status == 401
        status, _, body = await _call(
            app, "POST", "/v1/auth/password/forgot", {"email": "a@example.test"}, cookie=False)
        assert (status, body["option_id"]) == (501, "identity.mail.smtp")

    run(scenario())
