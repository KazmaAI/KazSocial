"""The pinned HTTP client. Every server is on 127.0.0.1. No public host is contacted.

The Telegram Bot API was read on 17 Dec 2026. The token is in the path. The
client masks it in the log, the metric label, the exception and the repr.
"""

from __future__ import annotations

import asyncio
import logging
import os
import ssl
import subprocess
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.channels.ports import ChannelConnection, OutgoingMessage
from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.models.ports import ChatMessage, ChatRequest, ContentPart, MessageRole, PartKind
from kazsocial.modules.security.adapters.http import PinnedHttpClient, _retarget
from kazsocial.modules.security.ports import OutboundRequest, OutboundResponse

_TOKEN = "bot-token-not-in-urls"


class _Vault:
    async def reveal(self, ref: str) -> str:
        del ref
        return _TOKEN


class _RecordingHttp:
    def __init__(self) -> None:
        self.requests: list[OutboundRequest] = []

    async def request(self, ctx: object, request: OutboundRequest) -> OutboundResponse:
        del ctx
        self.requests.append(request)
        body = b'{"message":{"content":"A fixed local answer."}}'
        return OutboundResponse(status=200, headers={}, body=body)


def _chat() -> ChatRequest:
    message = ChatMessage(MessageRole.USER, (ContentPart(PartKind.TEXT, "hello <<<OUTSIDE"),))
    return ChatRequest(messages=(message,), model="local")


def _connection() -> ChannelConnection:
    return ChannelConnection(
        id=uuid4(), kind="channel.telegram", name="desk",  # type: ignore[arg-type]
        adapter="channel.telegram",
        secret_refs={"bot_token": "secret://bot"},
    )


async def _serve(handler):
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def _logs():
    found: list[str] = []

    class _Grab(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            found.append(record.getMessage())

    handler = _Grab()
    loggers = []
    for name in ("kazsocial.http", "httpx", "httpcore"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)
        loggers.append(logger)
    return found, handler, loggers


def _quiet(handler, loggers) -> None:
    for logger in loggers:
        logger.removeHandler(handler)


def _leaks(exc: BaseException, token: str) -> bool:
    current: BaseException | None = exc
    seen: list[str] = []
    for _ in range(6):
        if current is None:
            break
        seen.append(str(current))
        seen.append(repr(current))
        request = getattr(current, "request", None)
        if request is not None:
            seen.append(repr(request))
            seen.append(str(getattr(request, "url", "")))
        current = current.__context__
    return any(token in item for item in seen)


def test_check_address_decides_what_is_reachable() -> None:
    """Private addresses follow the flag. Public, metadata and link-local stay decided here."""
    asyncio.run(_addresses())


async def _addresses() -> None:
    client = PinnedHttpClient()
    public = await client.check_address("http://1.1.1.1/api/chat")
    assert public.allowed and public.addresses == ("1.1.1.1",)
    local_public = await client.check_address(
        "http://1.1.1.1/api/chat", allow_private=True, local_only=True,
    )
    assert not local_public.allowed and local_public.reason == "public"
    private = await client.check_address("http://10.1.2.3/", allow_private=False, local_only=True)
    assert not private.allowed and private.reason == "private"
    opened = await client.check_address("http://10.1.2.3/", allow_private=True, local_only=True)
    assert opened.allowed
    loopback = await client.check_address("http://127.0.0.1/")
    assert not loopback.allowed and loopback.reason == "loopback"
    allowed = await client.check_address("http://127.0.0.1/", local_only=True)
    assert allowed.allowed
    metadata = await client.check_address(
        "http://169.254.169.254/", allow_private=True, local_only=True,
    )
    assert not metadata.allowed and metadata.reason == "metadata"
    link_local = await client.check_address("https://169.254.1.1/", allow_private=True)
    assert not link_local.allowed and link_local.reason == "link-local"
    with pytest.raises(ConfigError, match="this machine"):
        await OllamaProvider({
            "base_url": "http://1.1.1.1:11434", "http": client, "allow_private": True,
        }).complete(None, _chat())  # type: ignore[arg-type]
    recorded = _RecordingHttp()
    await OllamaProvider({
        "base_url": "http://10.1.2.3:11434", "http": recorded, "allow_private": True,
    }).complete(None, _chat())  # type: ignore[arg-type]
    assert recorded.requests[0].allow_private is True
    assert recorded.requests[0].local_only is True


def test_the_socket_keeps_the_name_and_connects_to_the_checked_address() -> None:
    import httpx

    request = httpx.Request("GET", "https://localhost/getMe")
    _retarget(request, "127.0.0.1")
    assert request.extensions["sni_hostname"] == "localhost"
    assert request.url.host == "127.0.0.1"
    assert request.headers["host"] == "localhost"


def test_the_bot_token_is_masked_in_logs_errors_and_repr() -> None:
    asyncio.run(_token())


async def _token() -> None:
    wire: list[str] = []
    log: list[str] = []

    async def channel(reader, writer):
        data = await reader.read(65536)
        path = data.split(b" ", 2)[1].decode()
        wire.append(path)
        log.append(path.replace(f"/bot{_TOKEN}/", "/bot***/"))
        if "/unauthorized/" in path:
            body = b'{"ok":false,"error_code":401,"description":"Unauthorized"}'
            status = b"401 Unauthorized"
        else:
            body = b'{"ok":true,"result":{"message_id":7}}'
            status = b"200 OK"
        head = b"HTTP/1.1 " + status + b"\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body)
        writer.write(head + body)
        await writer.drain()
        writer.close()

    server, port = await _serve(channel)
    found, handler, loggers = _logs()
    channel_port = TelegramChannel({
        "base_url": f"http://127.0.0.1:{port}", "secrets": _Vault(),
        "http": PinnedHttpClient(), "allow_private": True,
    })
    try:
        sent = await channel_port.send_message(
            None, _connection(), "1",  # type: ignore[arg-type]
            OutgoingMessage(text="hi", locale=Locale.EN),
        )
        assert sent.external_id == "7"
        request = OutboundRequest(
            "POST", f"http://127.0.0.1:{port}/bot{_TOKEN}/sendMessage",
            allow_http=True, allow_private=True,
        )
        assert _TOKEN not in repr(request) and "/bot***" in repr(request)
        # A refused token can be put right, so the send may be tried again (round 6b).
        with pytest.raises(RefusedBeforeEffect, match="refused") as unauthorized:
            await TelegramChannel({
                "base_url": f"http://127.0.0.1:{port}/unauthorized", "secrets": _Vault(),
                "http": PinnedHttpClient(), "allow_private": True,
            }).send_message(
                None, _connection(), "1",  # type: ignore[arg-type]
                OutgoingMessage(text="hi", locale=Locale.EN),
            )
        assert not _leaks(unauthorized.value, _TOKEN)
        with pytest.raises(ConfigError, match="timed out|failed") as refused:
            await TelegramChannel({
                "base_url": "http://127.0.0.1:1", "secrets": _Vault(),
                "http": PinnedHttpClient(), "allow_private": True, "timeout_s": 0.4,
            }).send_message(
                None, _connection(), "1",  # type: ignore[arg-type]
                OutgoingMessage(text="hi", locale=Locale.EN),
            )
        assert not _leaks(refused.value, _TOKEN)
    finally:
        _quiet(handler, loggers)
        server.close()
        await server.wait_closed()
    assert wire and all(f"/bot{_TOKEN}/" in path for path in wire)
    assert log and all(_TOKEN not in line and "/bot***" in line for line in log)
    assert found and all(_TOKEN not in line for line in found)
    assert any("metric http_request target=" in line and "/bot***" in line for line in found)


def test_redirects_size_timeout_and_proxy() -> None:
    asyncio.run(_limits())


async def _limits() -> None:
    async def app(reader, writer):
        data = await reader.read(65536)
        path = data.split(b" ", 2)[1]
        if path == b"/start":
            writer.write(b"HTTP/1.1 302 Found\r\nLocation: /done\r\nContent-Length: 0\r\n\r\n")
        elif path == b"/big":
            body = b"x" * 50
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\nConnection: close\r\n\r\n" + body)
        else:
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\ndone")
        await writer.drain()
        writer.close()

    server, port = await _serve(app)
    client = PinnedHttpClient()
    base = f"http://127.0.0.1:{port}"
    try:
        held = await client.request(None, OutboundRequest(  # type: ignore[arg-type]
            "GET", f"{base}/start", allow_http=True, allow_private=True,
        ))
        assert held.status == 302
        followed = await client.request(None, OutboundRequest(  # type: ignore[arg-type]
            "GET", f"{base}/start", allow_http=True, allow_private=True,
            follow_checked_redirects=True,
        ))
        assert followed.status == 200 and followed.body == b"done"
        with pytest.raises(ConfigError, match="too large"):
            await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "GET", f"{base}/big", allow_http=True, allow_private=True, max_bytes=10,
            ))
        with pytest.raises(ConfigError, match="timeout is required"):
            await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "GET", f"{base}/done", allow_http=True, allow_private=True, timeout_s=0,
            ))
        with pytest.raises(ConfigError, match="Plain HTTP"):
            await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "GET", f"{base}/done", allow_private=True,
            ))
        previous = os.environ.get("HTTP_PROXY")
        os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"
        try:
            direct = await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "GET", f"{base}/done", allow_http=True, allow_private=True, timeout_s=2,
            ))
        finally:
            if previous is None:
                os.environ.pop("HTTP_PROXY", None)
            else:
                os.environ["HTTP_PROXY"] = previous
        assert direct.body == b"done"
    finally:
        server.close()
        await server.wait_closed()


def test_a_slow_send_cannot_still_be_in_flight_when_it_is_stale() -> None:
    """A pending row 60 seconds old is stale. The request must already have ended.

    The failure: the pinned client accepts a timeout of 60 seconds. That
    request is still running when the row is reconciled as absent, and the
    next attempt sends again.
    """
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from kazsocial.kernel.effects import IN_FLIGHT_S
    from kazsocial.modules.effects.ports import (
        EffectId, EffectRecord, EffectStatus, delivery_is_stale,
    )

    now = datetime.now(timezone.utc)
    aged = EffectRecord(
        id=EffectId(uuid4()), kind="conversations.reply", target="account",
        status=EffectStatus.PENDING, idempotency_key="slow", attempt=1,
        created_at=now - timedelta(seconds=IN_FLIGHT_S),
    )
    younger = EffectRecord(
        id=EffectId(uuid4()), kind="conversations.reply", target="account",
        status=EffectStatus.RUNNING, idempotency_key="live", attempt=1,
        created_at=now - timedelta(seconds=IN_FLIGHT_S - 1),
    )
    assert delivery_is_stale(aged, now=now)
    assert not delivery_is_stale(younger, now=now)
    request = OutboundRequest(
        "GET", "http://127.0.0.1:9/still-sending",
        allow_http=True, allow_private=True, timeout_s=float(IN_FLIGHT_S),
    )
    with pytest.raises(ConfigError, match="stale|يبلى"):
        asyncio.run(PinnedHttpClient().request(None, request))  # type: ignore[arg-type]


def test_tls_is_verified(tmp_path) -> None:
    key = tmp_path / "key.pem"
    cert = tmp_path / "cert.pem"
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(key),
            "-out", str(cert), "-days", "1", "-nodes", "-subj", "/CN=localhost",
        ],
        check=True, capture_output=True,
    )
    asyncio.run(_tls(cert, key))


async def _tls(cert, key) -> None:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)

    async def app(reader, writer):
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(app, "127.0.0.1", 0, ssl=context)
    port = server.sockets[0].getsockname()[1]
    try:
        with pytest.raises(ConfigError, match="failed"):
            await PinnedHttpClient().request(None, OutboundRequest(  # type: ignore[arg-type]
                "GET", f"https://127.0.0.1:{port}/", allow_private=True, timeout_s=3,
            ))
    finally:
        server.close()
        await server.wait_closed()
