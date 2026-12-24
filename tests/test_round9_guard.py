"""Round 9: what the core stops while a permitted call runs, and one call for copies.

The HTTP client is the real pinned one; every server is on 127.0.0.1. The
database test skips when no disposable database is named.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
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
from kazsocial.modules.flows.services.dispatch import perform_network
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.ports import OutboundRequest, SecretValue
from test_schema_postgres import apply_sql, loaded_schema  # noqa: F401  (the fixture)


def run(coroutine):
    return asyncio.run(coroutine)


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
            with _guard().during(permit) as guard:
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
            with _guard().during(permit) as guard:
                await _send(server.url + "/send")
                _end(permit)
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/look", method="GET")
                assert not guard.broke  # the delivery stands
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/more")
            assert guard.broke and len(server.seen) == 1

    run(scenario())


def test_a_permit_that_ends_while_connecting_is_not_counted_as_a_write() -> None:
    permit = _permit()
    with _guard().during(permit) as guard:
        departure = guard.departs("POST", "https://example.invalid/a", {}, b"x")
        _end(permit)
        with pytest.raises(RefusedBeforeEffect):
            departure.recheck()
    assert not guard.wrote and not guard.lost


# -- a write with no answer --------------------------------------------------


@pytest.mark.parametrize("failure", ["hang up", "500"])
def test_no_write_follows_a_write_with_no_answer(failure) -> None:
    def script(method, path, body, headers):
        if path == "/send":
            return None if failure == "hang up" else (500, b"{}", {})
        return (200, b"{}", {})

    async def scenario() -> None:
        async with _serving(script) as server:
            with _guard().during(_permit()) as guard:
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


def test_a_connection_never_opened_does_not_count() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            # Opened while the first is up, so the two cannot share a port.
            async with _serving() as gone:
                closed = gone.url
            with _guard().during(_permit()) as guard:
                with pytest.raises(DeliveryNotStarted):
                    await _send(closed + "/send")
                assert not guard.wrote and not guard.lost
                await _send(server.url + "/send")
            assert not guard.broke and server.writes() == 1

    run(scenario())


# -- the same request again ----------------------------------------------------


def test_an_answered_write_does_not_leave_again() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit()) as guard:
                await _send(server.url + "/send", headers={"Authorization": "Bearer one"})
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/send", headers={"Authorization": "Bearer one"})
            assert guard.broke and server.writes() == 1

    run(scenario())


def test_two_of_the_same_write_at_once_send_one() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            with _guard().during(_permit()) as guard:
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
            with _guard().during(_permit()) as guard:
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
                # an error told with 200, then a renewed token
                await _send(url + "/soft-error", headers=one)
                await _send(url + "/soft-error", headers={"Authorization": "Bearer two"})
                # a redirect that keeps the body
                await _send(url + "/moved", follow_checked_redirects=True)
            assert not guard.broke and not guard.lost

    run(scenario())


def test_a_call_without_a_permit_is_as_before() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            await _send(server.url + "/token")
            await _send(server.url + "/token")
            assert server.writes() == 2

    run(scenario())


def test_a_task_the_adapter_starts_is_held_until_the_permit_ends() -> None:
    async def scenario() -> None:
        async with _serving() as server:
            permit = _permit()
            go = asyncio.Event()
            late = asyncio.Event()

            async def background():
                await go.wait()
                with pytest.raises(DeliveryUnknown):
                    await _send(server.url + "/send")
                await late.wait()
                await _send(server.url + "/send")

            with _guard().during(permit):
                await _send(server.url + "/send")
                task = asyncio.create_task(background())
            go.set()
            await asyncio.sleep(0.2)
            _end(permit)
            late.set()
            await task
            assert server.writes() == 2

    run(scenario())


# -- what the dispatcher records -------------------------------------------


async def _dispatched(adapter_send, permit=None):
    """``perform_network`` around an adapter whose ``reply`` is *adapter_send*."""
    adapter = SimpleNamespace(reply=adapter_send)
    interaction = SimpleNamespace(account_id=uuid4(), external_id="m1")
    return await perform_network(
        adapter, "reply", "in_reply_to", None, permit or _permit(), interaction, None,
        None, None, target=("m1",),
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


# -- the shipped examples' sends ----------------------------------------------


class _Vault:
    async def resolve(self, ctx, ref):
        del ctx, ref
        return SecretValue("made-up-token")


async def _ship(adapter, method, action, network, target, server, status=None):
    """One send of a shipped example through the dispatcher."""
    tenant, account = TenantId(uuid4()), uuid4()
    permit = _permit(action, network, str(account), tenant)
    interaction = SimpleNamespace(account_id=account, external_id=target)
    return await perform_network(
        adapter, method, "in_reply_to", SimpleNamespace(tenant_id=tenant), permit, interaction,
        None, OutgoingContent("made up answer", "en", extras={"effect_id": uuid4()}), None,
        target=(target,),
    )


def test_line_sends_once_under_the_guard() -> None:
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
            result = await _ship(
                adapter, "send_private", "line.send", "line.network", line.USER, server)
            assert result.outcome is Outcome.DONE
            assert [(m, p) for m, p, _b in server.seen] == [("POST", "/v2/bot/message/push")]

    run(scenario())


def test_bluesky_replies_once_under_the_guard() -> None:
    pytest.importorskip("kazsocial_bluesky_network")
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    def script(method, path, body, headers):
        return (200, b'{"external_id":"r1"}', {})

    async def scenario() -> None:
        async with _serving(script) as server:
            adapter = BlueskyNetwork({
                "http": PinnedHttpClient(), "base_url": server.url, "allow_private": True,
            })
            result = await _ship(
                adapter, "reply", "conversations.reply", "bluesky.network", "m1", server)
            assert result.outcome is Outcome.DONE
            assert [(m, p) for m, p, _b in server.seen] == [("POST", "/reply")]

    run(scenario())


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
            sent = _ship(adapter, "reply", "mastodon.reply", "mastodon.network", "1", server)
            if posted == 500:
                # The example reads a 500 as a refusal. It may have posted.
                with pytest.raises(DeliveryUnknown):
                    await sent
            else:
                assert (await sent).outcome == "done"
            assert server.writes() == 1

    run(scenario())


# -- the copies -------------------------------------------------------------


def test_the_check_takes_the_one_call_for_a_trigger() -> None:
    from kazsocial.testing import network

    assert network._KEEP_COPY.search("select kazsocial_keep_copy('river_notes', array['body']);")


def test_the_runtime_role_may_not_call_it() -> None:
    from kazsocial.composition import prepare_runtime_role

    said: list[str] = []

    class Migrator:
        async def fetch_text(self, sql):
            return "t" if "rolsuper from pg_roles" in sql else ""

        async def execute(self, sql):
            said.append(sql)

    run(prepare_runtime_role(Migrator(), "made_up_app", "made-up"))
    grant = said[0].index("grant execute on all functions")
    revoke = said[0].index(
        "revoke all on function kazsocial_keep_copy(regclass, text[]) from made_up_app")
    assert grant < revoke


def test_one_call_clears_refuses_and_keeps_to_its_row(loaded_schema) -> None:
    tenant, workspace, account, person, message = (str(uuid4()) for _ in range(5))
    one, other = str(uuid4()), str(uuid4())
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

    apply_sql(
        "create table kx_copy_notes (id uuid primary key, tenant_id uuid not null, "
        "account_id uuid not null, external_id text not null, body text not null default '', "
        "extra jsonb);\n"
        "select kazsocial_keep_copy('kx_copy_notes', array['body', 'extra']);\n"
        f"insert into tenants (id, slug, name_en, name_ar) values ('{tenant}', 'kxcopy', 'A', 'A');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'main', 'Main', 'Main');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, "
        f"connected_at) values ('{account}', '{tenant}', '{workspace}', 'place.network', 'a', 'a', "
        "now());\n"
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle, "
        f"first_seen, last_seen) values ('{person}', '{tenant}', '{account}', 'place.network', "
        "'u1', 'h', now(), now());\n"
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        f"visibility, occurred_at, received_at, person_id) values ('{message}', '{tenant}', "
        f"'{account}', 'place.network', 'conversations.mention', 'by-person', 'public', now(), "
        f"now(), '{person}');\n"
        + note(one, "m1") + note(other, "m2")
    )
    try:
        apply_sql(tombstone("content", "m1"))
        # NULL where the column takes it, else empty; the other row is left alone.
        assert held(one) == "|null" and held(other) == 'back|{"a": 1}'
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
