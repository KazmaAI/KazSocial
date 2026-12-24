"""No cache: every read misses."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import CachePort, CacheStats


class NullCache(Adapter, CachePort):
    """No cache. Stub: every method raises NotWired.

    Stores nothing; every get misses. KazSocial works without a cache, only slower.
    """

    option_id = "cache.none"

    async def get(self, ctx: Context, key: str) -> bytes | None:
        self._not_wired()

    async def get_many(self, ctx: Context, keys: Sequence[str]) -> dict[str, bytes]:
        self._not_wired()

    async def set(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> None:
        self._not_wired()

    async def set_many(self, ctx: Context, items: Mapping[str, bytes], *, ttl_s: float | None = None) -> None:
        self._not_wired()

    async def add(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> bool:
        self._not_wired()

    async def delete(self, ctx: Context, key: str) -> bool:
        self._not_wired()

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        self._not_wired()

    async def incr(self, ctx: Context, key: str, by: int = 1, *, ttl_s: float | None = None) -> int:
        self._not_wired()

    async def expire(self, ctx: Context, key: str, ttl_s: float) -> bool:
        self._not_wired()

    async def clear_tenant(self, ctx: Context) -> int:
        self._not_wired()

    async def ping(self) -> float:
        self._not_wired()

    async def stats(self) -> CacheStats:
        self._not_wired()
