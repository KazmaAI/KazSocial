"""Objects on the local file system."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import ObjectInfo, ObjectStorePort, PutOptions


class LocalObjectStore(Adapter, ObjectStorePort):
    """Local file system. Stub: every method raises NotWired.

    Files under the data directory, one folder per tenant; writes go to a temporary file and are renamed
    into place; retention and holds are kept in a sidecar record.
    """

    option_id = "objects.local"

    async def put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None) -> ObjectInfo:
        self._not_wired()

    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes], options: PutOptions | None = None
    ) -> ObjectInfo:
        self._not_wired()

    async def get(self, ctx: Context, key: str) -> bytes:
        self._not_wired()

    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        self._not_wired()

    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        self._not_wired()

    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        self._not_wired()

    async def delete(self, ctx: Context, key: str) -> bool:
        self._not_wired()

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        self._not_wired()

    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def presign_put(self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300) -> str:
        self._not_wired()

    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
