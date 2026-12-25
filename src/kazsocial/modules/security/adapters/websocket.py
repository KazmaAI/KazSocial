"""A WebSocket client (RFC 6455) over a connection the pinned client opened.

httpx has no WebSocket of its own; it hands over the connection after the
upgrade, with the address already checked and TLS verified, and this reads and
writes the frames. No extension and no subprotocol is asked for.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os

from kazsocial.kernel.errors import DeliveryUnknown
from kazsocial.modules.security.ports import SocketPort

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_WRITE_S = 30.0


def new_key() -> str:
    return base64.b64encode(os.urandom(16)).decode("ascii")


def accept_for(key: str) -> str:
    """What the server must answer to *key*, which proves it speaks WebSocket."""
    return base64.b64encode(hashlib.sha1((key + _GUID).encode("ascii")).digest()).decode("ascii")


def _broken(reason: str = "The connection broke off. انقطع الاتصال.") -> DeliveryUnknown:
    return DeliveryUnknown(reason)


class Socket(SocketPort):
    """One open connection. ``close_code`` is what the platform closed it with."""

    def __init__(self, raw, *, max_bytes: int, closers=()) -> None:
        self._raw = raw
        self._max = max_bytes
        #: What else ends with the connection, such as the client that opened it.
        self._closers = tuple(closers)
        self._buffer = b""
        self._writing = asyncio.Lock()
        self.close_code: int | None = None
        self._closed = False

    async def _exactly(self, size: int) -> bytes:
        while len(self._buffer) < size:
            try:
                part = await self._raw.read(65536, timeout=None)
            except Exception:  # noqa: BLE001 - its text may hold an address
                raise _broken() from None
            if not part:
                raise _broken()
            self._buffer += part
        out, self._buffer = self._buffer[:size], self._buffer[size:]
        return out

    async def _frame(self) -> tuple[bool, int, bytes]:
        first, second = await self._exactly(2)
        length = second & 0x7F
        if length == 126:
            length = int.from_bytes(await self._exactly(2), "big")
        elif length == 127:
            length = int.from_bytes(await self._exactly(8), "big")
        # A server masks nothing and sets no extension bit.
        if first & 0x70 or second & 0x80:
            raise _broken()
        if length > self._max:
            raise _broken("The message is too large. الرسالة أكبر من الحد.")
        return bool(first & 0x80), first & 0x0F, await self._exactly(length)

    async def _write(self, opcode: int, payload: bytes) -> None:
        size = len(payload)
        if size < 126:
            head = bytes((0x80 | opcode, 0x80 | size))
        elif size < 65536:
            head = bytes((0x80 | opcode, 0x80 | 126)) + size.to_bytes(2, "big")
        else:
            head = bytes((0x80 | opcode, 0x80 | 127)) + size.to_bytes(8, "big")
        mask = os.urandom(4)
        body = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        async with self._writing:
            try:
                await self._raw.write(head + mask + body, timeout=_WRITE_S)
            except Exception:  # noqa: BLE001
                raise _broken() from None

    async def send(self, text: str) -> None:
        await self._write(0x1, text.encode("utf-8"))

    async def ping(self) -> None:
        await self._write(0x9, b"")

    async def receive(self) -> str | bytes | None:
        kind, parts, size = 0, [], 0
        while not self._closed:
            last, opcode, payload = await self._frame()
            if opcode == 0x8:
                self.close_code = int.from_bytes(payload[:2], "big") if len(payload) >= 2 else None
                await self.close()
                return None
            if opcode == 0x9:
                await self._write(0xA, payload[:125])
                continue
            if opcode == 0xA:
                continue
            if (opcode == 0) != bool(kind) or opcode not in (0, 1, 2):
                raise _broken()
            kind = kind or opcode
            parts.append(payload)
            size += len(payload)
            if size > self._max:
                raise _broken("The message is too large. الرسالة أكبر من الحد.")
            if last:
                whole = b"".join(parts)
                if kind == 2:
                    return whole
                try:
                    return whole.decode("utf-8")
                except UnicodeDecodeError:
                    raise _broken() from None
        return None

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            async with asyncio.timeout(5):
                await self._write(0x8, (1000).to_bytes(2, "big"))
        except Exception:  # noqa: BLE001 - the other side is gone already
            pass
        for end in (self._raw, *self._closers):
            try:
                async with asyncio.timeout(5):
                    await end.aclose()
            except Exception:  # noqa: BLE001
                pass
