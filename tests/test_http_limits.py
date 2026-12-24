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
import socket
import time

import pytest

from kazsocial.kernel.errors import ConfigError, DeliveryNotStarted, DeliveryUnknown
from kazsocial.modules.security.adapters import http as http_module
from kazsocial.modules.security.adapters.http import PinnedHttpClient, _kind, _permitted
from kazsocial.modules.security.ports import OutboundRequest, OutboundResponse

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


def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_a_refused_connection_after_a_redirect_is_not_called_unsent() -> None:
    received: list[str] = []
    closed = _closed_port()

    async def first(reader, writer):
        received.append(await _head(reader))
        await _answer(
            writer, f"HTTP/1.1 303 T\r\nlocation: http://127.0.0.1:{closed}/x\r\n", b"")

    async def body() -> None:
        server, port = await _serve(first)
        with pytest.raises(DeliveryUnknown):
            await PinnedHttpClient()._send(_request(
                f"http://127.0.0.1:{port}/", method="POST", follow_checked_redirects=True))
        server.close()
        assert received[0].startswith("POST ")

    run(body())


@pytest.mark.parametrize("way", [
    "refused-connection", "refused-address", "plain-http", "malformed-url", "dns-failure",
    "timeout", "too-many-redirects",
])
def test_no_failure_after_a_redirect_says_nothing_was_sent(monkeypatch, way: str) -> None:
    """The first hop is answered here; a public address is used and never contacted."""
    first = "https://93.184.216.34/"
    target = {
        "refused-connection": f"https://127.0.0.1:{_closed_port()}/",
        "refused-address": "https://169.254.169.254/",
        "plain-http": "http://93.184.216.34/",
        "malformed-url": "https://[bad/",
        "dns-failure": "https://made-up.invalid/",
        "timeout": "https://slow.invalid/",
        "too-many-redirects": first,
    }[way]
    real_exchange, real_resolve = http_module._exchange, http_module._resolve
    calls: list[str] = []

    async def exchange(request, address, left):
        calls.append(request.url)
        if len(calls) == 1 or way == "too-many-redirects":
            return OutboundResponse(status=303, headers={"location": target}, body=b"")
        return await real_exchange(request, address, left)

    async def resolve(host):
        if host == "slow.invalid":
            await asyncio.sleep(30)
        if host == "made-up.invalid":
            return None
        return await real_resolve(host)

    monkeypatch.setattr(http_module, "_exchange", exchange)
    monkeypatch.setattr(http_module, "_resolve", resolve)

    async def body() -> None:
        with pytest.raises(DeliveryUnknown):
            await PinnedHttpClient()._send(_request(
                first, method="POST", allow_http=False, follow_checked_redirects=True,
                timeout_s=2.0))
        assert calls[0] == first

    run(body())


@pytest.mark.parametrize("url", [
    "closed", "https://169.254.169.254/", "http://93.184.216.34/", "https://[bad/",
    "https://made-up.invalid/",
])
def test_a_proven_refusal_of_the_first_hop_is_not_started(monkeypatch, url: str) -> None:
    real_resolve = http_module._resolve

    async def resolve(host):
        return None if host == "made-up.invalid" else await real_resolve(host)

    monkeypatch.setattr(http_module, "_resolve", resolve)
    if url == "closed":
        url = f"https://127.0.0.1:{_closed_port()}/"

    async def body() -> None:
        with pytest.raises(DeliveryNotStarted):
            await PinnedHttpClient()._send(_request(url, method="POST", allow_http=False))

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
        names = ("kazsocial.http", "httpx", "httpcore.http11", "httpcore.connection")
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


@pytest.mark.parametrize("address", [
    "64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe", "64:ff9b::808:808", "64:ff9b:1::1", "fec0::1",
    "224.0.0.1", "239.1.2.3", "ff02::1", "ff0e::1", "168.63.129.16", "100.100.100.200",
    "192.0.0.192", "192.88.99.1", "2002:a9fe:a9fe::1", "2002:7f00:1::", "2002:808:808::",
    "2001:0:4136:e378:8000:63bf:3fff:fdd2", "::ffff:169.254.169.254", "::127.0.0.1",
    "::808:808", "::ffff:0:808:808", "0.0.0.0", "::", "255.255.255.255", "240.0.0.1",
    "192.0.2.1", "2001:db8::1", "3fff::1", "5f00::1", "100::1",
])
def test_only_ordinary_public_unicast_is_public(address: str) -> None:
    kind = _kind(address)
    assert kind != "public", kind
    assert not _permitted(kind, allow_private=False, local_only=False)


@pytest.mark.parametrize("address", ["168.63.129.16", "64:ff9b::a9fe:a9fe", "fec0::1", "224.0.0.1"])
def test_a_private_allowance_does_not_open_them(address: str) -> None:
    assert not _permitted(_kind(address), allow_private=True, local_only=False)


@pytest.mark.parametrize("address", [
    "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111", "::ffff:8.8.8.8",
])
def test_ordinary_addresses_stay_public(address: str) -> None:
    assert _kind(address) == "public"


@pytest.mark.parametrize("url", [
    "http://[::1/", "http://[zz]/", "http://127.0.0.1:99999/", "http://127.0.0.1:abc/",
    "http://" + "a" * 70 + ".test/",
])
def test_a_malformed_url_is_the_modules_own_refusal(url: str) -> None:
    async def body() -> None:
        client = PinnedHttpClient()
        assert not (await client.check_address(url)).allowed
        with pytest.raises(DeliveryNotStarted):
            await client._send(_request(url))

    run(body())


def test_a_malformed_redirect_is_the_modules_own_refusal() -> None:
    async def body() -> None:
        async def bad(reader, writer):
            await _head(reader)
            await _answer(writer, "HTTP/1.1 302 T\r\nlocation: http://[::1/\r\n")

        server, port = await _serve(bad)
        with pytest.raises(DeliveryUnknown):
            await PinnedHttpClient()._send(
                _request(f"http://127.0.0.1:{port}/", follow_checked_redirects=True))
        server.close()

    run(body())


# -- odd bodies at the chat and network adapters ------------------------------

_DEEP = b"[" * 100_000
_ODD = [
    b"[]", b"5", b"null", b'"x"', b"{}", b"\xff", _DEEP,
    b'{"message":{"chat":"x"}}', b'{"message":"x"}', b'{"message":{}}',
    b'{"message":{"text":null,"chat":{"id":1},"from":{"id":1},"message_id":2}}',
    b'{"message":{"text":{"a":1},"chat":{"id":1},"from":{"id":1},"message_id":2}}',
    b'{"message":{"text":"hi","chat":{"id":null},"from":{"id":1},"message_id":2}}',
    b'{"callback_query":{"message":5}}',
    b'{"callback_query":{"id":"1","from":"x","data":"a","message":{"chat":{"id":1}}}}',
    b'{"callback_query":{"id":"1","from":{"id":1},"data":null,"message":{"chat":{"id":1}}}}',
    b'{"type":"message","text":null,"user":"u","channel":"c","ts":"1"}',
    b'{"type":"message","text":"hi","user":{"id":1},"channel":"c","ts":"1"}',
    b'{"type":"button","value":null,"user":"u","channel":"c","ts":"1"}',
    b'{"type":3,"data":"x"}', b'{"type":3,"data":{"custom_id":5}}',
]


def _parsers():
    from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
    from kazsocial_discord_channel.adapters.channel import DiscordChannel
    from kazsocial_slack_channel.adapters.channel import SlackChannel

    return [TelegramChannel({}), SlackChannel({}), DiscordChannel({})]


@pytest.mark.parametrize("index", range(3), ids=["telegram", "slack", "discord"])
def test_an_odd_body_gives_no_message_and_no_error(index: int) -> None:
    adapter = _parsers()[index]

    async def body() -> None:
        for raw in _ODD:
            assert await adapter.parse_webhook({}, raw) == (), raw[:60]

    run(body())


def test_an_ordinary_body_is_still_read() -> None:
    telegram, slack, _discord = _parsers()

    async def body() -> None:
        (text,) = await telegram.parse_webhook(
            {}, b'{"message":{"text":"hi","chat":{"id":1},"from":{"id":2},"message_id":3}}')
        assert (text.text, text.chat_id, text.sender_id, text.external_id) == ("hi", "1", "2", "3")
        (press,) = await telegram.parse_webhook(
            {}, b'{"callback_query":{"id":"9","from":{"id":2},"data":"approve:x",'
                b'"message":{"chat":{"id":1}}}}')
        assert press.button_payload == "approve:x"
        (said,) = await slack.parse_webhook(
            {}, b'{"type":"message","text":"hi","user":"u","channel":"c","ts":"1"}')
        assert said.text == "hi"

    run(body())


@pytest.mark.parametrize("raw", [
    b"[]", b"5", b"null", b"\xff", _DEEP, b'{"items":5}', b'{"items":"x"}', b'{"items":[5,null]}',
    b'{"items":[{"text":null,"external_id":"1","external_user_id":"2",'
    b'"external_account_id":"a"}]}',
    b'{"items":[{"text":"x","external_id":null,"external_user_id":"2",'
    b'"external_account_id":"a"}]}',
])
def test_bluesky_reads_an_odd_answer_without_an_item(raw: bytes) -> None:
    from kazsocial_bluesky_network.adapters.network import BlueskyNetwork

    from kazsocial.kernel.errors import NotWired

    class _Http:
        async def request(self, ctx, request):
            return OutboundResponse(status=200, headers={}, body=raw)

    async def body() -> None:
        adapter = BlueskyNetwork({"http": _Http(), "base_url": "http://127.0.0.1:1"})
        try:
            found = await adapter.fetch_new(object(), "account", None)
        except NotWired:
            return  # an answer that is not an object: the adapter's own refusal
        assert found.interactions == ()

    run(body())


@pytest.mark.parametrize("raw", [b"5", b"{}", b"\xff", _DEEP, b"[5,null]"])
def test_mastodon_reads_an_odd_answer_without_an_item(raw: bytes) -> None:
    from kazsocial_mastodon_network.adapters.network import _mentions, _object, _visibility

    assert _mentions(raw) == []
    assert _object(raw) == {}
    assert _visibility(raw) == ""
