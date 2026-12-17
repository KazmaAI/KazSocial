"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_desk_channel.adapters.channel import DeskChannel
from kazmax_desk_channel.checks import empty_secret_refused
from kazmax_desk_channel.simulator import DeskChannelSimulator


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = DeskChannel()
    refused = asyncio.run(adapter.verify_webhook({}, b"", "  "))
    assert refused is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = DeskChannel()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.health(None, None))
    assert caught.value.option_id == "desk.channel"


def test_send_message_calls_the_http_port_and_does_not_finish() -> None:
    class Fake:
        def __init__(self) -> None:
            self.calls: list[object] = []

        async def request(self, ctx: object, request: object) -> object:
            del ctx
            self.calls.append(request)
            return request

    class Message:
        text = "hello"

    fake = Fake()
    adapter = DeskChannel({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_message(object(), object(), "chat", Message()))
    assert fake.calls == []


def test_a_link_code_works_once() -> None:
    sim = DeskChannelSimulator()
    sim.send_card("approve", "draft-1", "1", ("approve",))
    assert sim.cards[0]["version"] == "1"
    assert sim.cards[0]["buttons"] == ("approve",)
    with pytest.raises(ValueError, match="card has no buttons"):
        sim.send_card("approve", "draft-1", "1")
    with pytest.raises(ValueError, match="unbound card"):
        sim.send_card("approve", "", "")
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert first != "one-time"
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem(first)
