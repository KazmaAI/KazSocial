"""A platform that delivers over a connection it holds open: the core's side of it."""

from __future__ import annotations

import asyncio

import pytest

from kazsocial.kernel.errors import DeliveryUnknown
from kazsocial.modules.conversations.ports import StreamEvent
from kazsocial.modules.runtime.services.streams import pump
from kazsocial.modules.security.adapters.websocket import Socket

run = asyncio.run


async def _open() -> bool:
    return True


def test_an_event_is_stored_before_the_module_goes_on_to_acknowledge_it() -> None:
    seen: list[str] = []

    async def events():
        for cursor in ("1", "2"):
            yield StreamEvent(cursor=cursor)
            seen.append("ack " + cursor)

    async def take(event) -> None:
        seen.append("store " + event.cursor)

    run(pump(events(), idle_s=5, take=take, still_open=_open))
    assert seen == ["store 1", "ack 1", "store 2", "ack 2"]


def test_an_event_that_could_not_be_stored_is_not_acknowledged() -> None:
    seen: list[str] = []

    async def events():
        try:
            yield StreamEvent(cursor="1")
            seen.append("ack")
        finally:
            seen.append("closed")

    async def take(event) -> None:
        raise RuntimeError("storage is down")

    with pytest.raises(RuntimeError):
        run(pump(events(), idle_s=5, take=take, still_open=_open))
    assert seen == ["closed"]


def test_a_silent_connection_is_given_up_and_closed() -> None:
    closed: list[bool] = []

    async def events():
        try:
            await asyncio.sleep(60)
            yield StreamEvent()
        finally:
            closed.append(True)

    async def take(event) -> None:
        raise AssertionError("nothing arrived")

    with pytest.raises(TimeoutError):
        run(pump(events(), idle_s=0.05, take=take, still_open=_open, check_s=0.01))
    assert closed == [True]


def test_a_connection_that_may_no_longer_be_held_is_closed() -> None:
    closed: list[bool] = []
    answers = iter([True, False])

    async def events():
        try:
            await asyncio.sleep(60)
            yield StreamEvent()
        finally:
            closed.append(True)

    async def still_open() -> bool:
        return next(answers, False)

    async def take(event) -> None:
        raise AssertionError("nothing arrived")

    run(pump(events(), idle_s=30, take=take, still_open=still_open, check_s=0.01))
    assert closed == [True]


class _Raw:
    def __init__(self, data: bytes) -> None:
        self.data, self.sent, self.closed = data, b"", False

    async def read(self, size: int, timeout: float | None = None) -> bytes:
        part, self.data = self.data[:size], self.data[size:]
        return part

    async def write(self, data: bytes, timeout: float | None = None) -> None:
        self.sent += data

    async def aclose(self) -> None:
        self.closed = True


def test_a_message_in_parts_is_read_whole_and_a_ping_is_answered() -> None:
    raw = _Raw(b"\x01\x02he" + b"\x89\x00" + b"\x80\x03llo" + b"\x88\x02\x03\xe8")
    socket = Socket(raw, max_bytes=100)
    assert run(socket.receive()) == "hello"
    assert raw.sent[0] == 0x8A  # the pong
    assert run(socket.receive()) is None
    assert socket.close_code == 1000


def test_what_is_sent_is_masked_and_a_message_over_the_limit_is_refused() -> None:
    raw = _Raw(b"")
    run(Socket(raw, max_bytes=100).send("hi"))
    head, length, mask, body = raw.sent[0], raw.sent[1], raw.sent[2:6], raw.sent[6:]
    assert head == 0x81 and length == 0x82
    assert bytes(b ^ mask[i % 4] for i, b in enumerate(body)) == b"hi"
    with pytest.raises(DeliveryUnknown):
        run(Socket(_Raw(b"\x81\x7e\x01\x00" + b"a" * 256), max_bytes=100).receive())


def test_a_connection_that_breaks_off_is_an_unknown_end_and_never_a_message() -> None:
    with pytest.raises(DeliveryUnknown):
        run(Socket(_Raw(b"\x81\x05he"), max_bytes=100).receive())


# -- the module check -----------------------------------------------------------


class _Sample:
    """What a module's ``open_stream`` looks like, over the client it is given."""

    def __init__(self, config) -> None:
        self.config = config

    async def open_stream(self, ctx, account_id, cursor):
        socket = await self.config["http"].socket(ctx, None)
        try:
            while True:
                said = await socket.receive()
                if said is None:
                    return
                yield StreamEvent(items=(said,), cursor=said)
        finally:
            await socket.close()


def test_the_check_replays_what_the_platform_sent_and_breaks_the_connection() -> None:
    from kazsocial.testing.streams import replay

    events, socket = run(replay(_Sample, ["m1", "m2"], object(), object(), None))
    assert [event.cursor for event in events] == ["m1", "m2"]
    assert socket.closed
