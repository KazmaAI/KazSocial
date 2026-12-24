"""Rate limiting from X's x-rate-limit-* headers, in one process or shared by workers."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XBackoff, XRateLimitKey, XRateLimitPolicy, XRateLimitPort, XRateLimitState,
)


class HeaderRateLimiter(Adapter, XRateLimitPort):
    """Rate limits kept in this process. Stub: every method raises NotWired.

    From ``x-rate-limit-limit``, ``-remaining`` and ``-reset``, and the 24-hour
    ``x-user-limit-24hour-*`` and ``x-app-limit-24hour-*`` headers.
    """

    option_id = "x.api.rate_limit.local"

    # -- XRateLimitPort ----------------------------------------------------

    async def before_call(self, ctx: Context, key: XRateLimitKey) -> XBackoff:
        self._not_wired()

    async def observe(
        self, ctx: Context, key: XRateLimitKey, status: int, headers: Mapping[str, str],
    ) -> XRateLimitState:
        self._not_wired()

    async def rate_limit_state(self, ctx: Context, key: XRateLimitKey) -> XRateLimitState | None:
        self._not_wired()

    async def backoff(self, ctx: Context, key: XRateLimitKey, *, status: int, attempt: int) -> XBackoff:
        self._not_wired()

    async def rate_limit_states(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XRateLimitState, ...]:
        self._not_wired()

    async def set_rate_limit_policy(self, ctx: Context, app_id: XAppId, policy: XRateLimitPolicy) -> None:
        self._not_wired()


class SharedRateLimiter(Adapter, XRateLimitPort):
    """Rate limits kept in the shared cache. Stub: every method raises NotWired.

    Every worker of an app reads and waits on the same limits.
    """

    option_id = "x.api.rate_limit.shared"

    # -- XRateLimitPort ----------------------------------------------------

    async def before_call(self, ctx: Context, key: XRateLimitKey) -> XBackoff:
        self._not_wired()

    async def observe(
        self, ctx: Context, key: XRateLimitKey, status: int, headers: Mapping[str, str],
    ) -> XRateLimitState:
        self._not_wired()

    async def rate_limit_state(self, ctx: Context, key: XRateLimitKey) -> XRateLimitState | None:
        self._not_wired()

    async def backoff(self, ctx: Context, key: XRateLimitKey, *, status: int, attempt: int) -> XBackoff:
        self._not_wired()

    async def rate_limit_states(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XRateLimitState, ...]:
        self._not_wired()

    async def set_rate_limit_policy(self, ctx: Context, app_id: XAppId, policy: XRateLimitPolicy) -> None:
        self._not_wired()
