"""Refuse a socket to anything but the loopback addresses.

The check installs this around the module under test. A connection to any
other address fails the run before a packet is sent. 127.0.0.1 and ::1 stay
open: the check's own database is published on 127.0.0.1.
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


def _host(address: object) -> str:
    if isinstance(address, tuple) and address:
        return str(address[0])
    return str(address)


def _refuse(address: object) -> None:
    host = _host(address)
    if host not in _ALLOWED:
        raise OutsideSocket(host)


@contextmanager
def guard() -> Iterator[None]:
    """Patch socket construction until the block ends. The original is restored."""
    original = socket.socket
    original_create = socket.create_connection

    class Guarded(original):  # type: ignore[misc, valid-type]
        def connect(self, address: object) -> None:  # type: ignore[override]
            _refuse(address)
            super().connect(address)  # type: ignore[arg-type]

        def connect_ex(self, address: object) -> int:  # type: ignore[override]
            _refuse(address)
            return super().connect_ex(address)  # type: ignore[arg-type]

    def create_connection(address: object, *args: object, **kwargs: object) -> socket.socket:
        _refuse(address)
        return original_create(address, *args, **kwargs)  # type: ignore[arg-type]

    socket.socket = Guarded  # type: ignore[misc]
    socket.create_connection = create_connection  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket = original  # type: ignore[misc]
        socket.create_connection = original_create
