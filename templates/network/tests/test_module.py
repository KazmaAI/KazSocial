"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazmax.kernel.errors import NotWired
from kazmax_place_network.adapters.network import PlaceNetwork
from kazmax_place_network.checks import empty_secret_refused
from kazmax_place_network.simulator import PlaceSimulator


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = PlaceNetwork()
    refused = asyncio.run(adapter.verify_webhook({"x-place-secret": "  "}, b""))
    assert refused is False
    assert asyncio.run(adapter.verify_webhook({}, b"")) is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = PlaceNetwork()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.fetch_new(None, None, None))
    assert caught.value.option_id == "place.network"


def test_floors_check_and_capabilities_answer() -> None:
    from kazmax.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, NetworkFloor, ProposedAction,
    )

    adapter = PlaceNetwork()
    floors = asyncio.run(adapter.floors(None))
    assert isinstance(floors[0], NetworkFloor)
    assert floors[0].id == "place.floor.one_rule"
    missing = asyncio.run(adapter.check(None, None))
    assert isinstance(missing[0], FloorVerdict)
    assert missing[0].allowed is False
    seen = asyncio.run(adapter.check(None, ProposedAction("place.publish", "account")))
    assert seen[0].allowed is False
    caps = asyncio.run(adapter.capabilities(None, None))
    assert isinstance(caps, NetworkCapabilities)
    assert caps.reply_window is False
    assert caps.extras["intake"] == "polling"


def test_publish_refuses_a_permit_that_does_not_cover_the_call() -> None:
    class Fake:
        def __init__(self) -> None:
            self.calls: list[object] = []

        async def request(self, ctx: object, request: object) -> object:
            del ctx
            self.calls.append(request)
            return request

    class Content:
        text = "hello"

    fake = Fake()
    adapter = PlaceNetwork({"http": fake})
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(object(), object(), object(), Content()))
    assert fake.calls == []


def test_the_simulator_keeps_text_inside_the_process() -> None:
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.publish("a reply") == "made-up-1"
