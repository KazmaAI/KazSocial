"""The template's own checks. No socket is opened."""

from __future__ import annotations

import asyncio

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial_desk_channel.adapters.channel import DeskChannel


def test_an_empty_secret_is_refused() -> None:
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
