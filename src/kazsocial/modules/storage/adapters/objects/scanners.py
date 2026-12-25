"""Malware scanners for uploads."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError, DeliveryNotStarted
from kazsocial.modules.storage.ports import MalwareScannerPort, ScanPolicy, ScanStatus, ScanVerdict

_PIECE = 64 * 1024
_SCAN_SECONDS = 120.0


class ClamAvScanner(Adapter, MalwareScannerPort):
    """ClamAV malware scanning, over clamd's documented INSTREAM command.

    The connection is handed in as ``connect``, an async call that returns a
    reader and a writer: security's ``open_local_stream``, bound to clamd's
    address. Only an exact ``OK`` is clean. Anything else, a failure to reach
    clamd included, is infected or an error, and neither passes. Signatures come
    from freshclam or an offline mirror.
    """

    option_id = "objects.scan.clamav"

    async def _open(self):
        connect = self.config.get("connect")
        if connect is None:
            raise ConfigError("The scanner has no connection to ClamAV. لا يوجد اتصال بفاحص ClamAV.")
        return await connect()

    async def _ask(self, command: bytes, chunks: AsyncIterator[bytes] | None = None) -> str:
        """One command and its answer; an empty string when there is no whole answer."""
        try:
            async with asyncio.timeout(_SCAN_SECONDS):
                reader, writer = await self._open()
                try:
                    writer.write(b"z" + command + b"\0")
                    if chunks is not None:
                        sent = 0
                        async for chunk in chunks:
                            sent += len(chunk)
                            if sent > ScanPolicy().max_bytes:
                                return ""  # Never passed unscanned.
                            for at in range(0, len(chunk), _PIECE):
                                piece = chunk[at:at + _PIECE]
                                writer.write(len(piece).to_bytes(4, "big") + piece)
                                await writer.drain()
                        writer.write(bytes(4))
                    await writer.drain()
                    answer = await reader.readuntil(b"\0")
                finally:
                    writer.close()
        except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError,
                DeliveryNotStarted):
            return ""
        return answer[:-1].decode("utf-8", "replace").strip()

    async def scan(self, ctx: Context, data: bytes, *, filename: str = "") -> ScanVerdict:
        async def whole() -> AsyncIterator[bytes]:
            yield data

        return await self.scan_stream(ctx, whole(), filename=filename)

    async def scan_stream(
        self, ctx: Context, chunks: AsyncIterator[bytes], *, filename: str = ""
    ) -> ScanVerdict:
        # The file's name is not sent: INSTREAM has no use for it.
        answer = await self._ask(b"INSTREAM", chunks)
        if answer == "stream: OK":
            return ScanVerdict(ScanStatus.CLEAN, "clamav")
        if answer.startswith("stream: ") and answer.endswith(" FOUND"):
            found = answer.removeprefix("stream: ").removesuffix(" FOUND")
            return ScanVerdict(ScanStatus.INFECTED, "clamav", signature=found)
        return ScanVerdict(ScanStatus.ERROR, "clamav")

    async def signatures_version(self) -> str:
        return await self._ask(b"VERSION")

    async def health(self) -> bool:
        return await self._ask(b"PING") == "PONG"


class IcapScanner(Adapter, MalwareScannerPort):
    """ICAP antivirus gateway. Stub: every method raises NotWired.

    RFC 3507 ICAP (RESPMOD) to the organisation's antivirus gateway.
    """

    option_id = "objects.scan.icap"

    async def scan(self, ctx: Context, data: bytes, *, filename: str = "") -> ScanVerdict:
        self._not_wired()

    async def scan_stream(
        self, ctx: Context, chunks: AsyncIterator[bytes], *, filename: str = ""
    ) -> ScanVerdict:
        self._not_wired()

    async def signatures_version(self) -> str:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class NullScanner(Adapter, MalwareScannerPort):
    """No malware scanning (development). Stub: every method raises NotWired.

    Marks every upload skipped; refused outside development mode.
    """

    option_id = "objects.scan.none"

    async def scan(self, ctx: Context, data: bytes, *, filename: str = "") -> ScanVerdict:
        self._not_wired()

    async def scan_stream(
        self, ctx: Context, chunks: AsyncIterator[bytes], *, filename: str = ""
    ) -> ScanVerdict:
        self._not_wired()

    async def signatures_version(self) -> str:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
