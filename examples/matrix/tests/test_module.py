"""The module's own tests: the adapter against in-memory homeservers. No socket."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.security.ports import SecretValue
from kazsocial_matrix_network.adapters.network import MatrixNetwork
from kazsocial_matrix_network.simulator import MatrixSimulator

ME = "@desk:alpha.test"
PERSON = "@sam:alpha.test"
CTX = SimpleNamespace(tenant_id=uuid4())


class Database:
    async def transaction(self, ctx, work):
        class Session:
            async def fetch_one(self, sql, args=()):
                return {"token_ref": "00000000-0000-7000-8000-0000000000aa"}

        return await work(Session())


class Secrets:
    async def resolve(self, ctx, ref):
        return SecretValue(json.dumps({"homeserver": "https://alpha.test", "token": "made-up"}))


class Store:
    async def get_account(self, ctx, account_id):
        return SimpleNamespace(external_id=ME)


class Permit:
    def allows(self, *args):
        return True


def world():
    sim = MatrixSimulator()
    server = sim.server("alpha.test")
    server.account(ME, "made-up")
    adapter = MatrixNetwork(
        {"http": sim, "database": Database(), "secrets": Secrets(), "store": Store()})
    return sim, server, adapter


def poll(adapter, cursor):
    return asyncio.run(adapter.fetch_new(CTX, uuid4(), cursor))


def joined(server, adapter):
    cursor = poll(adapter, None).cursor
    room = server.open_direct(PERSON, ME)
    cursor = poll(adapter, cursor).cursor  # joins
    return room, cursor


def content(text="an answer", effect=None):
    return SimpleNamespace(text=text, extras={"effect_id": effect or uuid4()})


def send(adapter, room, what):
    return asyncio.run(adapter.send_private(CTX, Permit(), uuid4(), room, what))


def test_history_is_not_answered_and_a_message_is_read_once() -> None:
    _sim, server, adapter = world()
    room = server.open_direct(PERSON, ME)
    server.join_now(room, ME)
    server.say(room, PERSON, "old")
    first = poll(adapter, None)
    assert first.interactions == ()
    server.say(room, PERSON, "hello")
    second = poll(adapter, first.cursor)
    assert [i.text for i in second.interactions] == ["hello"]
    assert second.interactions[0].conversation_external_id == room
    assert poll(adapter, second.cursor).interactions == ()


def test_edit_redaction_and_leaving() -> None:
    _sim, server, adapter = world()
    room, cursor = joined(server, adapter)
    original = server.say(room, PERSON, "hello")
    server.say(room, PERSON, "beep", msgtype="m.notice")
    server.edit(room, PERSON, original, "hello again")
    page = poll(adapter, cursor)
    assert [(i.external_id, i.text) for i in page.interactions] == [
        (original, "hello"), (original, "hello again")]
    assert page.interactions[1].edited_at is not None
    server.redact(room, PERSON, original)
    server.redact(room, PERSON, "$older", old=True)
    server.leave(room, PERSON)
    page = poll(adapter, page.cursor)
    assert [i.kind for i in page.interactions] == [
        "matrix.redacted", "matrix.redacted", "matrix.left"]
    assert [i.external_id for i in page.interactions[:2]] == [original, "$older"]


def test_a_limited_timeline_is_filled_and_a_refused_token_starts_again() -> None:
    _sim, server, adapter = world()
    room, cursor = joined(server, adapter)
    for number in range(120):
        server.say(room, PERSON, f"message {number}")
    page = poll(adapter, cursor)
    assert [i.text for i in page.interactions] == [f"message {n}" for n in range(120)]
    server.forget_tokens()
    server.say(room, PERSON, "after")
    again = poll(adapter, page.cursor)
    assert [i.text for i in again.interactions] == ["after"]


def test_a_rate_limit_says_when_to_come_back() -> None:
    _sim, server, adapter = world()
    server.faults.append("sync_429")
    try:
        poll(adapter, None)
    except RefusedBeforeEffect as exc:
        assert exc.reason == "rate_limited"
        assert exc.not_before > datetime.now(timezone.utc)
    else:
        raise AssertionError("not refused")


def test_an_encrypted_room_is_neither_joined_nor_answered() -> None:
    _sim, server, adapter = world()
    cursor = poll(adapter, None).cursor
    room = server.open_direct(PERSON, ME, encrypted=True)
    poll(adapter, cursor)
    assert ME not in server.rooms[room]["members"]
    server.join_now(room, ME)
    assert send(adapter, room, content()).outcome is Outcome.REFUSED
    assert server.sends == []


def test_a_lost_answer_is_unknown_and_reconcile_finds_the_one_send() -> None:
    _sim, server, adapter = world()
    room, _cursor = joined(server, adapter)
    effect = uuid4()
    server.faults.append("lose_send")
    assert send(adapter, room, content(effect=effect)).outcome is Outcome.UNKNOWN
    found = asyncio.run(adapter.reconcile(CTX, uuid4(), effect))
    assert found.outcome is Outcome.DONE and found.external_id
    assert len(server.sends) == 1
    assert server.sends[0]["msgtype"] == "m.notice"


def test_no_send_after_the_person_left_or_without_a_permit() -> None:
    _sim, server, adapter = world()
    room, _cursor = joined(server, adapter)
    refused = asyncio.run(adapter.send_private(CTX, object(), uuid4(), room, content()))
    assert refused.outcome is Outcome.REFUSED
    server.leave(room, PERSON)
    assert send(adapter, room, content()).outcome is Outcome.REFUSED
    assert server.sends == []
