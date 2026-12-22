"""The pinned HTTP client's limits. Every server is on 127.0.0.x. No public host is contacted.

A reviewer's failures: a one second timeout took sixteen against a server that
sends one byte at a time; a checked redirect carried the Authorization header,
a key and the body to another host; a token in a URL's query was logged in
full; NAT64, site-local, multicast and a cloud host's own address were
classed public.
"""

from __future__ import annotations

import asyncio
import logging
import time

import pytest

from kazmax.kernel.errors import ConfigError, DeliveryNotStarted, DeliveryUnknown
from kazmax.modules.security.adapters.http import PinnedHttpClient, _kind, _permitted
from kazmax.modules.security.ports import OutboundRequest, OutboundResponse

from test_start import run

_SECRETS = ("MADE-UP-BEARER", "MADE-UP-KEY", "made-up-cookie", "made-up-body")


async def _serve(handler, ip: str = "127.0.0.1"):
    server = await asyncio.start_server(handler, ip, 0)
    return server, server.sockets[0].getsockname()[1]


async def _head(reader) -> str:
    return (await reader.readuntil(b"\r\n\r\n")).decode()


def _request(url: str, **extra) -> OutboundRequest:
    values = {"method": "GET", "url": url, "allow_http": True, "allow_private": True}
    return OutboundRequest(**{**values, **extra})


async def _answer(writer, head: str, body: bytes = b"ok") -> None:
    writer.write(
        f"{head}content-length: {len(body)}\r\nconnection: close\r\n\r\n".encode() + body)
    await writer.drain()
    writer.close()


@pytest.mark.parametrize("part", ["headers", "body"])
def test_the_timeout_covers_the_whole_exchange(part: str) -> None:
    async def drip(reader, writer):
        await _head(reader)
        start = b"HTTP/1.1 200 OK\r\ncontent-length: 40\r\n\r\n"
        data = start + b"x" * 40 if part == "headers" else b"x" * 40
        if part == "body":
            writer.write(start)
        try:
            for index in range(len(data)):
                await asyncio.sleep(0.4)
                writer.write(data[index:index + 1])
                await writer.drain()
        except Exception:
            pass
        writer.close()

    async def body() -> None:
        server, port = await _serve(drip)
        started = time.monotonic()
        with pytest.raises(DeliveryUnknown):
            await PinnedHttpClient()._send(
                _request(f"http://127.0.0.1:{port}/", timeout_s=1.0))
        assert time.monotonic() - started < 3.0
        server.close()

    run(body())


def test_the_deadline_covers_every_redirect() -> None:
    async def body() -> None:
        async def slow(reader, writer):
            head = await _head(reader)
            hop = int(head.split()[1].strip("/") or 0)
            await asyncio.sleep(0.6)
            await _answer(writer, f"HTTP/1.1 302 T\r\nlocation: /{hop + 1}\r\n")

        server, port = await _serve(slow)
        started = time.monotonic()
        with pytest.raises(DeliveryUnknown):
            await PinnedHttpClient()._send(_request(
                f"http://127.0.0.1:{port}/", timeout_s=1.0, follow_checked_redirects=True))
        assert time.monotonic() - started < 2.5
        server.close()

    run(body())


def test_a_deadline_before_the_request_left_is_not_started(monkeypatch) -> None:
    async def body() -> None:
        client = PinnedHttpClient()

        async def never(*args, **kwargs):
            await asyncio.sleep(30)

        monkeypatch.setattr(client, "check_address", never)
        with pytest.raises(DeliveryNotStarted):
            await client._send(_request("http://127.0.0.1:1/", timeout_s=0.2))

    run(body())


async def _redirected(status: int, *, same_origin: bool, method: str = "POST"):
    """What the redirect's target received after *status*."""
    seen: list[str] = []

    async def target(reader, writer):
        seen.append(await _head(reader))
        await _answer(writer, "HTTP/1.1 200 OK\r\n")

    other, other_port = await _serve(target, "127.0.0.2")

    async def first(reader, writer):
        head = await _head(reader)
        if head.split()[1] == "/x":
            seen.append(head)
            await _answer(writer, "HTTP/1.1 200 OK\r\n")
            return
        where = "/x" if same_origin else f"http://127.0.0.2:{other_port}/x"
        await _answer(writer, f"HTTP/1.1 {status} T\r\nlocation: {where}\r\n", b"")

    server, port = await _serve(first)
    try:
        await PinnedHttpClient()._send(_request(
            f"http://127.0.0.1:{port}/", method=method, follow_checked_redirects=True,
            headers={"Authorization": "Bearer MADE-UP-BEARER", "x-api-key": "MADE-UP-KEY",
                     "cookie": "made-up-cookie", "content-type": "application/json",
                     "accept": "application/json"},
            body=b'{"made-up-body":1}' if method == "POST" else None,
        ))
    finally:
        server.close()
        other.close()
    return seen


@pytest.mark.parametrize("status", [301, 302, 303])
def test_another_origin_gets_no_credential_cookie_custom_header_or_body(status: int) -> None:
    async def body() -> None:
        (head,) = await _redirected(status, same_origin=False)
        lowered = head.lower()
        assert head.startswith("GET /x")
        for text in (*_SECRETS, "authorization", "x-api-key", "cookie", "content-type"):
            assert text.lower() not in lowered
        assert "accept: application/json" in lowered

    run(body())


@pytest.mark.parametrize("status", [307, 308])
def test_a_body_is_not_carried_to_another_origin(status: int) -> None:
    async def body() -> None:
        with pytest.raises(DeliveryUnknown):
            await _redirected(status, same_origin=False)

    run(body())


def test_a_redirect_on_the_same_origin_keeps_the_request() -> None:
    async def body() -> None:
        (head,) = await _redirected(307, same_origin=True)
        assert head.startswith("POST /x")
        assert "Bearer MADE-UP-BEARER" in head

    run(body())


def test_no_query_and_no_user_info_is_logged() -> None:
    async def ok(reader, writer):
        await _head(reader)
        await _answer(
            writer, "HTTP/1.1 200 OK\r\nx-next: http://h/p?access_token=MADE-UP-TOKEN\r\n")

    async def body() -> None:
        found: list[str] = []

        class _Grab(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                found.append(record.getMessage())

        handler = _Grab()
        names = ("kazmax.http", "httpx", "httpcore.http11", "httpcore.connection")
        before = {name: logging.getLogger(name).level for name in names}
        for name in names:
            logging.getLogger(name).addHandler(handler)
            logging.getLogger(name).setLevel(logging.DEBUG)
        server, port = await _serve(ok)
        url = f"http://127.0.0.1:{port}/v1?access_token=MADE-UP-TOKEN&q=private-words#frag"
        try:
            await PinnedHttpClient()._send(_request(url))
            with pytest.raises(ConfigError) as refused:
                await PinnedHttpClient()._send(_request(
                    f"http://user:MADE-UP-PASSWORD@127.0.0.1:{port}/v1"))
        finally:
            server.close()
            for name, level in before.items():
                logging.getLogger(name).removeHandler(handler)
                logging.getLogger(name).setLevel(level)
        shown = "\n".join(found) + repr(_request(url)) + str(refused.value)
        assert "/v1" in shown
        for secret in ("MADE-UP-TOKEN", "private-words", "MADE-UP-PASSWORD"):
            assert secret not in shown

    run(body())
