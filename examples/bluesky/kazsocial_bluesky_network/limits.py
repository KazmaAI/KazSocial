"""Counting the platform's rate limits, per account, in the database.

The limits are the module's own settings (``settings.py``), read through the
adapter's organisation-scoped ``SettingReader``. The count is a row per bucket
and window in ``bluesky_rate_counts``, so two processes share it: the upsert
takes the row lock and the second process sees the first one's count.

A request is refused before it leaves when the next one would pass a limit,
and the refusal says when it may be tried again. A count that cannot be read
or written raises, so nothing is sent. The platform's own response headers are
honoured when they are stricter: an exhausted header blocks the account until
the reset it names, and a stated limit or remaining count lowers the cap.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

#: One bucket per declared limit, and the window each counts over.
WINDOWS = {
    "points_hour": timedelta(hours=1),
    "points_day": timedelta(days=1),
    "requests_5_min": timedelta(minutes=5),
}
#: The row that holds what the platform's headers said. One per account.
PLATFORM = "platform"
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
#: The setting each bucket's maximum is declared in.
SETTING_IDS = {
    "points_hour": "bluesky.write.points_per_hour",
    "points_day": "bluesky.write.points_per_day",
    "requests_5_min": "bluesky.api.requests_per_5_min",
}
#: The window a rate-limit policy names, in seconds, as its bucket.
BY_WINDOW = {300: "requests_5_min", 3600: "points_hour", 86400: "points_day"}


def now_of(adapter) -> datetime:
    """The adapter's clock, for a test; the real time otherwise."""
    clock = adapter.config.get("now")
    value = clock() if callable(clock) else datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        raise ValueError("now must be a datetime")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def window_start(moment: datetime, bucket: str) -> datetime:
    """The start of the fixed window *moment* falls in."""
    if bucket == "points_hour":
        return moment.replace(minute=0, second=0, microsecond=0)
    if bucket == "points_day":
        return moment.replace(hour=0, minute=0, second=0, microsecond=0)
    return moment.replace(minute=moment.minute - moment.minute % 5, second=0, microsecond=0)


async def _limits(adapter, ctx) -> dict[str, int]:
    """Each bucket's maximum, from the module's declared settings.

    A missing reader, a refused read or a value that is not a whole number
    refuses: the request is not sent on a limit that could not be read.
    """
    from kazsocial.kernel.errors import RefusedBeforeEffect

    reader = adapter.config.get("settings")
    if reader is None:
        raise RefusedBeforeEffect(
            "The rate limits cannot be read here. لا يمكن قراءة حدود المعدل هنا.",
            reason="rate_limit_setting",
        )
    found: dict[str, int] = {}
    for bucket, setting_id in SETTING_IDS.items():
        value = await reader.value(ctx, setting_id)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise RefusedBeforeEffect(
                "A rate limit is not a whole number. حد معدل ليس عددا صحيحا.",
                reason="rate_limit_setting",
            )
        found[bucket] = value
    return found


async def claim(adapter, ctx, account_id, points: int, requests: int = 1) -> None:
    """Count one request in every bucket, or refuse before it leaves.

    The three upserts and the platform block check run in one transaction. A
    refusal raises inside it, so the counts this request added roll back: a
    request that did not leave is not counted.
    """
    database = adapter.config.get("database")
    if database is None:
        return
    limits = await _limits(adapter, ctx)
    moment = now_of(adapter)
    cost = {"points_hour": points, "points_day": points, "requests_5_min": requests}
    from kazsocial.kernel.errors import RefusedBeforeEffect
    from kazsocial.kernel.ids import new_id

    from kazsocial_bluesky_network.ports import RateLimited

    async def work(session):
        blocked = await session.fetch_value(
            "select blocked_until from bluesky_rate_counts "
            "where tenant_id = %s and account_id = %s and bucket = %s and window_start = %s",
            (ctx.tenant_id, account_id, PLATFORM, _EPOCH),
        )
        if isinstance(blocked, datetime):
            until = blocked if blocked.tzinfo is not None else blocked.replace(tzinfo=timezone.utc)
            if until > moment:
                raise RateLimited(until)
        full: list[datetime] = []
        for bucket, amount in cost.items():
            if amount <= 0:
                continue
            start = window_start(moment, bucket)
            row = await session.fetch_one(
                "insert into bluesky_rate_counts "
                "(id, tenant_id, account_id, bucket, window_start, used) "
                "values (%s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, account_id, bucket, window_start) do update set "
                "used = bluesky_rate_counts.used + excluded.used, updated_at = now() "
                "returning used, limit_now",
                (new_id(), ctx.tenant_id, account_id, bucket, start, amount),
            )
            limit = limits[bucket]
            if row["limit_now"] is not None:
                limit = min(limit, int(row["limit_now"]))
            if int(row["used"]) > limit:
                full.append(start + WINDOWS[bucket])
        if full:
            raise RateLimited(max(full))

    try:
        await database.transaction(ctx, work)
    except RefusedBeforeEffect:
        raise
    except Exception as exc:
        # Nothing has left. The reason keeps it apart from a no: the send path
        # keeps the reply and tries again.
        raise RefusedBeforeEffect(
            "The rate-limit count could not be read. تعذّرت قراءة عداد حد المعدل.",
            reason="could_not_tell",
        ) from exc


def _header(headers: object, name: str) -> str | None:
    if not isinstance(headers, Mapping):
        return None
    for key, value in headers.items():
        if str(key).lower() == name:
            return str(value).strip()
    return None


def _whole(text: str | None) -> int | None:
    if text is None:
        return None
    try:
        number = int(text)
    except ValueError:
        return None
    return number if number >= 0 else None


def _at(text: str | None, moment: datetime) -> datetime | None:
    """A reset as a moment. An epoch is a moment; a small number is seconds away."""
    number = _whole(text)
    if number is None:
        return None
    if number > 1_000_000_000:
        return datetime.fromtimestamp(number, timezone.utc)
    return moment + timedelta(seconds=number)


def _policy(text: str | None) -> tuple[int | None, int | None]:
    """``(limit, window seconds)`` from ``3000;w=300``. Each part may be absent."""
    if not text:
        return None, None
    limit: int | None = None
    window: int | None = None
    for part in text.split(";"):
        part = part.strip()
        if part.startswith("w="):
            window = _whole(part[2:])
        elif part:
            limit = _whole(part)
    return limit, window


async def absorb(adapter, ctx, account_id, headers: object) -> datetime | None:
    """Record what the platform's own headers said, when it is stricter.

    Returns the moment the account is blocked until, if the headers said it is
    exhausted. A stated limit or remaining count lowers that bucket's cap for
    its current window. Nothing is written when no such header is present.

    It runs after the request left, so it never raises: a count that could not
    be recorded says nothing about whether the reply was sent.
    """
    database = adapter.config.get("database")
    if database is None:
        return None
    moment = now_of(adapter)
    remaining = _whole(_header(headers, "ratelimit-remaining"))
    policy_limit, policy_window = _policy(_header(headers, "ratelimit-policy"))
    limit = _whole(_header(headers, "ratelimit-limit"))
    if limit is None:
        limit = policy_limit
    bucket = BY_WINDOW.get(policy_window or 0)
    reset = _at(_header(headers, "ratelimit-reset"), moment)
    reset = reset or _at(_header(headers, "retry-after"), moment)
    if remaining is None and limit is None and reset is None:
        return None
    if bucket is None and remaining != 0:
        return None
    until = reset or moment + WINDOWS[bucket or "requests_5_min"]

    from kazsocial.kernel.ids import new_id

    blocked: datetime | None = None

    async def work(session):
        nonlocal blocked
        if remaining is not None and remaining <= 0:
            await session.execute(
                "insert into bluesky_rate_counts "
                "(id, tenant_id, account_id, bucket, window_start, blocked_until) "
                "values (%s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, account_id, bucket, window_start) do update set "
                "blocked_until = greatest("
                "coalesce(bluesky_rate_counts.blocked_until, excluded.blocked_until), "
                "excluded.blocked_until), updated_at = now()",
                (new_id(), ctx.tenant_id, account_id, PLATFORM, _EPOCH, until),
            )
            blocked = until
            return
        if bucket is None or (limit is None and remaining is None):
            return
        start = window_start(moment, bucket)
        used = await session.fetch_value(
            "select used from bluesky_rate_counts "
            "where tenant_id = %s and account_id = %s and bucket = %s and window_start = %s",
            (ctx.tenant_id, account_id, bucket, start),
        )
        cap = limit
        if remaining is not None:
            left = (int(used) if isinstance(used, int) else 0) + remaining
            cap = left if cap is None else min(cap, left)
        if cap is None:
            return
        await session.execute(
            "insert into bluesky_rate_counts "
            "(id, tenant_id, account_id, bucket, window_start, limit_now) "
            "values (%s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, bucket, window_start) do update set "
            "limit_now = least("
            "coalesce(bluesky_rate_counts.limit_now, excluded.limit_now), "
            "excluded.limit_now), updated_at = now()",
            (new_id(), ctx.tenant_id, account_id, bucket, start, cap),
        )

    try:
        await database.transaction(ctx, work)
    except Exception as exc:
        logger.warning("The platform's rate limits were not recorded: %s", type(exc).__name__)
        return until if remaining == 0 else None
    return blocked
