"""Rate limiters."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import RateDecision, RateLimiterPort, RateRule


class InProcessRateLimiter(Adapter, RateLimiterPort):
    """In-process rate limiter. Stub: every method raises NotWired.

    Token buckets in memory; one process only.
    """

    option_id = "security.rate_limit.memory"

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
