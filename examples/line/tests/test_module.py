"""The adapter against the simulator. No socket is opened."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

from kazmax.kernel.effects import Outcome
from kazmax.kernel.ids import TenantId
from kazmax.modules.conversations.ports import OutgoingContent, ProposedAction
from kazmax.testing.permits import _permit_for_check
from kazmax_line_network import simulator as line
from kazmax_line_network.adapters.network import LineNetwork

NOW = 1_700_000_000
AT = NOW * 1000


def run(coroutine):
    return asyncio.run(coroutine)


def test_the_vector_on_lines_own_page() -> None:
    adapter = LineNetwork({"secret": "8c570fa6dd201bb328f1c1eac23a96d8"})
    body = b'{"destination":"U8e742f61d673b39c7fff3cecb7536ef0","events":[]}'
    headers = {"X-Line-Signature": "GhRKmvmHys4Pi8DxkF4+EayaH0OqtJtaZxgTD9fMDLs="}
    assert run(adapter.verify_webhook(headers, body)) is True
    assert run(adapter.verify_webhook(headers, body + b" ")) is False
    assert run(LineNetwork().verify_webhook(headers, body)) is False


def test_events_become_interactions_and_unsends_do_not() -> None:
    sim, adapter = line.LineSimulator(), LineNetwork()
    headers, body = sim.webhook(
        line.message("made up", AT, 1), line.unsend("made-up-message-1", AT), line.follow(AT),
        line.unfollow(AT), {**line.message("made up", AT, 9), "mode": "standby"})
    found = run(adapter.receive(headers, body))
    assert [item.kind for item in found] == ["line.message", "line.follow", "line.unfollow"]
    assert found[0].external_id == "made-up-message-1"
    assert [item.external_id for _bot, item in adapter.unsent(body)] == ["made-up-message-1"]
    assert run(adapter.receive({}, b"not json")) == ()


def _send(adapter, account, text="made up answer"):
    tenant = TenantId(uuid4())
    ctx = SimpleNamespace(tenant_id=tenant)
    permit = _permit_for_check(tenant, "line.send", "line.network", str(account), str(uuid4()), "d")
    return run(adapter.send_private(ctx, permit, account, line.USER, OutgoingContent(text, "en")))


def _adapter(sim, **extra):
    return LineNetwork({**line.check_doubles(), "http": sim, "now": NOW, **extra})


def test_the_reply_token_is_used_once_then_push() -> None:
    sim = line.LineSimulator()
    adapter = _adapter(sim)
    headers, body = sim.webhook(line.message("made up", AT))
    run(adapter.receive(headers, body))
    account = uuid4()
    assert _send(adapter, account).outcome is Outcome.DONE
    run(adapter.receive(headers, body))  # a redelivery carries the spent token
    assert _send(adapter, account).outcome is Outcome.DONE
    assert [item.url.rsplit("/", 1)[1] for item in sim.requests] == ["reply", "push"]
    assert json.loads(sim.requests[1].body)["to"] == line.USER


def test_an_old_token_means_push_and_a_block_means_nothing() -> None:
    sim = line.LineSimulator()
    adapter = _adapter(sim, now=NOW + 61)
    run(adapter.receive(*sim.webhook(line.message("made up", AT))))
    assert _send(adapter, uuid4()).detail == "push"
    run(adapter.receive(*sim.webhook(line.unfollow(AT))))
    assert _send(adapter, uuid4()).outcome is Outcome.REFUSED
    assert len(sim.requests) == 1


def test_a_server_error_is_unknown_and_not_retried() -> None:
    sim = line.LineSimulator()
    sim.status = 500
    assert _send(_adapter(sim), uuid4()).outcome is Outcome.UNKNOWN
    assert len(sim.requests) == 1


def test_floors() -> None:
    adapter = LineNetwork()
    answered = ProposedAction("line.send", uuid4(), interaction_id=uuid4(), person_id=uuid4(), text="a")
    assert all(item.allowed for item in run(adapter.check(None, answered)))
    unprompted = ProposedAction("line.send", uuid4(), text="a" * 5001)
    assert not any(item.allowed for item in run(adapter.check(None, unprompted)))
    emoji = ProposedAction("line.send", uuid4(), interaction_id=uuid4(), person_id=uuid4(),
                           text="\U0001F34E" * 2501)
    assert [item.allowed for item in run(adapter.check(None, emoji))] == [True, False]
