"""Rate limiters."""

from __future__ import annotations

import ipaddress
import time

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.security.ports import RateDecision, RateLimiterPort, RateRule


def _caller(key: str) -> str:
    """An IPv6 address counts as its /64: one caller holds every address in it."""
    if ":" not in key:
        return key
    try:
        address = ipaddress.ip_address(key)
    except ValueError:
        return key
    if address.version != 6 or address.ipv4_mapped is not None:
        return key
    return str(ipaddress.ip_network((int(address) >> 64 << 64, 64)))


class InProcessRateLimiter(Adapter, RateLimiterPort):
    """In-process rate limiter: a sliding window in memory, one process only.

    Each key keeps the times of its hits inside the window. A refused hit is not
    counted. ``burst`` adds to the limit.
    """

    option_id = "security.rate_limit.memory"

    #: When this many keys are held, the ones with nothing left in their window go.
    _PRUNE_AT = 50_000

    def _decide(self, rule: RateRule, key: tuple, take: bool) -> RateDecision:
        now = time.monotonic()
        key = (*key[:2], _caller(key[2]))
        held = self.__dict__.setdefault("_hits", {})
        if len(held) >= self._PRUNE_AT and key not in held:
            for old, (window, times) in list(held.items()):
                if not times or times[-1] <= now - window:
                    del held[old]
            if len(held) >= self._PRUNE_AT:
                # Full of live keys: a new one is refused rather than uncounted.
                return RateDecision(False, rule.limit, 0, rule.window_s)
        times = [at for at in held.get(key, (0, []))[1] if at > now - rule.window_s]
        limit = rule.limit + rule.burst
        allowed = len(times) < limit
        if allowed and take:
            times.append(now)
        held[key] = (rule.window_s, times)
        wait = 0.0 if allowed else times[0] + rule.window_s - now
        return RateDecision(allowed, limit, max(0, limit - len(times)), wait)

    async def hit(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        return self._decide(rule, (ctx.tenant_id, rule.name, key), True)

    async def peek(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        return self._decide(rule, (ctx.tenant_id, rule.name, key), False)

    async def reset(self, ctx: Context, rule: RateRule, key: str) -> None:
        self.__dict__.get("_hits", {}).pop((ctx.tenant_id, rule.name, _caller(key)), None)

    @tenantless
    async def hit_anonymous(self, rule: RateRule, key: str) -> RateDecision:
        return self._decide(rule, (None, rule.name, key), True)

    @tenantless
    async def reset_anonymous(self, rule: RateRule, key: str) -> None:
        self.__dict__.get("_hits", {}).pop((None, rule.name, _caller(key)), None)


class RedisRateLimiter(Adapter, RateLimiterPort):
    """Rate limiter on Redis or Valkey. Stub: every method raises NotWired.

    A sliding-window counter in one Lua script, shared by every replica.
    """

    option_id = "security.rate_limit.redis"

    async def hit(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        self._not_wired()

    async def peek(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        self._not_wired()

    async def reset(self, ctx: Context, rule: RateRule, key: str) -> None:
        self._not_wired()

    async def hit_anonymous(self, rule: RateRule, key: str) -> RateDecision:
        self._not_wired()

    async def reset_anonymous(self, rule: RateRule, key: str) -> None:
        self._not_wired()
