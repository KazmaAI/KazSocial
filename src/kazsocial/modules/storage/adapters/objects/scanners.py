"""Malware scanners for uploads."""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import MalwareScannerPort, ScanVerdict


class ClamAvScanner(Adapter, MalwareScannerPort):
    """ClamAV malware scanning. Stub: every method raises NotWired.

    clamd over TCP or a Unix socket with the INSTREAM command; signatures from freshclam or an offline
    mirror.
    """

    option_id = "objects.scan.clamav"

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
