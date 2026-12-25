"""Rate limiting from X's x-rate-limit-* headers, in one process or shared by workers."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XBackoff, XRateLimitKey, XRateLimitPolicy, XRateLimitPort, XRateLimitState,
)

#: X's usual window. Used where X has not said when a limit comes back.
_WINDOW = timedelta(minutes=15)

#: How long a call given out and never answered is still counted as on its way.
_IN_FLIGHT = timedelta(minutes=5)

#: X gives the reset in whole seconds, so one more is waited.
_MARGIN = timedelta(seconds=1)

#: The three limits X reports, by header prefix.
_HEADERS = (
    ("window", "x-rate-limit"), ("user_24h", "x-user-limit-24hour"), ("app_24h", "x-app-limit-24hour"),
)

_WINDOW_USED_UP = "X's limit for this call is used up for now. انتهى حد X لهذا الطلب مؤقتًا."
_DAY_USED_UP = "X's 24-hour limit is used up. انتهى حد X لأربع وعشرين ساعة."


@dataclass(slots=True)
class _Bucket:
    """One limit as this process counts it."""

    limit: int | None
    remaining: int
    reset_at: datetime
    assumed: bool = False  # the window rolled over and X has not answered in it yet


@dataclass(slots=True)
class _Memory:
    """Everything the limiter knows. It is empty after a restart."""

    buckets: dict[tuple, _Bucket] = field(default_factory=dict)
    in_flight: dict[tuple, list[datetime]] = field(default_factory=dict)
    states: dict[tuple, XRateLimitState] = field(default_factory=dict)
    policies: dict[tuple, XRateLimitPolicy] = field(default_factory=dict)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _call(ctx: Context, key: XRateLimitKey) -> tuple:
    """One limit as X counts it: the app, the user (None for app-only) and the operation."""
    return (ctx.tenant_id, key.app_id, key.account_id, key.operation_id)


def _bucket_keys(ctx: Context, key: XRateLimitKey) -> dict[str, tuple]:
    """The limits one call spends."""
    found = {
        "window": ("window", *_call(ctx, key)),
        "app_24h": ("app_24h", ctx.tenant_id, key.app_id, key.operation_id),
    }
    if key.account_id is not None:
        found["user_24h"] = ("user_24h", *_call(ctx, key))
    return found


def _number(headers: Mapping[str, str], name: str) -> int | None:
    try:
        value = int(headers[name])
    except (KeyError, TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _moment(headers: Mapping[str, str], name: str) -> datetime | None:
    seconds = _number(headers, name)
    if seconds is None:
        return None
    try:
        return datetime.fromtimestamp(seconds, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _pending(memory: _Memory, call: tuple, now: datetime) -> int:
    """Calls of this limit given out and not answered yet."""
    kept = [at for at in memory.in_flight.get(call, ()) if now - at < _IN_FLIGHT]
    memory.in_flight[call] = kept
    return len(kept)


def _pending_of(memory: _Memory, bucket_key: tuple, now: datetime) -> int:
    if bucket_key[0] != "app_24h":
        return _pending(memory, bucket_key[1:], now)
    _, tenant, app, operation = bucket_key
    return sum(
        _pending(memory, call, now) for call in list(memory.in_flight)
        if (call[0], call[1], call[3]) == (tenant, app, operation)
    )


def _live(memory: _Memory, bucket_key: tuple, now: datetime) -> _Bucket | None:
    """The bucket as it stands now.

    Past its reset the window is new: its size is the last one X named, less
    what is on its way, until X answers. With no size, nothing is known.
    """
    bucket = memory.buckets.get(bucket_key)
    if bucket is None or now < bucket.reset_at + _MARGIN:
        return bucket
    if bucket.limit is None:
        del memory.buckets[bucket_key]
        return None
    left = max(0, bucket.limit - _pending_of(memory, bucket_key, now))
    fresh = memory.buckets[bucket_key] = _Bucket(bucket.limit, left, now + _WINDOW, assumed=True)
    return fresh


def _merge(memory: _Memory, bucket_key: tuple, seen: _Bucket, now: datetime) -> None:
    """Take in what X said, never raising what is left inside one window."""
    known = _live(memory, bucket_key, now)
    if known is None:
        memory.buckets[bucket_key] = seen
        return
    if not known.assumed:
        if seen.reset_at < known.reset_at:
            return  # a late answer from an older window
        if seen.reset_at > known.reset_at:
            memory.buckets[bucket_key] = seen
            return
    elif seen.reset_at + _MARGIN <= now:
        return  # an answer from a window already over
    seen.remaining = min(seen.remaining, known.remaining)
    memory.buckets[bucket_key] = seen


def _blocked(
    memory: _Memory, ctx: Context, key: XRateLimitKey, headroom: int, now: datetime,
) -> tuple[datetime, str] | None:
    """When every used-up limit of this call is back, and why; None when it may go."""
    worst: tuple[datetime, str] | None = None
    for name, bucket_key in _bucket_keys(ctx, key).items():
        bucket = _live(memory, bucket_key, now)
        if bucket is None:
            continue
        # The headroom never takes a whole limit: a limit of one is still usable.
        kept = headroom if bucket.limit is None else max(0, min(headroom, bucket.limit - 1))
        if bucket.remaining > kept:
            continue
        until = bucket.reset_at + _MARGIN
        if worst is None or until > worst[0]:
            worst = until, _WINDOW_USED_UP if name == "window" else _DAY_USED_UP
    return worst


class HeaderRateLimiter(Adapter, XRateLimitPort):
    """Rate limits kept in this process, from what X's answers say.

    From ``x-rate-limit-limit``, ``-remaining`` and ``-reset``, and the 24-hour
    ``x-user-limit-24hour-*`` and ``x-app-limit-24hour-*`` headers. A limit is
    X's: per app and operation, and per user when the call is made for one.

    Each ``before_call`` that says go counts as one call on its way, and the
    caller reports the answer with ``observe``. After a restart nothing is
    known, so the first calls go and teach it.
    """

    option_id = "x.api.rate_limit.local"

    def _memory(self) -> _Memory:
        memory = getattr(self, "_kept", None)
        if memory is None:
            memory = self._kept = _Memory()
        return memory

    def _limits(self, ctx: Context, app_id: XAppId) -> XRateLimitPolicy:
        return self._memory().policies.get((ctx.tenant_id, app_id), XRateLimitPolicy())

    # -- XRateLimitPort ----------------------------------------------------

    async def before_call(self, ctx: Context, key: XRateLimitKey) -> XBackoff:
        """Zero means go, and takes one from every limit known for the call."""
        memory, policy, now = self._memory(), self._limits(ctx, key.app_id), _now()
        blocked = _blocked(memory, ctx, key, policy.headroom, now)
        if blocked is not None:
            until, reason = blocked
            wait = until - now
            return XBackoff(wait.total_seconds(), reason, refuse=wait > policy.max_wait)
        for bucket_key in _bucket_keys(ctx, key).values():
            bucket = _live(memory, bucket_key, now)
            if bucket is not None:
                bucket.remaining -= 1
        call = _call(ctx, key)
        _pending(memory, call, now)
        memory.in_flight[call].append(now)
        return XBackoff(0.0)

    async def observe(
        self, ctx: Context, key: XRateLimitKey, status: int, headers: Mapping[str, str],
    ) -> XRateLimitState:
        """Learn from one answer. A 429 empties the window whatever its headers say."""
        memory, policy, now = self._memory(), self._limits(ctx, key.app_id), _now()
        call = _call(ctx, key)
        if _pending(memory, call, now):
            memory.in_flight[call].pop(0)
        sent = {str(name).lower(): value for name, value in headers.items()}
        said: dict[str, tuple[int | None, int | None, datetime | None]] = {
            name: (
                _number(sent, f"{prefix}-limit"), _number(sent, f"{prefix}-remaining"),
                _moment(sent, f"{prefix}-reset"),
            )
            for name, prefix in _HEADERS
        }
        buckets = _bucket_keys(ctx, key)
        for name, bucket_key in buckets.items():
            limit, remaining, reset_at = said[name]
            if remaining is None:
                continue
            left = max(0, remaining - _pending_of(memory, bucket_key, now))
            _merge(memory, bucket_key, _Bucket(limit, left, reset_at or now + _WINDOW), now)
        if status == 429:
            limit, _, reset_at = said["window"]
            known = _live(memory, buckets["window"], now)
            until = max(reset_at or now + _WINDOW, now + policy.base_backoff)
            if known is not None:
                limit = limit if limit is not None else known.limit
                if not known.assumed and known.remaining <= 0:
                    until = max(until, known.reset_at)
            memory.buckets[buckets["window"]] = _Bucket(limit, 0, until)
        limit, remaining, reset_at = said["window"]
        state = XRateLimitState(
            operation_id=key.operation_id, limit=limit, remaining=remaining, reset_at=reset_at,
            user_24h_limit=said["user_24h"][0], user_24h_remaining=said["user_24h"][1],
            app_24h_limit=said["app_24h"][0], app_24h_remaining=said["app_24h"][1], observed_at=now,
        )
        if any(value is not None for values in said.values() for value in values):
            memory.states[call] = state
        return state

    async def rate_limit_state(self, ctx: Context, key: XRateLimitKey) -> XRateLimitState | None:
        """What X last said about this limit; None when it has said nothing."""
        return self._memory().states.get(_call(ctx, key))

    async def backoff(self, ctx: Context, key: XRateLimitKey, *, status: int, attempt: int) -> XBackoff:
        """Double each attempt, add jitter, and after a 429 wait at least for X's reset.

        It says how long, never whether: a write whose outcome is unknown is
        not retried.
        """
        memory, policy, now = self._memory(), self._limits(ctx, key.app_id), _now()
        step = policy.base_backoff * 2 ** min(max(attempt, 1) - 1, 20)
        # Jitter only lengthens a wait, so no call leaves earlier than the step.
        seconds = min(step, policy.max_backoff).total_seconds() * (1 + random.uniform(0, policy.jitter))
        seconds = min(seconds, policy.max_backoff.total_seconds())
        reason = ""
        if status == 429:
            blocked = _blocked(memory, ctx, key, 0, now)
            if blocked is not None:
                until, reason = blocked
                seconds = max(seconds, (until - now).total_seconds())
        return XBackoff(seconds, reason, refuse=seconds > policy.max_wait.total_seconds())

    async def rate_limit_states(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XRateLimitState, ...]:
        """What X last said about every limit of an account."""
        return tuple(
            state for (tenant, _, account, _), state in self._memory().states.items()
            if tenant == ctx.tenant_id and account == account_id
        )

    async def set_rate_limit_policy(self, ctx: Context, app_id: XAppId, policy: XRateLimitPolicy) -> None:
        """Change the waiting and the headroom. Kept in this process only."""
        if (policy.headroom < 0 or not 0 <= policy.jitter <= 1 or policy.base_backoff <= timedelta(0)
                or policy.max_backoff < policy.base_backoff or policy.max_wait < timedelta(0)):
            raise ConfigError("The rate limit policy is out of bounds. سياسة حد المعدل خارج الحدود.")
        self._memory().policies[(ctx.tenant_id, app_id)] = policy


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
