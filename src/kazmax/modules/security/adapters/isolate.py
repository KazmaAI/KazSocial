"""Refuse a socket to anything but the loopback addresses.

The check installs this around the module under test. A connection to any
other address fails the run before a packet is sent. 127.0.0.1 and ::1 stay
open: the check's own database is published on 127.0.0.1.

A patch on ``socket.socket.connect`` is not enough. On Windows the proactor
loop connects with ConnectEx and never calls ``connect``. A literal address
also skips ``getaddrinfo``. The guard therefore refuses at every Python
entry a module can use: the socket methods, name lookup, and the event-loop
methods of both the proactor and the selector.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from contextlib import contextmanager

_ALLOWED = frozenset({"127.0.0.1", "::1"})


class OutsideSocket(Exception):
    """A socket was aimed at an address the check does not allow."""

    def __init__(self, host: str) -> None:
        self.host = host
        super().__init__(host)


def _text(host: object) -> str:
    if isinstance(host, bytes):
        return host.decode("ascii", "replace")
    return str(host)


def _host(address: object) -> str:
    if isinstance(address, tuple) and address:
        return _text(address[0])
    return _text(address)


def _refuse(address: object) -> None:
    host = _host(address)
    if host not in _ALLOWED:
        raise OutsideSocket(host)


def _refuse_name(host: object) -> None:
    """Refuse a lookup of any name that is not a loopback address.

    ``None`` and an empty string are passive binds, not a remote name.
    """
    if host is None or host == "" or host == b"":
        return
    _refuse(host)


def _patch(target: object, name: str, wrapper: object, saved: list[tuple[object, str, object]]) -> None:
    saved.append((target, name, getattr(target, name)))
    setattr(target, name, wrapper)


@contextmanager
def guard() -> Iterator[None]:
    """Refuse outside sockets and name lookups until the block ends.

    The originals are restored, including when the block raises.
    """
    saved: list[tuple[object, str, object]] = []
    _patch_sockets(saved)
    _patch_loops(saved)
    _patch_anyio(saved)
    try:
        yield
    finally:
        for target, name, original in reversed(saved):
            setattr(target, name, original)


def _patch_sockets(saved: list[tuple[object, str, object]]) -> None:
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_sendto = socket.socket.sendto
    original_create = socket.create_connection
    original_getaddrinfo = socket.getaddrinfo
    original_gethostbyname = socket.gethostbyname
    original_gethostbyname_ex = socket.gethostbyname_ex

    def connect(self: socket.socket, address: object) -> None:
        _refuse(address)
        original_connect(self, address)  # type: ignore[arg-type]

    def connect_ex(self: socket.socket, address: object) -> int:
        _refuse(address)
        return original_connect_ex(self, address)  # type: ignore[arg-type]

    def sendto(self: socket.socket, data: object, *args: object) -> int:
        # sendto(data, address) or sendto(data, flags, address).
        if args and not isinstance(args[-1], int):
            _refuse(args[-1])
        return original_sendto(self, data, *args)  # type: ignore[arg-type]

    def create_connection(address: object, *args: object, **kwargs: object) -> socket.socket:
        _refuse(address)
        return original_create(address, *args, **kwargs)  # type: ignore[arg-type]

    def getaddrinfo(*args: object, **kwargs: object) -> list[object]:
        host = kwargs["host"] if "host" in kwargs else (args[0] if args else None)
        _refuse_name(host)
        return original_getaddrinfo(*args, **kwargs)  # type: ignore[arg-type]

    def gethostbyname(host: object) -> str:
        _refuse_name(host)
        return original_gethostbyname(host)  # type: ignore[arg-type]

    def gethostbyname_ex(host: object) -> tuple[str, list[str], list[str]]:
        _refuse_name(host)
        return original_gethostbyname_ex(host)  # type: ignore[arg-type]

    _patch(socket.socket, "connect", connect, saved)
    _patch(socket.socket, "connect_ex", connect_ex, saved)
    _patch(socket.socket, "sendto", sendto, saved)
    _patch(socket, "create_connection", create_connection, saved)
    _patch(socket, "getaddrinfo", getaddrinfo, saved)
    _patch(socket, "gethostbyname", gethostbyname, saved)
    _patch(socket, "gethostbyname_ex", gethostbyname_ex, saved)


def _patch_loops(saved: list[tuple[object, str, object]]) -> None:
    import asyncio.base_events as base_events
    import asyncio.selector_events as selector_events

    _patch_base_loop(base_events.BaseEventLoop, saved)
    _patch_sock_methods(selector_events.BaseSelectorEventLoop, saved)
    try:
        import asyncio.proactor_events as proactor_events
    except ImportError:
        proactor_events = None  # type: ignore[assignment]
    if proactor_events is not None:
        _patch_sock_methods(proactor_events.BaseProactorEventLoop, saved)
    try:
        import asyncio.windows_events as windows_events
    except ImportError:
        windows_events = None  # type: ignore[assignment]
    if windows_events is not None:
        _patch_proactor(windows_events.IocpProactor, saved)


def _patch_base_loop(loop_type: type, saved: list[tuple[object, str, object]]) -> None:
    original_getaddrinfo = loop_type.getaddrinfo
    original_create = loop_type.create_connection
    original_datagram = loop_type.create_datagram_endpoint

    async def getaddrinfo(
        self: object, host: object, port: object, *args: object, **kwargs: object,
    ) -> object:
        _refuse_name(host)
        return await original_getaddrinfo(self, host, port, *args, **kwargs)

    async def create_connection(
        self: object, protocol_factory: object, host: object = None, port: object = None,
        *args: object, **kwargs: object,
    ) -> object:
        if host is not None:
            _refuse_name(host)
        sock = kwargs.get("sock")
        if sock is not None:
            _refuse_peer(sock)
        return await original_create(self, protocol_factory, host, port, *args, **kwargs)

    async def create_datagram_endpoint(
        self: object, protocol_factory: object, local_addr: object = None,
        remote_addr: object = None, *args: object, **kwargs: object,
    ) -> object:
        if remote_addr is not None:
            _refuse(remote_addr)
        return await original_datagram(
            self, protocol_factory, local_addr, remote_addr, *args, **kwargs,
        )

    _patch(loop_type, "getaddrinfo", getaddrinfo, saved)
    _patch(loop_type, "create_connection", create_connection, saved)
    _patch(loop_type, "create_datagram_endpoint", create_datagram_endpoint, saved)


def _patch_sock_methods(loop_type: type, saved: list[tuple[object, str, object]]) -> None:
    original_connect = loop_type.sock_connect
    original_sendto = loop_type.sock_sendto

    async def sock_connect(
        self: object, sock: object, address: object, *args: object, **kwargs: object,
    ) -> object:
        _refuse(address)
        return await original_connect(self, sock, address, *args, **kwargs)

    async def sock_sendto(
        self: object, sock: object, data: object, address: object, *args: object, **kwargs: object,
    ) -> object:
        _refuse(address)
        return await original_sendto(self, sock, data, address, *args, **kwargs)

    _patch(loop_type, "sock_connect", sock_connect, saved)
    _patch(loop_type, "sock_sendto", sock_sendto, saved)


def _patch_proactor(proactor: type, saved: list[tuple[object, str, object]]) -> None:
    original = proactor.connect

    def connect(self: object, conn: object, address: object) -> object:
        _refuse(address)
        return original(self, conn, address)

    _patch(proactor, "connect", connect, saved)


def _patch_anyio(saved: list[tuple[object, str, object]]) -> None:
    """Refuse before anyio's task group can wrap the refusal.

    httpx calls ``anyio.connect_tcp``. A literal address never reaches
    ``getaddrinfo``, and the connection attempt runs inside a task group.
    An exception raised in that group is not the guard's own exception.
    """
    try:
        import anyio
    except ImportError:
        return
    original = anyio.connect_tcp

    async def connect_tcp(*args: object, **kwargs: object) -> object:
        host = kwargs["remote_host"] if "remote_host" in kwargs else (args[0] if args else None)
        _refuse_name(host)
        return await original(*args, **kwargs)

    _patch(anyio, "connect_tcp", connect_tcp, saved)


def _refuse_peer(sock: object) -> None:
    try:
        peer = sock.getpeername()  # type: ignore[attr-defined]
    except OSError:
        return
    if peer:
        _refuse(peer)
