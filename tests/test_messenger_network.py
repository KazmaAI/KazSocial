"""Messenger behind NetworkPort, against its own simulator. Every name and word is made up."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import CredentialsRefused, NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.ports import (
    OutgoingContent,
    ProposedAction,
    answering_with,
    verifying_with,
)
from kazsocial.modules.networks.messenger.adapters.network import MessengerNetwork
from kazsocial.modules.networks.messenger.simulator import (
    PAGE, PERSON, MessengerSimulator, check_doubles, message,
)
from kazsocial.options.gates import lent_stand_ins
from kazsocial.testing.permits import _permit_for_check

_AT = 1_700_000_000_000
_REF = "secret://00000000-0000-7000-8000-0000000000bb"


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")


def _network(sim: MessengerSimulator) -> MessengerNetwork:
    config = lent_stand_ins(MessengerNetwork)
    config.update(check_doubles())
    config["http"] = sim
    config.update(app_id="1", app_secret_ref=_REF, verify_token_ref=_REF)
    return MessengerNetwork(config)


def _permit(ctx: Context, account: str, expired: bool = False) -> object:
    return _permit_for_check(
        ctx.tenant_id, "conversations.send_private", "messenger.network", account, "", "",
        expired=expired,
    )


def _send(sim: MessengerSimulator, expired: bool = False):
    ctx, account = _ctx(), uuid4()
    content = OutgoingContent(text="Made up answer.", language="en", extras={"effect_id": uuid4()})
    return asyncio.run(_network(sim).send_private(
        ctx, _permit(ctx, str(account), expired), account, PERSON, content))


def test_a_webhook_is_verified_over_the_raw_body() -> None:
    sim = MessengerSimulator()
    net = _network(sim)
    headers, body = sim.webhook(message("made up", _AT))
    with verifying_with(sim.secret):
        assert asyncio.run(net.verify_webhook(headers, body)) is True
        assert asyncio.run(net.verify_webhook(headers, body + b" ")) is False
        assert asyncio.run(net.verify_webhook({}, body)) is False
        assert asyncio.run(net.verify_webhook({"x-hub-signature-256": "sha256=é"}, body)) is False


def test_the_challenge_needs_the_account_token() -> None:
    net = _network(MessengerSimulator())
    query = {"hub.mode": "subscribe", "hub.verify_token": "made-up", "hub.challenge": "42"}
    with answering_with("made-up"):
        assert asyncio.run(net.accept_challenge(query)) == "42"
    with answering_with("other"):
        assert asyncio.run(net.accept_challenge(query)) is None
    assert asyncio.run(net.accept_challenge(query)) is None


def test_receive_takes_messages_and_edits_and_drops_a_bad_one_alone() -> None:
    sim = MessengerSimulator()
    bad = message("made up", _AT, number=2)
    bad["message"]["text"] = 7
    echo = message("made up", _AT, number=3)
    echo["message"]["is_echo"] = True
    edit = {"sender": {"id": PERSON}, "recipient": {"id": PAGE}, "timestamp": _AT + 1,
            "message_edit": {"mid": "made-up-mid-1", "text": "changed", "num_edit": 1}}
    _headers, body = sim.webhook(bad, message("made up", _AT), echo, edit)
    first, second = asyncio.run(_network(sim).receive({}, body))
    assert (first.kind, first.external_id, first.external_account_id) == (
        "messenger.message", "made-up-mid-1", PAGE)
    assert first.reply_window_ends_at == first.occurred_at + timedelta(hours=24)
    assert first.conversation_external_id == PERSON
    assert second.edited_at is not None and second.text == "changed"
    assert asyncio.run(_network(sim).receive({}, b'{"object":"page","entry":7}')) == ()


def test_every_floor_answers_and_the_window_closes() -> None:
    net = _network(MessengerSimulator())

    class Proposed(ProposedAction):
        __slots__ = ()
        answered_kind = "messenger.message"
        answered_at = datetime.now(timezone.utc) - timedelta(hours=25)
        reply_window_open = True

    proposed = Proposed("conversations.send_private", uuid4(), interaction_id=uuid4(),
                        person_id=uuid4(), text="made up")
    verdicts = {v.floor_id: v for v in asyncio.run(net.check(None, proposed))}
    assert verdicts["messenger.floor.engaged_first"].allowed is True
    assert verdicts["messenger.floor.standard_window"].allowed is False
    assert verdicts["messenger.floor.disclosure"].needs_person is True
    bare = ProposedAction("conversations.send_private", uuid4(), text="made up")
    verdicts = {v.floor_id: v for v in asyncio.run(net.check(None, bare))}
    assert verdicts["messenger.floor.engaged_first"].allowed is False


def test_a_send_is_done_refused_or_unknown() -> None:
    sim = MessengerSimulator()
    result = _send(sim)
    assert result.outcome is Outcome.DONE and result.external_id == "made-up-sent-1"
    assert json.loads(sim.requests[-1].body)["messaging_type"] == "RESPONSE"
    sim.status, sim.error = 400, {"code": 551}
    assert _send(sim).outcome is Outcome.REFUSED
    sim.status, sim.error = 500, {}
    assert _send(sim).outcome is Outcome.UNKNOWN
    sim.status, sim.error = 400, {"code": 613}
    with pytest.raises(RefusedBeforeEffect) as caught:
        _send(sim)
    assert caught.value.not_before is not None
    sim.status, sim.error = 401, {"code": 190, "error_subcode": 458}
    with pytest.raises(CredentialsRefused):
        _send(sim)


def test_no_permit_sends_nothing() -> None:
    sim = MessengerSimulator()
    assert _send(sim, expired=True).outcome is Outcome.REFUSED
    assert sim.requests == []


def test_what_messenger_does_not_offer_stays_unwired() -> None:
    net = _network(MessengerSimulator())
    for call in (
        net.publish(None, None, None, None), net.reply(None, None, None, "a", None),
        net.delete(None, None, None, "a"), net.deletions(None, None, None),
        net.fetch_new(None, None, None),
    ):
        with pytest.raises(NotWired):
            asyncio.run(call)


def test_reconcile_cannot_tell() -> None:
    effect = uuid4()
    result = asyncio.run(_network(MessengerSimulator()).reconcile(_ctx(), uuid4(), effect))
    assert result.outcome is Outcome.UNKNOWN and result.effect_id == effect


def test_connecting_asks_for_one_page() -> None:
    sim = MessengerSimulator()
    net = _network(sim)
    ctx = _ctx()
    started = asyncio.run(net.start_connect(ctx, uuid4(), "https://example.test/back"))
    assert started.authorization_url.startswith("https://www.facebook.com/v27.0/dialog/oauth?")
    account = asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
    assert account.external_id == PAGE
    with pytest.raises(RefusedBeforeEffect):
        asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
    sim.pages = 2
    started = asyncio.run(net.start_connect(ctx, uuid4(), "https://example.test/back"))
    with pytest.raises(RefusedBeforeEffect):
        asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))


@pytest.mark.parametrize("cut", [False, True])
def test_connecting_again_destroys_the_old_token_only_once_the_new_one_is_stored(cut) -> None:
    old, destroyed = uuid4(), []

    class Database:
        async def transaction(self, _ctx, work):
            class Session:
                async def fetch_value(self, *_):
                    return old

                async def execute(self, sql, *_):
                    if cut and sql.startswith("insert into messenger_account_details"):
                        raise ConnectionError("made up cut")
                    return 1

                async def fetch_one(self, *_):
                    return None

            return await work(Session())

    net = _network(MessengerSimulator())
    ctx = _ctx()
    started = asyncio.run(net.start_connect(ctx, uuid4(), "https://example.test/back"))
    delete = net.config["secrets"].delete

    async def noted(_ctx, ref):
        destroyed.append(ref.id)
        return await delete(_ctx, ref)

    net.config["secrets"].delete = noted
    keep, inner = net.config["database"], Database()

    class Both:
        """The sign-in state from the stand-in, the account row from the fake."""

        async def transaction(self, ctx_, work):
            if work.__name__ == "keep":
                return await inner.transaction(ctx_, work)
            return await keep.transaction(ctx_, work)

        read = transaction

    net.config["database"] = Both()
    if cut:
        with pytest.raises(ConnectionError):
            asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
        assert old not in destroyed
    else:
        asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
        assert old in destroyed

