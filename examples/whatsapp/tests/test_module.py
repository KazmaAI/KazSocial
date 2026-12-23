"""The module's own checks. No socket is opened."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazmax.kernel.errors import NotWired, RefusedBeforeEffect
from kazmax.modules.conversations.ports import ProposedAction, verifying_with
from kazmax_whatsapp_network.adapters.network import WhatsappNetwork
from kazmax_whatsapp_network.simulator import WhatsappSimulator

run = asyncio.run
NOW = 1_700_000_000


def test_the_signature_is_over_the_raw_body() -> None:
    sim, adapter = WhatsappSimulator(), WhatsappNetwork()
    headers, body = sim.signed(sim.message("wamid.1", NOW, "hello"))
    with verifying_with(sim.app_secret):
        assert run(adapter.verify_webhook(headers, body)) is True
        assert run(adapter.verify_webhook(headers, body + b" ")) is False
        assert run(adapter.verify_webhook({}, body)) is False
    assert run(adapter.verify_webhook(headers, body)) is False  # no secret


def test_the_challenge_needs_the_verify_token() -> None:
    adapter = WhatsappNetwork({"verify_token": "made-up-token"})
    query = {"hub.mode": "subscribe", "hub.verify_token": "made-up-token", "hub.challenge": "42"}
    assert run(adapter.accept_challenge(query)) == "42"
    assert run(adapter.accept_challenge({**query, "hub.verify_token": "other"})) is None
    assert run(WhatsappNetwork().accept_challenge(query)) is None
    assert run(adapter.accept_challenge({})) is None


def test_several_entries_become_several_messages_with_a_24_hour_window() -> None:
    sim = WhatsappSimulator()
    headers, body = sim.signed(
        sim.message("wamid.1", NOW, "hello"),
        sim.message("wamid.2", NOW + 1, "مرحبا", sender="15550000002"),
        sim.status("wamid.out-1", "delivered"),
    )
    found = run(WhatsappNetwork().receive(headers, body))
    assert [item.external_id for item in found] == ["wamid.1", "wamid.2"]
    assert (found[0].reply_window_ends_at - found[0].occurred_at).total_seconds() == 86400


@pytest.mark.parametrize("word", ["STOP", "stop please", "إلغاء", "توقف"])
def test_an_opt_out_word_is_a_block_event_and_no_message(word: str) -> None:
    sim = WhatsappSimulator()
    found = run(WhatsappNetwork().receive(*sim.signed(sim.message("wamid.1", NOW, word))))
    assert [item.kind for item in found] == ["wacloud.opt_out"]
    assert found[0].text == ""


def test_an_edit_and_a_delete_forget_the_original() -> None:
    sim, adapter = WhatsappSimulator(), WhatsappNetwork()
    gone = sim.message("wamid.9", NOW, kind="revoke", revoke={"original_message_id": "wamid.1"})
    edited = sim.message("wamid.8", NOW, kind="edit", edit={
        "original_message_id": "wamid.2", "message": {"type": "text", "text": {"body": "new"}},
    })
    found = run(adapter.receive(*sim.signed(gone, edited)))
    assert [(item.kind, item.external_id, item.text) for item in found] == [
        ("wacloud.deleted", "wamid.1", ""), ("wacloud.deleted", "wamid.2", ""),
        ("wacloud.message", "wamid.8", "new"),
    ]


@pytest.mark.parametrize("body", [b"", b"\xff", b"[]", b'{"entry": 3}', b"[" * 100_000])
def test_a_body_of_another_shape_reads_nothing(body: bytes) -> None:
    assert run(WhatsappNetwork().receive({}, body)) == ()


def _allowed(**facts: object) -> dict[str, bool]:
    class Settings:
        async def value(self, ctx, setting_id):
            return "person@example.test"

    proposed = SimpleNamespace(**{
        "answered_kind": "wacloud.message", "reply_window_open": True,
        "person_blocked": False, **facts,
    })
    adapter = WhatsappNetwork({"settings": Settings()})
    return {item.floor_id: item.allowed for item in run(adapter.check(None, proposed))}


def test_the_floors() -> None:
    assert all(_allowed().values())
    assert not _allowed(reply_window_open=False)["wacloud.floor.service_window"]
    assert not _allowed(reply_window_open=None)["wacloud.floor.service_window"]
    assert not _allowed(person_blocked=True)["wacloud.floor.opt_out"]
    assert not _allowed(answered_kind="")["wacloud.floor.reply_only"]
    missing = run(WhatsappNetwork().check(None, ProposedAction("conversations.send_private", uuid4())))
    assert not any(item.allowed for item in missing)


def _send(status: int, answer: dict, template: object = None):
    from kazmax.kernel.permit import Permit

    class Settings:
        async def value(self, ctx, setting_id):
            return 4096

    class Http:
        requests: list = []

        async def request(self, ctx, request):
            self.requests.append(request)
            return SimpleNamespace(status=status, body=json.dumps(answer).encode())

    adapter = WhatsappNetwork({**WhatsappNetwork.for_check(), "settings": Settings()})
    adapter.config["wacloud.http"] = http = Http()
    content = SimpleNamespace(text="hi", template_id=template, extras={"effect_id": uuid4()})

    class Anything(Permit):  # a stand-in that covers the call; the adapter only asks allows()
        def __init__(self) -> None:
            pass

        def allows(self, *args):
            return True

    ctx = SimpleNamespace(tenant_id=uuid4())
    return run(adapter.send_private(ctx, Anything(), uuid4(), "15550000001", content)), http


def test_sends_and_their_answers() -> None:
    done, http = _send(200, {"messages": [{"id": "wamid.out"}]})
    assert (done.outcome.value, done.external_id) == ("done", "wamid.out")
    assert json.loads(http.requests[-1].body)["to"] == "15550000001"
    assert _send(400, {"error": {"code": 131047}})[0].outcome.value == "refused"
    assert _send(500, {})[0].outcome.value == "unknown"
    with pytest.raises(RefusedBeforeEffect):
        _send(429, {"error": {"code": 130429}})
    with pytest.raises(RefusedBeforeEffect):
        _send(200, {}, template=uuid4())


def test_no_permit_sends_nothing() -> None:
    content = SimpleNamespace(text="hi", template_id=None, extras={})
    result = run(WhatsappNetwork().send_private(None, None, "a", "1", content))
    assert result.outcome.value == "refused"


def test_a_method_with_no_platform_call_is_not_wired() -> None:
    with pytest.raises(NotWired):
        run(WhatsappNetwork().publish(None, None, None, None))
