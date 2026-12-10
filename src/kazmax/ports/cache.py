"""Cache: short-lived values shared between requests and processes.

A cache is never the only copy of anything. Every key is namespaced by its
tenant (:func:`tenant_key`), so one organisation never reads another's entry,
and clearing a tenant removes all of its entries.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from kazmax.kernel.context import Context
from kazmax.kernel.base import Port, tenantless


def tenant_key(ctx: Context, key: str) -> str:
    """*key* inside the namespace of ``ctx``'s tenant."""
    return f"t:{ctx.tenant_id}:{key}"


@dataclass(frozen=True, slots=True)
class CacheStats:
    entries: int | None
    hits: int
    misses: int
    memory_bytes: int | None = None


class CachePort(Port):
    """One cache."""

    @abstractmethod
    async def get(self, ctx: Context, key: str) -> bytes | None:
        """The value, or ``None`` when absent or expired."""

    @abstractmethod
    async def get_many(self, ctx: Context, keys: Sequence[str]) -> dict[str, bytes]:
        """The values present among *keys*."""

    @abstractmethod
    async def set(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> None:
        """Store *value*, for *ttl_s* seconds when given."""

    @abstractmethod
    async def set_many(self, ctx: Context, items: Mapping[str, bytes], *, ttl_s: float | None = None) -> None:
        """Store several values."""

    @abstractmethod
    async def add(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> bool:
        """Store *value* only if *key* is absent; return whether it was stored."""

    @abstractmethod
    async def delete(self, ctx: Context, key: str) -> bool:
        """Remove one key."""

    @abstractmethod
    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        """Remove every key under *prefix*."""

    @abstractmethod
    async def incr(self, ctx: Context, key: str, by: int = 1, *, ttl_s: float | None = None) -> int:
        """Add *by* to a counter and return the new value."""

    @abstractmethod
    async def expire(self, ctx: Context, key: str, ttl_s: float) -> bool:
        """Set a new time to live."""

    @abstractmethod
    async def clear_tenant(self, ctx: Context) -> int:
        """Remove every entry of the tenant (forget and offboarding)."""

    @tenantless
    @abstractmethod
    async def ping(self) -> float:
        """Round-trip time in milliseconds."""

    @tenantless
    @abstractmethod
    async def stats(self) -> CacheStats:
        """Hits, misses and size."""
