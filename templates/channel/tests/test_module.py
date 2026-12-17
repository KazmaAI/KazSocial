"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_place_channel.adapters.channel import PlaceChannel
from kazmax_place_channel.checks import empty_secret_refused
from kazmax_place_channel.simulator import PlaceChannelSimulator


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = PlaceChannel()
    refused = asyncio.run(adapter.verify_webhook({}, b"", "  "))
    assert refused is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = PlaceChannel()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.health(None, None))
    assert caught.value.option_id == "place.channel"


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
    adapter = PlaceChannel({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_message(object(), object(), "chat", Message()))
    assert fake.calls
    assert getattr(fake.calls[0], "url") == "https://127.0.0.1/place"


def test_a_link_code_works_once() -> None:
    sim = PlaceChannelSimulator()
    sim.send_card("approve")
    assert sim.issue_code("member-1") == "one-time"
    assert sim.redeem("one-time") == "member-1"
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem("one-time")
