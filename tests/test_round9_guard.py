"""Round 9: what the core stops while a permitted call runs, and one call for copies.

The HTTP client is the real pinned one; every server is on 127.0.0.1. The
database test skips when no disposable database is named.
"""

from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import OutgoingContent
from kazsocial.modules.effects.ports import EffectIntent, EffectStatus
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.services.dispatch import perform_network
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.ports import OutboundRequest, SecretValue
from test_guide_answers_bluesky import _load, _unload
from test_module_template import _checked, _copy
from test_schema_postgres import (
    _advisory_session, _finish_session, _lock_count, apply_sql, loaded_schema,  # noqa: F401
)


def run(coroutine):
    return asyncio.run(coroutine)


async def _yes() -> bool:
    """The send is still allowed."""
    return True


def _permit(action="conversations.reply", network="made.network", account="", tenant=None):
    now = datetime.now(timezone.utc)
    return Permit(
        id=uuid4(), tenant_id=tenant or TenantId(uuid4()), action=action, network=network,
        account=account or str(uuid4()), decision_id=uuid4(), issued_at=now,
        expires_at=now + timedelta(seconds=30),
    )


def _end(permit: Permit) -> None:
    object.__setattr__(permit, "expires_at", datetime.now(timezone.utc))


class _Server:
    """Answers each request from *script*: ``(status, body, headers)``, or None to hang up."""

    def __init__(self, script=None) -> None:
        self.seen: list[tuple[str, str, bytes]] = []
        self.script = script or (lambda method, path, body, headers: (200, b"{}", {}))
        self.url = ""

    async def _handle(self, reader, writer) -> None:
        head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
        method, path = head[0].split(" ")[:2]
        headers = {
            name.lower(): value.strip()
            for name, _, value in (line.partition(":") for line in head[1:] if line)
        }
        body = await reader.readexactly(int(headers.get("content-length", "0")))
        self.seen.append((method, path, body))
        answer = self.script(method, path, body, headers)
        if answer is not None:
            status, payload, extra = answer
            lines = [f"HTTP/1.1 {status} Made", f"content-length: {len(payload)}",
                     "connection: close", *(f"{k}: {v}" for k, v in extra.items())]
            writer.write("\r\n".join(lines).encode() + b"\r\n\r\n" + payload)
            await writer.drain()
        writer.close()

    def writes(self) -> int:
        return sum(1 for method, _path, _body in self.seen if method not in ("GET", "HEAD"))


@asynccontextmanager
async def _serving(script=None):
    server = _Server(script)
    listener = await asyncio.start_server(server._handle, "127.0.0.1", 0)
    server.url = f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
    try:
        yield server
    finally:
        listener.close()
        await listener.wait_closed()


def _request(url, method="POST", body=b"made up", headers=None, **more) -> OutboundRequest:
    return OutboundRequest(
        method=method, url=url, body=None if method == "GET" else body, headers=headers or {},
        allow_http=True, allow_private=True, timeout_s=10, **more,
    )


async def _send(url, **more):
    return await PinnedHttpClient().request(None, _request(url, **more))


def _guard():
    from kazsocial.kernel import callguard

    return callguard


# -- the permit ------------------------------------------------------------


def test_an_ended_permit_sends_nothing() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            permit = _permit()
            _end(permit)
            with _guard().during(permit, _yes) as guard:
                for method in ("POST", "GET"):
                    with pytest.raises(RefusedBeforeEffect) as refused:
                        await _send(server.url + "/send", method=method)
                    assert refused.value.reason == "could_not_tell"
            assert guard.broke and server.seen == []

    run(scenario())


def test_after_a_write_an_ended_permit_is_unknown_and_a_refused_read_takes_nothing() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            permit = _permit()
            with _guard().during(permit, _yes) as guard:
                await _send(server.url + "/send")
                _end(permit)
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/look", method="GET")
                assert not guard.broke  # the delivery stands
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/more")
            assert guard.broke and len(server.seen) == 1

    run(scenario())


def test_the_transport_asks_again_before_the_request_leaves(monkeypatch) -> None:
    """The permit ends after the guard let the request through, before it left."""
    departs = _guard().CallGuard.departs

    def and_then_ends(self, *args, **more):
        departure = departs(self, *args, **more)
        _end(self.permit)
        return departure

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                with pytest.raises(RefusedBeforeEffect):
                    await _send(server.url + "/send")
            assert server.seen == [] and not guard.wrote and not guard.lost

    monkeypatch.setattr(_guard().CallGuard, "departs", and_then_ends)
    run(scenario())


@pytest.mark.parametrize("permit_left", ["running", "ended"])
def test_a_task_left_behind_never_writes(permit_left) -> None:
    """Whatever the permit still allows: the call it belonged to has returned."""
    permit = _permit()
    with _guard().during(permit, _yes) as guard:
        # Let through while the call ran, and connecting outlasted it.
        connecting = guard.departs("POST", "https://example.invalid/a", {}, b"x")
    if permit_left == "ended":
        _end(permit)
    with pytest.raises(RefusedBeforeEffect, match="outside a send"):
        connecting.recheck()
    with pytest.raises(RefusedBeforeEffect, match="outside a send"):
        guard.departs("POST", "https://example.invalid/b", {}, b"y")
    # Reads pass, and so does a request that delivers nothing.
    guard.departs("GET", "https://example.invalid/c", {}, None).recheck()
    guard.departs("POST", "https://example.invalid/d", {}, b"z", True).recheck()


def test_the_last_look_refuses_after_a_lost_answer() -> None:
    with _guard().during(_permit(), _yes) as guard:
        first = guard.departs("POST", "https://example.invalid/a", {}, b"x")
        second = guard.departs("POST", "https://example.invalid/b", {}, b"y")
        first.lost()
        with pytest.raises(DeliveryUnknown):
            second.recheck()
    assert guard.broke


def test_a_first_write_after_a_returned_refusal_never_leaves() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            go = asyncio.Event()
            tasks = []

            async def later():
                await go.wait()
                await _send(server.url + "/send")

            async def reply(*_args):
                tasks.append(asyncio.create_task(later()))
                return EffectResult(Outcome.REFUSED, uuid4())

            assert (await _dispatched(reply)).outcome is Outcome.REFUSED
            go.set()
            with pytest.raises(RefusedBeforeEffect, match="outside a send"):
                await tasks[0]
            assert server.seen == []

    run(scenario())


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("follow", [False, True], ids=["not followed", "nowhere to go"])
def test_a_redirect_answer_to_a_write_is_an_accepted_write(status, follow) -> None:
    def script(method, path, body, headers):
        return (status, b"", {} if follow else {"location": "/seen"})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/send", follow_checked_redirects=follow)
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/send", follow_checked_redirects=follow)
                return EffectResult(Outcome.REFUSED, uuid4())

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)
            assert server.writes() == 1

    run(scenario())


@pytest.mark.parametrize("status,stands", [(307, True), (308, True), (303, False)])
def test_a_followed_write_takes_the_answer_of_its_target(status, stands) -> None:
    """307 and 308 send the same write on. After 303 only a read follows."""
    def script(method, path, body, headers):
        if path == "/send":
            return (status, b"", {"location": "/moved"})
        return (403, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                answer = await _send(server.url + "/send", follow_checked_redirects=True)
                assert answer.status == 403
                return EffectResult(Outcome.REFUSED, uuid4())

            if stands:
                assert (await _dispatched(reply)).outcome is Outcome.REFUSED
            else:
                with pytest.raises(DeliveryUnknown):
                    await _dispatched(reply)

    run(scenario())


def test_a_cancel_before_the_answer_was_read_is_a_lost_write(monkeypatch) -> None:
    import httpx

    arrived = []

    async def half(reader, writer) -> None:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nab")
        await writer.drain()
        await asyncio.sleep(30)
        writer.close()

    read = httpx.Response.aiter_bytes

    async def seen(response, *args, **kwargs):
        # The status is in the client's hands: now the cancel means something.
        arrived[0].set()
        async for chunk in read(response, *args, **kwargs):
            yield chunk

    monkeypatch.setattr(httpx.Response, "aiter_bytes", seen)

    async def scenario() -> None:
        arrived.append(asyncio.Event())
        listener = await asyncio.start_server(half, "127.0.0.1", 0)
        url = f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}/send"
        try:
            with _guard().during(_permit(), _yes) as guard:
                sending = asyncio.create_task(_send(url))
                await asyncio.wait_for(arrived[0].wait(), 10)
                sending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await sending
            assert guard.lost and not guard.refusal_stands
        finally:
            listener.close()

    run(scenario())


@pytest.mark.parametrize("wrote", [False, True], ids=["no write seen", "a write seen"])
def test_done_with_no_write_through_the_client_is_logged(wrote, caplog) -> None:
    async def scenario() -> None:
        async with _serving() as server:

            async def reply(*_args):
                await _send(server.url + "/look", method="GET")
                if wrote:
                    await _send(server.url + "/send")
                return _done()

            assert (await _dispatched(reply)).outcome is Outcome.DONE

    with caplog.at_level("WARNING", logger="kazsocial.modules.flows.services.dispatch"):
        run(scenario())
    assert ("no write" in caplog.text) is not wrote


# -- a write with no answer --------------------------------------------------


@pytest.mark.parametrize("failure", ["hang up", "500"])
def test_no_write_follows_a_write_with_no_answer(failure) -> None:
    def script(method, path, body, headers):
        if path == "/send":
            return None if failure == "hang up" else (500, b"{}", {})
        return (200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:
            with _guard().during(_permit(), _yes) as guard:
                if failure == "500":
                    assert (await _send(server.url + "/send")).status == 500
                else:
                    with pytest.raises(DeliveryUnknown):
                        await _send(server.url + "/send")
                await _send(server.url + "/look", method="GET")
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/again", body=b"other")
            assert guard.lost and guard.broke and server.writes() == 1

    run(scenario())


def test_a_connection_never_opened_does_not_count(monkeypatch) -> None:
    import httpx

    inner = httpx.AsyncHTTPTransport.handle_async_request
    failed: list[str] = []

    async def once(self, request):
        if not failed:
            failed.append(str(request.url))
            raise httpx.ConnectError("made up")
        return await inner(self, request)

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                with pytest.raises(DeliveryNotStarted):
                    await _send(server.url + "/send")
                assert not guard.wrote and not guard.lost
                await _send(server.url + "/send")
            assert not guard.broke and server.writes() == 1

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", once)
    run(scenario())


# -- the same request again ----------------------------------------------------


def test_an_answered_write_does_not_leave_again() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                await _send(server.url + "/send", headers={"Authorization": "Bearer one"})
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/send", headers={"Authorization": "Bearer one"})
            assert guard.broke and server.writes() == 1

    run(scenario())


def test_two_of_the_same_write_at_once_send_one() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                found = await asyncio.gather(
                    _send(server.url + "/send"), _send(server.url + "/send"),
                    return_exceptions=True,
                )
            assert sum(isinstance(item, DeliveryUnknown) for item in found) == 1
            assert guard.broke and server.writes() == 1

    run(scenario())


def test_every_correct_shape_passes() -> None:
    once: set[str] = set()

    def script(method, path, body, headers):
        first = path not in once
        once.add(path)
        if path == "/expired-token" and first:
            return (401, b"{}", {})
        if path == "/limited" and first:
            return (429, b"{}", {"retry-after": "0"})
        if path == "/moved":
            return (307, b"", {"location": "/moved-here"})
        return (200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:
            url = server.url
            one = {"Authorization": "Bearer one"}
            with _guard().during(_permit(), _yes) as guard:
                # upload, create, publish by id
                await _send(url + "/upload", body=b"bytes")
                await _send(url + "/create", body=b'{"text":"made up"}')
                await _send(url + "/publish", body=b'{"id":"1"}')
                # a status polled by POST, and by GET
                for _turn in range(3):
                    await _send(url + "/status", body=b'{"id":"1"}', delivers_nothing=True)
                    await _send(url + "/status", method="GET")
                # parts of one file
                for offset in ("0", "4"):
                    await _send(url + "/part", body=b"0000", headers={"Upload-Offset": offset})
                # one RPC path, two operations
                await _send(url + "/rpc", body=b'{"op":"prepare"}')
                await _send(url + "/rpc", body=b'{"op":"commit"}')
                # a new boundary each time
                await _send(url + "/form", body=b"--a1\r\nx\r\n--a1--")
                await _send(url + "/form", body=b"--b2\r\nx\r\n--b2--")
                # a definite refusal, then the same request again
                await _send(url + "/expired-token", headers=one)
                await _send(url + "/expired-token", headers=one)
                await _send(url + "/limited", headers=one)
                await _send(url + "/limited", headers=one)
                # a redirect that keeps the body
                await _send(url + "/moved", follow_checked_redirects=True)
            assert not guard.broke and not guard.lost
            assert [path for _method, path, _body in server.seen] == [
                "/upload", "/create", "/publish", *["/status"] * 6, "/part", "/part",
                "/rpc", "/rpc", "/form", "/form", *["/expired-token"] * 2,
                *["/limited"] * 2, "/moved", "/moved-here",
            ]

    run(scenario())


def test_a_call_without_a_permit_is_as_before() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            await _send(server.url + "/token")
            await _send(server.url + "/token")
            assert server.writes() == 2

    run(scenario())


def test_a_task_the_adapter_starts_never_writes_after_the_call() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            permit = _permit()
            go = asyncio.Event()
            held = asyncio.Event()
            late = asyncio.Event()

            async def background():
                await go.wait()
                with pytest.raises(RefusedBeforeEffect):
                    await _send(server.url + "/send")
                await _send(server.url + "/look", method="GET")
                held.set()
                await late.wait()
                # Also a write never sent before, once the permit is over.
                with pytest.raises(RefusedBeforeEffect):
                    await _send(server.url + "/other", body=b"other")
                await _send(server.url + "/look", method="GET")

            with _guard().during(permit, _yes):
                await _send(server.url + "/send")
                task = asyncio.create_task(background())
            go.set()
            await asyncio.wait_for(held.wait(), 10)
            _end(permit)
            late.set()
            await task
            assert server.writes() == 1

    run(scenario())


# -- what the dispatcher records -------------------------------------------


async def _dispatched(adapter_send, permit=None):
    """``perform_network`` around an adapter whose ``reply`` is *adapter_send*."""
    adapter = SimpleNamespace(reply=adapter_send)
    interaction = SimpleNamespace(account_id=uuid4(), external_id="m1")
    return await perform_network(
        adapter, "reply", "in_reply_to", None, permit or _permit(), interaction, None,
        None, None, target=("m1",), still_allowed=_yes,
    )


def _done() -> EffectResult:
    return EffectResult(Outcome.DONE, uuid4(), external_id="x1")


def test_a_caught_refusal_is_never_recorded_as_sent() -> None:
    async def scenario() -> None:
        async with _serving() as server:

            async def reply(*_args):
                await _send(server.url + "/send")
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/send")
                return _done()

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)

    run(scenario())


def test_a_caught_refusal_with_nothing_sent_is_refused() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            permit = _permit()
            _end(permit)

            async def reply(*_args):
                with pytest.raises(RefusedBeforeEffect):
                    await _send(server.url + "/send")
                return _done()

            with pytest.raises(RefusedBeforeEffect) as refused:
                await _dispatched(reply, permit)
            assert refused.value.reason == "could_not_tell" and server.seen == []

    run(scenario())


@pytest.mark.parametrize("claim", ["raised", "returned"])
def test_nothing_was_done_is_not_believed_after_a_lost_write(claim) -> None:
    def script(method, path, body, headers):
        return (503, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/send")
                if claim == "raised":
                    raise RefusedBeforeEffect("made up", reason="made_up")
                return EffectResult(Outcome.REFUSED, uuid4())

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)

    run(scenario())


def test_a_definite_refusal_stays_a_refusal() -> None:
    def script(method, path, body, headers):
        return (403, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/send")
                return EffectResult(Outcome.REFUSED, uuid4())

            assert (await _dispatched(reply)).outcome is Outcome.REFUSED

    run(scenario())


@pytest.mark.parametrize("claim", ["raised", "returned"])
@pytest.mark.parametrize("then", ["nothing", "a read"])
def test_a_refusal_after_an_answered_send_is_unknown(claim, then) -> None:
    def script(method, path, body, headers):
        return (500 if method == "GET" else 200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/send")
                if then == "a read":
                    await _send(server.url + "/look", method="GET")
                if claim == "raised":
                    raise RefusedBeforeEffect("made up", reason="could_not_tell")
                return EffectResult(Outcome.REFUSED, uuid4())

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)

    run(scenario())


def test_an_upload_and_then_a_refused_create_stays_a_refusal() -> None:
    def script(method, path, body, headers):
        return (403 if path == "/create" else 200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/upload", delivers_nothing=True)
                await _send(server.url + "/create")
                return EffectResult(Outcome.REFUSED, uuid4())

            assert (await _dispatched(reply)).outcome is Outcome.REFUSED

    run(scenario())


@pytest.mark.parametrize("claim", ["raised", "returned"])
def test_an_unflagged_success_leaves_no_refusal(claim) -> None:
    def script(method, path, body, headers):
        return (403 if path == "/create" else 200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/upload")
                await _send(server.url + "/create")
                if claim == "raised":
                    raise RefusedBeforeEffect("made up", reason="could_not_tell")
                return EffectResult(Outcome.REFUSED, uuid4())

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)

    run(scenario())


@pytest.mark.parametrize("status", [401, 429])
def test_a_permit_that_ends_after_a_definite_refusal_is_a_refusal(status) -> None:
    def script(method, path, body, headers):
        return (status, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:
            permit = _permit()

            async def reply(*_args):
                assert (await _send(server.url + "/send")).status == status
                _end(permit)
                await _send(server.url + "/send")

            with pytest.raises(RefusedBeforeEffect) as refused:
                await _dispatched(reply, permit)
            assert refused.value.reason == "could_not_tell" and server.writes() == 1

    run(scenario())


# -- still allowed? ---------------------------------------------------------


@pytest.mark.parametrize("answer", ["no", "an error", "too slow", "no question"])
def test_a_write_not_confirmed_at_the_last_moment_is_refused(answer, monkeypatch) -> None:
    monkeypatch.setattr(_guard(), "_ASK_S", 0.2)

    async def ask() -> bool:
        if answer == "an error":
            raise OSError("made up")
        if answer == "too slow":
            await asyncio.sleep(30)
        return False

    async def scenario() -> None:
        async with _serving() as server:

            async def reply(*_args):
                await _send(server.url + "/send")

            with pytest.raises(RefusedBeforeEffect) as refused:
                await perform_network(
                    SimpleNamespace(reply=reply), "reply", "in_reply_to", None, _permit(),
                    SimpleNamespace(account_id=uuid4(), external_id="m1"), None, None, None,
                    target=("m1",), still_allowed=None if answer == "no question" else ask,
                )
            assert refused.value.reason == "could_not_tell" and server.seen == []

    run(scenario())


def test_only_a_delivery_write_is_asked_about_and_each_once() -> None:
    asked = []

    async def ask() -> bool:
        # The question runs outside the guard: what it sends is not the adapter's.
        asked.append(_guard().current())
        return True

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), ask):
                await _send(server.url + "/look", method="GET")
                await _send(server.url + "/token", delivers_nothing=True)
                assert asked == []
                await _send(server.url + "/one", body=b"1")
                await _send(server.url + "/two", body=b"2")
            assert asked == [None, None] and server.writes() == 3

    run(scenario())


def test_a_later_write_no_longer_allowed_leaves_the_call_unknown() -> None:
    answers = [True, False]

    async def ask() -> bool:
        return answers.pop(0)

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), ask) as guard:
                await _send(server.url + "/one", body=b"1")
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/two", body=b"2")
            assert guard.broke and server.writes() == 1

    run(scenario())


@pytest.mark.parametrize("status", [300, 305, 999])
def test_a_status_the_guard_does_not_know_is_no_refusal(status) -> None:
    def script(method, path, body, headers):
        return (status, b"", {})

    async def scenario() -> None:
        async with _serving(script) as server:

            async def reply(*_args):
                await _send(server.url + "/send")
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/other", body=b"other")
                return EffectResult(Outcome.REFUSED, uuid4())

            with pytest.raises(DeliveryUnknown):
                await _dispatched(reply)
            assert server.writes() == 1

    run(scenario())


@pytest.mark.parametrize("where", ["header", "query", "form", "json"])
def test_a_renewed_credential_does_not_send_again(where) -> None:
    def with_token(url, token):
        more = {}
        if where == "header":
            more["headers"] = {"Authorization": f"Bearer {token}"}
        elif where == "query":
            url += f"?access_token={token}"
        elif where == "form":
            more["body"] = f"access_token={token}&text=made+up".encode()
        else:
            more["body"] = json.dumps({"access_token": token, "text": "made up"}).encode()
        return url, more

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                url, more = with_token(server.url + "/send", "one")
                await _send(url, **more)
                url, more = with_token(server.url + "/send", "two")
                with pytest.raises(DeliveryUnknown):
                    await _send(url, **more)
            assert guard.broke and server.writes() == 1

    run(scenario())


def test_a_write_that_never_left_is_not_counted_as_seen() -> None:
    with _guard().during(_permit(), _yes) as guard:
        guard.departs("POST", "https://example.invalid/a", {}, b"x").withdrawn()
        assert not guard.saw_write


@pytest.mark.parametrize("url", [
    "https://example.invalid/interactions/a b/TOKENtoken1234567890/callback",
    "https://example.invalid/base path/x/TOKENtoken1234567890/callback",
    "https://example.invalid/bot123:TOKEN token/sendMessage",
    "https://[bad/TOKENtoken1234567890",
])
def test_no_token_is_shown_whatever_the_path_holds(url) -> None:
    from kazsocial.modules.security.ports import safe_url

    shown = safe_url(url)
    assert "TOKEN" not in shown and "token" not in shown.replace("/***", "")
    assert "TOKEN" not in repr(OutboundRequest("POST", url))


# -- the shipped examples' sends ----------------------------------------------


class _Vault:
    async def resolve(self, ctx, ref):
        del ctx, ref
        return SecretValue("made-up-token")


async def _ship(adapter, method, action, network, target, server, still_allowed=_yes):
    """One send of a shipped example through the dispatcher."""
    tenant, account = TenantId(uuid4()), uuid4()
    permit = _permit(action, network, str(account), tenant)
    interaction = SimpleNamespace(account_id=account, external_id=target)
    return await perform_network(
        adapter, method, "in_reply_to", SimpleNamespace(tenant_id=tenant), permit, interaction,
        None, OutgoingContent("made up answer", "en", extras={"effect_id": uuid4()}), None,
        target=(target,), still_allowed=still_allowed,
    )


async def _no() -> bool:
    return False


async def _sent_only_while_allowed(ship, server, allowed: bool) -> None:
    if allowed:
        assert (await ship(_yes)).outcome is Outcome.DONE
        return
    with pytest.raises(RefusedBeforeEffect):
        await ship(_no)


_ALLOWED = pytest.mark.parametrize("allowed", [True, False], ids=["allowed", "no longer"])


@_ALLOWED
def test_line_sends_once_under_the_guard(allowed) -> None:
    line = pytest.importorskip("kazsocial_line_network.simulator")
    from kazsocial_line_network.adapters.network import LineNetwork

    def script(method, path, body, headers):
        return (200, json.dumps({"sentMessages": [{"id": "s1"}]}).encode(), {})

    async def scenario() -> None:
        async with _serving(script) as server:
            adapter = LineNetwork({
                **line.check_doubles(), "http": PinnedHttpClient(), "base_url": server.url,
                "allow_private": True,
            })
            await _sent_only_while_allowed(lambda ask: _ship(
                adapter, "send_private", "line.send", "line.network", line.USER, server, ask,
            ), server, allowed)
            assert [(m, p) for m, p, _b in server.seen] == (
                [("POST", "/v2/bot/message/push")] if allowed else [])

    run(scenario())


@_ALLOWED
def test_bluesky_replies_once_under_the_guard(allowed) -> None:
    pytest.importorskip("kazsocial_bluesky_network")
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    def script(method, path, body, headers):
        return (200, b'{"external_id":"r1"}', {})

    async def scenario() -> None:
        async with _serving(script) as server:
            adapter = BlueskyNetwork({
                "http": PinnedHttpClient(), "base_url": server.url, "allow_private": True,
            })
            await _sent_only_while_allowed(lambda ask: _ship(
                adapter, "reply", "conversations.reply", "bluesky.network", "m1", server, ask,
            ), server, allowed)
            assert [(m, p) for m, p, _b in server.seen] == (
                [("POST", "/reply")] if allowed else [])

    run(scenario())


class _Switches:
    async def engaged_for(self, ctx, **kwargs):
        del ctx, kwargs
        return None


class _Journal:
    """One row, as the effect journal keeps it."""

    row = None

    async def in_transaction(self):
        return False

    async def begin(self, ctx, intent, slot=None):
        del ctx, intent, slot
        self.row = SimpleNamespace(
            id=uuid4(), status=EffectStatus.RUNNING, external_id=None, detail="", attempt=1)
        return SimpleNamespace(claimed=True, record=self.row)

    async def refuse(self, ctx, effect_id, *, detail):
        del ctx, effect_id
        self.row.status, self.row.detail = EffectStatus.REFUSED, detail

    async def finish(self, ctx, effect_id, result):
        del ctx, effect_id
        self.row.status = {
            Outcome.DONE: EffectStatus.DONE, Outcome.REFUSED: EffectStatus.REFUSED,
            Outcome.UNKNOWN: EffectStatus.UNKNOWN,
        }[result.outcome]
        self.row.external_id, self.row.detail = result.external_id, result.detail
        return self.row


@pytest.mark.parametrize("posted", [200, 500])
def test_mastodon_replies_once_and_a_500_is_not_a_refusal(posted) -> None:
    pytest.importorskip("kazsocial_mastodon_network")
    from kazsocial_mastodon_network.adapters.network import MastodonNetwork

    def script(method, path, body, headers):
        if method == "GET":
            return (200, b'{"id":"1","visibility":"public"}', {})
        return (posted, b'{"id":"9"}', {})

    class Settings:
        async def value(self, ctx, key):
            del ctx
            found = {"mastodon.account.bot": "true", "mastodon.rate.max_per_5_min": 100}
            return found.get(key, "read")

    async def scenario() -> None:
        async with _serving(script) as server:
            adapter = MastodonNetwork({
                "http": PinnedHttpClient(), "base_url": server.url, "settings": Settings(),
                "secrets": _Vault(), "token_ref": f"secret://{uuid4()}",
            })
            tenant, account = TenantId(uuid4()), str(uuid4())
            permit = replace(
                _permit("mastodon.reply", "mastodon.network", account, tenant),
                content_digest="digest")
            journal = _Journal()

            async def act(record):
                return await perform_network(
                    adapter, "reply", "in_reply_to", SimpleNamespace(tenant_id=tenant), permit,
                    SimpleNamespace(account_id=account, external_id="1"), None,
                    OutgoingContent("made up answer", "en", extras={"effect_id": record.id}),
                    None, target=("1",), still_allowed=_yes,
                )

            intent = EffectIntent(
                kind="mastodon.reply", target=account, idempotency_key="made-up-1",
                request_digest="digest", network="mastodon.network",
            )
            result = await EffectService(journal, _Switches(), None).perform(
                SimpleNamespace(tenant_id=tenant), intent, act, autonomous=False,
                permit=permit,
            )
            # The example reads a 500 as a refusal. It may have posted.
            expected = Outcome.DONE if posted == 200 else Outcome.UNKNOWN
            assert result.outcome is expected and result.effect_id == journal.row.id
            assert result.external_id == ("9" if posted == 200 else None)
            assert server.writes() == 1

    run(scenario())


# -- the copies -------------------------------------------------------------


def test_the_check_takes_a_module_whose_only_trigger_is_the_one_call(tmp_path) -> None:
    dest = tmp_path / "network"
    _copy(dest, "network", "river")
    sql = next(dest.rglob("0001_notes.sql")).read_text(encoding="utf-8")
    assert "select kazsocial_keep_copy('river_notes', array['body']);" in sql
    # The starter's touch trigger updates the row's time. It declares no function
    # of its own, and no other trigger.
    lowered = sql.lower()
    triggers = [line.strip() for line in lowered.splitlines() if "create trigger" in line]
    assert triggers == [
        "create trigger river_notes_touch before update on river_notes",
    ]
    assert "create function" not in lowered
    checked = _checked(dest, "river.network", "kazsocial-river-network")
    assert checked.returncode == 0, checked.stdout
    assert "No problems." in checked.stdout


def test_the_reading_of_the_files_takes_the_one_call(tmp_path) -> None:
    """Without the database: the check's run hides this once it proved a deletion."""
    from kazsocial.testing.network import problems

    dest = tmp_path / "network"
    _copy(dest, "network", "reed")
    module, installed = _load(dest, "reed")
    try:
        assert problems(module, installed) == []
    finally:
        _unload(dest, "reed")


def test_the_runtime_role_may_not_call_it(loaded_schema) -> None:
    from kazsocial.composition import prepare_runtime_role

    name = "kx_role_" + uuid4().hex[:8]

    class Migrator:
        async def fetch_text(self, sql):
            return apply_sql(sql + ";").strip()

        async def execute(self, sql):
            apply_sql(sql)

    may = "select has_function_privilege('{}', '{}', 'execute');"
    try:
        run(prepare_runtime_role(Migrator(), name, "made-up"))
        assert apply_sql(may.format(
            name, "kazsocial_keep_copy(regclass, text[])")).strip() == "f"
        # What a module's writes call, it may.
        assert apply_sql(may.format(
            name, "kazsocial_copy_hold(uuid, uuid, text)")).strip() == "t"
    finally:
        apply_sql(f"drop owned by {name}; drop role {name};")


def test_one_call_clears_refuses_and_keeps_to_its_row(loaded_schema) -> None:
    tenant, workspace, account, person, message = (str(uuid4()) for _ in range(5))
    one, other, foreign = str(uuid4()), str(uuid4()), str(uuid4())
    note = lambda row, external: (  # noqa: E731
        "insert into kx_copy_notes (id, tenant_id, account_id, external_id, body, extra) values "
        f"('{row}', '{tenant}', '{account}', '{external}', 'back', '{{\"a\":1}}');"
    )
    tombstone = lambda subject, external: (  # noqa: E731
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"('{uuid4()}', '{tenant}', '{account}', '{external}', '{subject}', 'deleted', now());"
    )
    held = lambda row: apply_sql(  # noqa: E731
        f"select body || '|' || coalesce(extra::text, 'null') from kx_copy_notes "
        f"where id = '{row}';").strip()

    def refused(statement: str) -> None:
        apply_sql(
            "do $$ begin\n"
            f"{statement}\n"
            "raise exception 'accepted';\n"
            "exception when others then\n"
            "if sqlerrm <> 'active tombstone refuses text' then raise; end if;\n"
            "end $$;"
        )

    stored = "".join(
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        f"visibility, occurred_at, received_at) values ('{uuid4()}', '{tenant}', '{account}', "
        f"'place.network', 'conversations.mention', '{external}', 'public', now(), now());"
        for external in ("m1", "m2"))
    apply_sql(
        "create table kx_copy_notes (id uuid primary key, tenant_id uuid not null, "
        "account_id uuid not null, external_id text not null, body text not null default '', "
        "extra jsonb);\n"
        "select kazsocial_keep_copy('kx_copy_notes', array['body', 'extra']);\n"
        f"insert into tenants (id, slug, name_en, name_ar) values ('{tenant}', 'kxcopy', 'A', 'A');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'main', 'Main', 'Main');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, "
        f"connected_at) values ('{account}', '{tenant}', '{workspace}', 'place.network', '{account}', 'a', "
        "now());\n"
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle, "
        f"first_seen, last_seen) values ('{person}', '{tenant}', '{account}', 'place.network', "
        "'u1', 'h', now(), now());\n"
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        f"visibility, occurred_at, received_at, person_id) values ('{message}', '{tenant}', "
        f"'{account}', 'place.network', 'conversations.mention', 'by-person', 'public', now(), "
        f"now(), '{person}');\n"
        + stored + note(one, "m1") + note(other, "m2")
        # Another organisation's row, which row security keeps the runtime from making.
        + "set session_replication_role = replica;\n"
        "insert into kx_copy_notes (id, tenant_id, account_id, external_id, body) values "
        f"('{foreign}', '{uuid4()}', '{account}', 'm1', 'back');"
        "\nreset session_replication_role;"
    )
    try:
        apply_sql(tombstone("content", "m1"))
        # NULL where the column takes it, else empty; the other row is left alone.
        assert held(one) == "|null" and held(other) == 'back|{"a": 1}'
        assert held(foreign) == "back|null"
        refused(f"update kx_copy_notes set body = 'front' where id = '{one}';")
        refused(note(str(uuid4()), "m1"))
        late = str(uuid4())
        apply_sql(note(late, "by-person"))
        # A person tombstone clears what their messages were copied to, and only that.
        apply_sql(tombstone("person", "m2"))
        assert held(other) == 'back|{"a": 1}'
        apply_sql(tombstone("person", "u1"))
        assert held(late) == "|null" and held(other) == 'back|{"a": 1}'
        refused(note(str(uuid4()), "by-person"))
    finally:
        apply_sql(
            "drop trigger kazsocial_copy_kx_copy_notes on conv_network_deletions;\n"
            "drop table kx_copy_notes;"
        )


@contextmanager
def _copies(columns="array['body']", table="kx_late_notes", extra="", declared="body text"):
    """An organisation, an account, a person with one message, and a table of copies."""
    ids = SimpleNamespace(**{
        name: str(uuid4())
        for name in ("tenant", "workspace", "account", "person", "message", "note")
    })
    ids.table = table
    ids.note_sql = lambda row, external, column="body", value="'kept'": (
        f"insert into {table} (id, tenant_id, account_id, external_id, {column}) values "
        f"('{row}', '{ids.tenant}', '{ids.account}', '{external}', {value});")
    ids.tombstone = lambda subject, external: (
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"('{uuid4()}', '{ids.tenant}', '{ids.account}', '{external}', '{subject}', "
        "'deleted', now());")
    ids.hold = f"select kazsocial_copy_hold('{ids.tenant}', '{ids.account}', 'by-person');"
    ids.lock_person = (
        "select pg_advisory_xact_lock(hashtextextended("
        f"'kazsocial-person:{ids.tenant}:{ids.account}:u1', 0));")
    ids.person_sql = lambda row, external: (
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
        f"handle, first_seen, last_seen) values ('{row}', '{ids.tenant}', '{ids.account}', "
        f"'place.network', '{external}', 'h', now(), now());")
    ids.message_sql = lambda row, external, person, age="1 hour": (
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
        "external_id, visibility, occurred_at, received_at, person_id) values "
        f"('{row}', '{ids.tenant}', '{ids.account}', 'place.network', "
        f"'conversations.mention', '{external}', 'public', now() - interval '{age}', now(), "
        f"'{person}');")
    try:
        apply_sql(
            f"{extra}create table {table} (id uuid primary key, tenant_id uuid not null, "
            f"account_id uuid not null, external_id text not null, {declared});\n"
            f"select kazsocial_keep_copy('{table}', {columns});\n"
            f"insert into tenants (id, slug, name_en, name_ar) values "
            f"('{ids.tenant}', 'kx{ids.tenant[:8]}', 'A', 'A');\n"
            "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
            f"('{ids.workspace}', '{ids.tenant}', 'main', 'Main', 'Main');\n"
            "insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, "
            f"handle, connected_at) values ('{ids.account}', '{ids.tenant}', '{ids.workspace}', "
            f"'place.network', '{ids.account}', 'a', now());\n"
            + ids.person_sql(ids.person, "u1")
            + ids.message_sql(ids.message, "by-person", ids.person)
            # Stored messages with no author: a copy needs its message.
            + "".join(
                "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
                "external_id, visibility, occurred_at, received_at) values "
                f"('{uuid4()}', '{ids.tenant}', '{ids.account}', 'place.network', "
                f"'conversations.mention', '{external}', 'public', now(), now());"
                for external in ("m1", "m2"))
        )
        yield ids
    finally:
        # The triggers on the deletions table outlive the module's table.
        apply_sql(
            "do $$ declare found record; begin\n"
            "for found in select tgname from pg_trigger where not tgisinternal "
            "and tgrelid = 'conv_network_deletions'::regclass "
            f"and pg_get_triggerdef(oid) like '%{table}%' loop\n"
            "execute format('drop trigger %I on conv_network_deletions', found.tgname);\n"
            "end loop; end $$;\n"
            f"drop table if exists {table};"
        )


def _refuses(statement: str) -> None:
    apply_sql(
        "do $$ begin\n"
        f"{statement}\n"
        "raise exception 'accepted';\n"
        "exception when others then\n"
        "if sqlerrm <> 'active tombstone refuses text' then raise; end if;\n"
        "end $$;"
    )


def _not_stored(statement: str) -> None:
    apply_sql(
        "do $$ begin\n"
        f"{statement}\n"
        "raise exception 'accepted';\n"
        "exception when others then\n"
        "if sqlerrm not like '%no stored message of an open account%' then raise; end if;\n"
        "end $$;"
    )


def test_a_copy_needs_its_message_stored_on_an_open_account(loaded_schema) -> None:
    with _copies() as ids:
        _not_stored(ids.note_sql(str(uuid4()), "never-came"))
        apply_sql(ids.note_sql(ids.note, "m1"))
        apply_sql(
            "update conv_accounts set status = 'disconnected', withdrawn_at = now() "
            f"where id = '{ids.account}';")
        _not_stored(ids.note_sql(str(uuid4()), "m2"))
        _not_stored(f"update {ids.table} set body = 'newer' where id = '{ids.note}';")
        # Clearing is not a copy of words.
        apply_sql(f"update {ids.table} set body = '' where id = '{ids.note}';")
        assert _body(ids, ids.note) == ""


def test_a_column_named_twice_is_refused(loaded_schema) -> None:
    apply_sql(
        "create table kx_twice_notes (id uuid primary key, tenant_id uuid not null, "
        "account_id uuid not null, external_id text not null, body text);")
    try:
        with pytest.raises(AssertionError, match="twice"):
            apply_sql("select kazsocial_keep_copy('kx_twice_notes', array['body', 'body']);")
    finally:
        apply_sql("drop table kx_twice_notes;")


def _body(ids, row) -> str:
    return apply_sql(f"select body from {ids.table} where id = '{row}';").strip()


def test_an_earlier_message_of_a_person_who_came_back_gets_no_copy(loaded_schema) -> None:
    with _copies() as ids:
        returned = str(uuid4())
        apply_sql(
            ids.tombstone("person", "u1")
            # As intake does when the person writes again: the deletion is lifted,
            # the old row gives up the platform's id, and a new row takes it.
            + "update conv_network_deletions set lifted_at = now() "
            f"where account_id = '{ids.account}' and subject = 'person';"
            "update conv_people set external_user_id = 'gone:' || id::text "
            f"where id = '{ids.person}';"
            + ids.person_sql(returned, "u1")
            # One from before the deletion arrives late, and one written after it.
            + ids.message_sql(str(uuid4()), "old", returned, "2 hours")
            + ids.message_sql(str(uuid4()), "new", returned, "-1 second")
        )
        for external in ("by-person", "old"):
            _refuses(ids.note_sql(str(uuid4()), external))
        row = str(uuid4())
        apply_sql(ids.note_sql(row, "new"))
        assert _body(ids, row) == "kept"


def test_a_composite_with_one_empty_field_holds_words(loaded_schema) -> None:
    with _copies(
        "array['pair']", "kx_pair_notes", "create type kx_pair as (a text, b text);\n",
        "pair kx_pair",
    ) as ids:
        try:
            apply_sql(ids.tombstone("content", "m1"))
            _refuses(ids.note_sql(str(uuid4()), "m1", "pair", "row('words', null)::kx_pair"))
        finally:
            apply_sql("alter table kx_pair_notes drop column pair; drop type kx_pair;")


def test_a_long_table_name_gets_its_triggers(loaded_schema) -> None:
    with _copies(table="kx_" + "n" * 58) as ids:
        apply_sql(ids.note_sql(ids.note, "m1"))
        apply_sql(ids.tombstone("content", "m1"))
        assert _body(ids, ids.note) == ""


_WAITING = "classid = 0 and objid = {} and objsubid = 1 and {}granted"


def _until(seen, what: str) -> None:
    deadline = time.time() + 15
    while not seen():
        if time.time() > deadline:
            raise AssertionError(what)
        time.sleep(0.05)


def _overlap(pause: int, writer_sql: str, deleter_sql: str):
    """The writer runs up to the pause, the deletion runs into it, then the writer goes on."""
    holder = _advisory_session(
        f"select pg_advisory_lock({pause}); select pg_sleep(45);\n")
    writer = deleter = None
    try:
        _until(lambda: _lock_count(_WAITING.format(pause, "")), "the pause was not taken")
        # Terse: the error's first line is what the test reads.
        named = "\\set VERBOSITY terse\nset statement_timeout = '30s';\nset application_name = "
        writer = _advisory_session(named + "'kx_writer';\n" + writer_sql)
        _until(lambda: _lock_count(_WAITING.format(pause, "not ")), "the writer did not pause")
        deleter = _advisory_session(named + "'kx_deleter';\n" + deleter_sql)
        # On an advisory lock or on a row: either way it is the writer it waits for.
        behind = (
            "select count(*) from pg_stat_activity d join pg_stat_activity w "
            "on w.pid = any (pg_blocking_pids(d.pid)) "
            "where d.application_name = 'kx_deleter' and w.application_name = 'kx_writer';"
        )
        _until(lambda: int(apply_sql(behind)) > 0, "the deletion did not wait for the writer")
        apply_sql(
            "select pg_terminate_backend(pid) from pg_locks where locktype = 'advisory' "
            f"and granted and classid = 0 and objid = {pause} and objsubid = 1;")
        ended = []
        for proc in (writer, deleter):
            try:
                _finish_session(proc, 20)
                ended.append("")
            except AssertionError as exc:
                ended.append(str(exc))
        return ended
    finally:
        for proc in (holder, writer, deleter):
            if proc is not None and proc.poll() is None:
                proc.kill()


def test_a_person_deletion_waits_for_a_copy_being_written(loaded_schema) -> None:
    with _copies() as ids:
        pause = 88009001
        ended = _overlap(
            pause,
            "begin;\n" + ids.note_sql(ids.note, "by-person")
            + f"\nselect pg_advisory_lock({pause});\ncommit;\n",
            "begin;\n" + ids.lock_person + ids.tombstone("person", "u1") + "\ncommit;\n",
        )
        assert ended == ["", ""], ended
        assert _body(ids, ids.note) == ""


@pytest.mark.parametrize("first", ["holds", "does not hold"])
def test_updating_a_copy_while_it_is_deleted(loaded_schema, first) -> None:
    """Holding first, both finish. Without it one is ended, and runs again."""
    with _copies() as ids:
        apply_sql(ids.note_sql(ids.note, "by-person"))
        pause = 88009002
        writer = (
            "begin;\n" + (ids.hold if first == "holds" else "")
            + f"select 1 from {ids.table} where id = '{ids.note}' for update;\n"
            f"select pg_advisory_lock({pause});\n"
            f"update {ids.table} set body = 'newer' where id = '{ids.note}';\ncommit;\n"
        )
        deleter = (
            "begin;\nselect kazsocial_hold_external("
            f"'{ids.tenant}', '{ids.account}', 'by-person');\n"
            + ids.tombstone("content", "by-person") + "\ncommit;\n"
        )
        ended = _overlap(pause, writer, deleter)
        if first == "holds":
            assert ended == ["", ""], ended
        else:
            failed = [index for index, error in enumerate(ended) if error]
            assert len(failed) == 1 and "deadlock detected" in ended[failed[0]], ended
            if failed == [1]:
                apply_sql(deleter)
            else:
                # The words are gone by now, so the new ones are refused.
                _refuses(f"update {ids.table} set body = 'newer' where id = '{ids.note}';")
        assert _body(ids, ids.note) == ""


# -- what the check counts as a send ------------------------------------------


def test_the_check_counts_a_send_as_the_guard_does() -> None:
    from kazsocial.testing.binding import _sends

    made = OutboundRequest
    url = "https://example.invalid/a"
    assert not _sends([
        made("GET", url), made("HEAD", url), made("OPTIONS", url),
        made("POST", url, delivers_nothing=True),
    ])
    assert _sends([made("GET", url), made("POST", url)])


def test_discord_encodes_what_it_puts_in_a_path() -> None:
    pytest.importorskip("kazsocial_discord_channel")
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    asked = []

    class Client:
        async def request(self, ctx, request):
            asked.append(request.url)
            return SimpleNamespace(status=204)

    run(DiscordChannel({"http": Client()}).acknowledge(None, None, "a b/to?ken #1"))
    assert asked[0].endswith("/interactions/a%20b/to%3Fken%20%231/callback"), asked


# -- only a credential is no part of what a delivery is -------------------------


@pytest.mark.parametrize("where", ["form", "json", "query"])
@pytest.mark.parametrize("name", ["token", "signature"])
def test_a_field_that_names_an_operation_keeps_two_writes_apart(name, where) -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes):
                for value in ("first", "second"):
                    url, more = server.url + "/confirm", {
                        "headers": {"Authorization": "Bearer made-up"}}
                    if where == "form":
                        more["body"] = f"{name}={value}".encode()
                    elif where == "json":
                        more["body"] = json.dumps({name: value}).encode()
                    else:
                        url += f"?{name}={value}"
                    await _send(url, **more)
            assert server.writes() == 2

    run(scenario())


def test_a_path_that_only_begins_with_bot_keeps_two_writes_apart() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes):
                await _send(server.url + "/botany/send")
                await _send(server.url + "/bottles/send")
            assert server.writes() == 2

    run(scenario())


@pytest.mark.parametrize("where", ["telegram path", "token alone", "token twice"])
def test_a_renewed_credential_of_any_place_does_not_send_again(where) -> None:
    def with_token(url, token):
        if where == "telegram path":
            return f"{url}/bot123456:{token}/sendMessage", {"body": b"text=made+up"}
        more = {"body": f"token={token}&text=made+up".encode()}
        if where == "token twice":
            more["headers"] = {"Authorization": f"Bearer {token}"}
        return url + "/send", more

    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit(), _yes) as guard:
                url, more = with_token(server.url, "made-up-one")
                await _send(url, **more)
                url, more = with_token(server.url, "made-up-two")
                with pytest.raises(DeliveryUnknown):
                    await _send(url, **more)
            assert guard.broke and server.writes() == 1

    run(scenario())


# -- the approved template's trial refuses as the ordinary one does ------------


def _tried(approved: str, unavailable: str = "refuses"):
    """The template trial at the strictest setting, over an adapter that does as told."""
    from kazsocial.testing.binding import _template_sends
    from kazsocial.options.gates import UNAVAILABLE_TEMPLATE

    calls, out = [], []

    async def deliver(content):
        does = unavailable if content.template_id == UNAVAILABLE_TEMPLATE else approved
        if does in ("sends", "writes then refuses"):
            calls.append(OutboundRequest("POST", "https://example.invalid/a"))
        if does == "returns a refusal":
            return EffectResult(Outcome.REFUSED, uuid4())
        if does == "sends":
            return EffectResult(Outcome.DONE, uuid4())
        if does == "breaks":
            raise TypeError("made up")
        raise RefusedBeforeEffect("made up", reason="made_up")

    run(_template_sends(
        SimpleNamespace(id="sample.network"), object(), "send_private", deliver,
        OutgoingContent(text="made up", language="en"), calls, True, out))
    return [item.code for item in out]


@pytest.mark.parametrize("approved", ["refuses", "returns a refusal", "sends"])
def test_a_strict_template_sender_may_refuse_either_way(approved) -> None:
    assert _tried(approved) == []


def test_a_template_refused_after_it_was_sent_is_said() -> None:
    assert _tried("writes then refuses") == ["sent_before_refusing"]


def test_an_unavailable_template_is_refused_outright() -> None:
    assert _tried("sends", "returns a refusal") == []
    assert _tried("sends", "breaks") == ["sent_an_unavailable_template"]
