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
