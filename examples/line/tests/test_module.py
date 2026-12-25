"""The adapter against the simulator. No socket is opened."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.ports import (
    EventEffect, OutgoingContent, ProposedAction, ReplyToken, ReplyTokenState, verifying_with,
)
from kazsocial.modules.governor.ports import JudgedAction
from kazsocial.testing.permits import _permit_for_check
from kazsocial_line_network import simulator as line
from kazsocial_line_network.adapters.network import LineNetwork

AT = 1_700_000_000_000


def run(coroutine):
    return asyncio.run(coroutine)


def test_the_vector_on_lines_own_page() -> None:
    adapter = LineNetwork()
    body = b'{"destination":"U8e742f61d673b39c7fff3cecb7536ef0","events":[]}'
    headers = {"X-Line-Signature": "GhRKmvmHys4Pi8DxkF4+EayaH0OqtJtaZxgTD9fMDLs="}
    with verifying_with("8c570fa6dd201bb328f1c1eac23a96d8"):
        assert run(adapter.verify_webhook(headers, body)) is True
        assert run(adapter.verify_webhook(headers, body + b" ")) is False
    assert run(adapter.verify_webhook(headers, body)) is False  # no secret: closed


def test_events_and_messages_and_the_reply_token() -> None:
    sim, adapter = line.LineSimulator(), LineNetwork()
    headers, body = sim.webhook(
        line.message("made up", AT, 1), line.unsend("made-up-message-1", AT, 2), line.follow(AT, 3),
        line.unfollow(AT, 4), {**line.message("made up", AT, 9), "mode": "standby"},
        {**line.unfollow(AT, 10), "mode": "standby"})
    found = run(adapter.receive(headers, body))
    assert [item.kind for item in found] == [
        "line.message", "line.unsend", "line.follow", "line.unfollow",
        "line.message", "line.unfollow"]
    assert [item.withdrawals_only for item in found] == [False] * 4 + [True, False]
    assert found[4].reply_token == "" and found[4].conversation_external_id is None
    assert adapter.EVENT_EFFECTS == {
        "line.follow": EventEffect.UNBLOCKS, "line.unfollow": EventEffect.BLOCKS,
        "line.unsend": EventEffect.DELETES,
    }
    assert adapter.UNBLOCKING_KINDS == frozenset({"line.message"})
    message, unsent = found[0], found[1]
    assert message.reply_token == "made-up-token-1"
    assert message.reply_token_expires_at.timestamp() == AT / 1000 + 60
    assert message.reply_window_ends_at.timestamp() == AT / 1000 + 7 * 86400
    assert unsent.external_id == "made-up-message-1"
    assert run(adapter.receive({}, b"not json")) == ()


def test_a_message_sent_again_with_a_wrong_time_is_read_for_a_stop_alone() -> None:
    sim, adapter = line.LineSimulator(), LineNetwork()
    event = line.message("stop", AT, 1)
    headers, body = sim.webhook(
        {**event, "timestamp": 99_999_999_999_999, "deliveryContext": {"isRedelivery": True}})
    (found,) = run(adapter.receive(headers, body))
    assert found.text == "stop" and found.withdrawals_only
    assert found.reply_token == "" and found.reply_window_ends_at is None


class Database:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def transaction(self, ctx, work):
        if self.fail:
            raise ConnectionError("the database is away")

        class Session:
            async def fetch_all(self, sql, args=()):
                return [{"access_token_ref": "00000000-0000-7000-8000-0000000000aa"}]

        return await work(Session())


def adapter_with(sim, **extra) -> LineNetwork:
    return LineNetwork({**line.check_doubles(), "database": Database(), "http": sim, **extra})


def send(adapter, token: ReplyToken | None = None, text="made up answer"):
    tenant, account = TenantId(uuid4()), uuid4()
    ctx = SimpleNamespace(tenant_id=tenant)
    permit = _permit_for_check(tenant, "line.send", "line.network", str(account), str(uuid4()), "d")
    content = OutgoingContent(
        text, "en", extras={"effect_id": uuid4()},
        **({} if token is None else {"reply_token": token}))
    result = run(adapter.send_private(ctx, permit, account, line.USER, content))
    assert result.effect_id == content.extras["effect_id"]
    return result


def test_a_ready_token_replies_and_every_other_state_pushes() -> None:
    sim = line.LineSimulator()
    adapter = adapter_with(sim)
    assert send(adapter, ReplyToken(ReplyTokenState.READY, "made-up-token")).outcome is Outcome.DONE
    for state in (ReplyTokenState.NONE, ReplyTokenState.EXPIRED, ReplyTokenState.SPENT):
        assert send(adapter, ReplyToken(state)).outcome is Outcome.DONE
    assert [item.url.rsplit("/", 1)[1] for item in sim.requests] == ["reply", "push", "push", "push"]
    assert sim.requests[0].url == "https://api.line.me/v2/bot/message/reply"
    assert json.loads(sim.requests[1].body)["to"] == line.USER
    assert ["X-Line-Retry-Key" in item.headers for item in sim.requests] == [False, True, True, True]


def test_a_rate_limit_names_a_time_and_a_quota_does_not() -> None:
    sim = line.LineSimulator()
    sim.rate_limited = 1
    with pytest.raises(RefusedBeforeEffect) as refused:
        send(adapter_with(sim))
    assert refused.value.reason == "rate_limited" and refused.value.not_before is not None
    sim = line.LineSimulator()
    sim.status, sim.message_text = 429, "You have reached your monthly limit."
    assert send(adapter_with(sim)).outcome is Outcome.REFUSED


def test_a_failed_read_is_could_not_tell() -> None:
    sim = line.LineSimulator()
    with pytest.raises(RefusedBeforeEffect) as refused:
        send(adapter_with(sim, database=Database(fail=True)))
    assert refused.value.reason == "could_not_tell"
    assert sim.requests == []


def test_a_server_error_is_unknown_and_not_retried() -> None:
    sim = line.LineSimulator()
    sim.status = 500
    assert send(adapter_with(sim)).outcome is Outcome.UNKNOWN
    assert len(sim.requests) == 1


def test_only_lines_invalid_reply_token_asks_for_a_rerun_at_once() -> None:
    ready = ReplyToken(ReplyTokenState.READY, "made-up-token")
    sim = line.LineSimulator()
    sim.lapsed.add("made-up-token")
    before = datetime.now(timezone.utc)
    with pytest.raises(RefusedBeforeEffect) as refused:
        send(adapter_with(sim), ready)
    assert refused.value.reason == "reply_token_invalid"
    assert before <= refused.value.not_before <= datetime.now(timezone.utc)
    assert len(sim.requests) == 1
    for status, message, token in (
        (400, "The request body has 1 error(s)", ready),
        (403, "Invalid reply token", ready),
        (400, "Invalid reply token", ReplyToken(ReplyTokenState.SPENT)),  # a push
    ):
        sim = line.LineSimulator()
        sim.status, sim.message_text = status, message
        assert send(adapter_with(sim), token).outcome is Outcome.REFUSED


def test_floors() -> None:
    adapter = LineNetwork()
    ids = {"interaction_id": uuid4(), "person_id": uuid4()}
    answered = JudgedAction("line.send", uuid4(), text="a", person_blocked=False, **ids)
    assert all(item.allowed for item in run(adapter.check(None, answered)))
    for proposed, broken in (
        (ProposedAction("line.send", uuid4(), text="a" * 5001),
         {"line.floor.answer_only", "line.floor.text_length", "line.floor.not_blocked"}),
        (ProposedAction("line.send", uuid4(), text="\U0001F34E" * 2501, **ids),
         {"line.floor.text_length", "line.floor.not_blocked"}),
        (JudgedAction("line.send", uuid4(), text="a", person_blocked=True, **ids),
         {"line.floor.not_blocked"}),
    ):
        refused = {item.floor_id for item in run(adapter.check(None, proposed)) if not item.allowed}
        assert refused == broken
