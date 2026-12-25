"""The post ledger in Postgres: quota counting and duplicate detection.

``x_quota_ledger`` keeps one row per window with a count. This adapter keeps
one row per post -- ``x_quota_entries`` -- so that reserve, confirm, release,
duplicates and deleted posts are each a row, and a deleted post still counts.
Read counts live in ``x_quota_reads`` and an account's local caps in
``x_quota_policies``. It never talks to X.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, KazSocialError, QuotaExceeded
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.text import fold
from kazsocial.modules.networks.x.ports import (
    XAccountId, XDuplicateMatch, XPostRef, XPublicationId, XPublicationKind, XQuotaEntry, XQuotaEntryId,
    XQuotaPolicy, XQuotaPort, XQuotaReservation, XQuotaStatus,
)

#: How far back the duplicate check of a reservation reaches. Matches the
#: posting policy's default duplicate window.
_DUPLICATE_WINDOW = timedelta(days=30)

#: The counting window of quota_status.
_POSTING_WINDOW = timedelta(hours=24)
_MONTH = timedelta(days=30)


def _digest(text: str) -> str:
    """The digest of folded text: compared for duplicates, never stored as text."""
    return hashlib.sha256(fold(text).encode("utf-8")).hexdigest()


def _db(adapter: PostgresXQuotaLedger):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


async def _policy_row(session, ctx: Context, account_id: XAccountId):
    return await session.fetch_one(
        "select posts_per_24h, posts_per_month, reads_per_month, near_limit_ratio, reservation_ttl "
        "from x_quota_policies where tenant_id = %s and x_account_id = %s",
        (ctx.tenant_id, account_id),
    )


def _policy(policy_row) -> XQuotaPolicy:
    if policy_row is None:
        return XQuotaPolicy()
    return XQuotaPolicy(
        posts_per_24h=policy_row["posts_per_24h"],
        posts_per_month=policy_row["posts_per_month"],
        reads_per_month=policy_row["reads_per_month"],
        near_limit_ratio=policy_row["near_limit_ratio"],
        reservation_ttl=policy_row["reservation_ttl"],
    )


class PostgresXQuotaLedger(Adapter, XQuotaPort):
    """The post ledger: quota counting and duplicate detection in Postgres.

    Tables ``x_quota_entries``, ``x_quota_reads`` and ``x_quota_policies``.
    Port design from Kazma's ``x_api/ledger.py``: a deleted post still counts,
    and the duplicate check compares text folded by ``kazsocial.kernel.text.fold``.
    """

    option_id = "x.api.quota.ledger_postgres"

    # -- XQuotaPort --------------------------------------------------------

    async def reserve(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, text: str, *, at: datetime,
    ) -> XQuotaReservation:
        """Hold one slot before sending; raises QuotaExceeded when none is left.

        One transaction takes the per-account lock first, counts what is
        reserved or confirmed in each window of the policy, checks the
        duplicate, and only then inserts. Two reservations at once can never
        both take the last place.
        """
        text_hash = _digest(text)

        async def work(session):
            await session.execute(
                "select pg_advisory_xact_lock(hashtext(%s))",
                (f"{ctx.tenant_id}:{account_id}",),
            )
            policy = _policy(await _policy_row(session, ctx, account_id))

            # Expired reservations give their slots back before anything counts.
            await session.execute(
                "update x_quota_entries set state = 'released', released_at = %s, updated_at = %s "
                "where tenant_id = %s and x_account_id = %s and state = 'reserved' "
                "and reserved_at + %s <= %s",
                (at, at, ctx.tenant_id, account_id, policy.reservation_ttl, at),
            )

            if policy.posts_per_24h is not None:
                used = await session.fetch_value(
                    "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                    "and state <> 'released' and created_at > %s and created_at <= %s",
                    (ctx.tenant_id, account_id, at - _POSTING_WINDOW, at),
                )
                if int(used or 0) >= policy.posts_per_24h:
                    raise QuotaExceeded(
                        "The 24-hour post quota is used up.", quota="posts_per_24h",
                    )
            if policy.posts_per_month is not None:
                used = await session.fetch_value(
                    "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                    "and state <> 'released' and created_at > %s and created_at <= %s",
                    (ctx.tenant_id, account_id, at - _MONTH, at),
                )
                if int(used or 0) >= policy.posts_per_month:
                    raise QuotaExceeded(
                        "The monthly post quota is used up.", quota="posts_per_month",
                    )
            match = await session.fetch_one(
                "select created_at, post, publication_id from x_quota_entries "
                "where tenant_id = %s and x_account_id = %s and text_hash = %s and state <> 'released' "
                "and created_at > %s and created_at <= %s order by created_at desc limit 1",
                (ctx.tenant_id, account_id, text_hash, at - _DUPLICATE_WINDOW, at),
            )
            if match is not None:
                raise QuotaExceeded(
                    "This post is a duplicate of one posted in the duplicate window.",
                    quota="duplicate",
                )

            entry_id = new_id()
            await session.execute(
                "insert into x_quota_entries (id, tenant_id, x_account_id, kind, text_hash, state, "
                "reserved_at, created_at, updated_at) values (%s, %s, %s, %s, %s, 'reserved', %s, %s, %s)",
                (entry_id, ctx.tenant_id, account_id, kind, text_hash, at, at, at),
            )
            return entry_id

        entry_id = await _db(self).transaction(ctx, work)
        return XQuotaReservation(
            id=entry_id, account_id=account_id, kind=kind, text_hash=text_hash,
            reserved_at=at, expires_at=at + policy.reservation_ttl,
        )

    async def confirm(
        self, ctx: Context, reservation_id: XQuotaEntryId, post: XPostRef,
        publication_id: XPublicationId | None = None,
    ) -> None:
        """X accepted the post: the slot is used. Safe to repeat with the same values."""
        async def work(session):
            account_row = await session.fetch_one(
                "select x_account_id from x_quota_entries where id = %s and tenant_id = %s",
                (reservation_id, ctx.tenant_id),
            )
            if account_row is None:
                raise KazSocialError("no reservation with that id")
            await session.execute(
                "select pg_advisory_xact_lock(hashtext(%s))",
                (f"{ctx.tenant_id}:{account_row['x_account_id']}",),
            )
            row = await session.fetch_one(
                "select state, post, publication_id from x_quota_entries where id = %s and tenant_id = %s",
                (reservation_id, ctx.tenant_id),
            )
            if row is None:
                raise KazSocialError("no reservation with that id")
            if row["state"] == "confirmed":
                if row["post"] != post or row["publication_id"] != publication_id:
                    raise KazSocialError("confirming a reservation with another post id")
                return
            if row["state"] == "released":
                raise KazSocialError("a released reservation cannot be confirmed")
            await session.execute(
                "update x_quota_entries set state = 'confirmed', post = %s, publication_id = %s, "
                "confirmed_at = now(), updated_at = now() "
                "where id = %s and tenant_id = %s and state = 'reserved'",
                (post, publication_id, reservation_id, ctx.tenant_id),
            )

        await _db(self).transaction(ctx, work)

    async def release(self, ctx: Context, reservation_id: XQuotaEntryId, reason: str) -> None:
        """Nothing was sent: give the slot back. Never after an unknown outcome."""
        del reason  # nothing to store: a released row is the record that nothing was sent

        async def work(session):
            account_row = await session.fetch_one(
                "select x_account_id from x_quota_entries where id = %s and tenant_id = %s",
                (reservation_id, ctx.tenant_id),
            )
            if account_row is None:
                raise KazSocialError("no reservation with that id")
            await session.execute(
                "select pg_advisory_xact_lock(hashtext(%s))",
                (f"{ctx.tenant_id}:{account_row['x_account_id']}",),
            )
            row = await session.fetch_one(
                "select state from x_quota_entries where id = %s and tenant_id = %s",
                (reservation_id, ctx.tenant_id),
            )
            if row is None:
                raise KazSocialError("no reservation with that id")
            if row["state"] == "released":
                return
            if row["state"] == "confirmed":
                raise KazSocialError("a confirmed reservation is never released")
            await session.execute(
                "update x_quota_entries set state = 'released', released_at = now(), updated_at = now() "
                "where id = %s and tenant_id = %s and state = 'reserved'",
                (reservation_id, ctx.tenant_id),
            )

        await _db(self).transaction(ctx, work)

    async def record_external(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, post: XPostRef, text: str,
        *, at: datetime,
    ) -> None:
        """Count a post found on X by reconciliation, which no reservation covered."""
        text_hash = _digest(text)

        async def work(session):
            exists = await session.fetch_value(
                "select 1 from x_quota_entries where tenant_id = %s and x_account_id = %s and post = %s "
                "and state <> 'released' limit 1",
                (ctx.tenant_id, account_id, post),
            )
            if exists:
                return
            await session.execute(
                "insert into x_quota_entries (id, tenant_id, x_account_id, kind, text_hash, state, "
                "confirmed_at, post, created_at, updated_at) "
                "values (%s, %s, %s, %s, %s, 'confirmed', %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, account_id, kind, text_hash, at, post, at, at),
            )

        await _db(self).transaction(ctx, work)

    async def mark_post_deleted(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> bool:
        """Note a deletion. The post still counts against the quota."""

        async def work(session):
            marked = await session.execute(
                "update x_quota_entries set deleted_at = now(), updated_at = now() "
                "where tenant_id = %s and x_account_id = %s and post = %s and deleted_at is null",
                (ctx.tenant_id, account_id, post),
            )
            return int(marked or 0) > 0

        return await _db(self).transaction(ctx, work)

    async def count_since(
        self, ctx: Context, account_id: XAccountId, since: datetime,
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> int:
        """Posts created since *since*, deleted ones included."""

        async def work(session):
            if kinds:
                return int(await session.fetch_value(
                    "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                    "and state <> 'released' and created_at >= %s and kind = any(%s)",
                    (ctx.tenant_id, account_id, since, [str(k) for k in kinds]),
                ) or 0)
            return int(await session.fetch_value(
                "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and state <> 'released' and created_at >= %s",
                (ctx.tenant_id, account_id, since),
            ) or 0)

        return await _db(self).transaction(ctx, work)

    async def find_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str, window: timedelta,
    ) -> XDuplicateMatch | None:
        """An earlier post with the same folded text inside *window*."""
        text_hash = _digest(text)

        async def work(session):
            row = await session.fetch_one(
                "select created_at, post, publication_id from x_quota_entries "
                "where tenant_id = %s and x_account_id = %s and text_hash = %s and state <> 'released' "
                "and created_at >= now() - %s and created_at <= now() order by created_at desc limit 1",
                (ctx.tenant_id, account_id, text_hash, window),
            )
            if row is None:
                return None
            return XDuplicateMatch(
                account_id=account_id, created_at=row["created_at"], post=row["post"],
                publication_id=row["publication_id"],
            )

        return await _db(self).transaction(ctx, work)

    async def quota_status(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        """Used, limit and reset, for the plan page and before each post."""

        async def work(session):
            policy = _policy(await _policy_row(session, ctx, account_id))
            now = await session.fetch_value("select now()")
            day_start = now - _POSTING_WINDOW
            month_start = now - _MONTH

            used = int(await session.fetch_value(
                "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and state <> 'released' and created_at > %s and created_at <= %s",
                (ctx.tenant_id, account_id, day_start, now),
            ) or 0)
            oldest = await session.fetch_value(
                "select min(created_at) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and state <> 'released' and created_at > %s and created_at <= %s",
                (ctx.tenant_id, account_id, day_start, now),
            )
            if policy.posts_per_24h is None:
                resets_at = None
            elif oldest is not None:
                resets_at = oldest + _POSTING_WINDOW
            else:
                resets_at = now + _POSTING_WINDOW
            near_limit = (
                policy.posts_per_24h is not None
                and used >= policy.posts_per_24h * policy.near_limit_ratio
            )
            monthly_used = int(await session.fetch_value(
                "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and state <> 'released' and created_at > %s and created_at <= %s",
                (ctx.tenant_id, account_id, month_start, now),
            ) or 0)
            reads_used = int(await session.fetch_value(
                "select coalesce(sum(units), 0) from x_quota_reads where tenant_id = %s and x_account_id = %s "
                "and created_at > %s and created_at <= %s",
                (ctx.tenant_id, account_id, month_start, now),
            ) or 0)
            return XQuotaStatus(
                account_id=account_id, window=_POSTING_WINDOW, used=used,
                limit=policy.posts_per_24h, resets_at=resets_at,
                monthly_posts_used=monthly_used, monthly_posts_cap=policy.posts_per_month,
                reads_used=reads_used, reads_cap=policy.reads_per_month,
                near_limit=near_limit,
            )

        return await _db(self).transaction(ctx, work)

    async def set_quota_policy(self, ctx: Context, account_id: XAccountId, policy: XQuotaPolicy) -> None:
        """Change the account's local caps."""

        async def work(session):
            await session.execute(
                "insert into x_quota_policies (id, tenant_id, x_account_id, posts_per_24h, posts_per_month, "
                "reads_per_month, near_limit_ratio, reservation_ttl, created_at, updated_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, now(), now()) "
                "on conflict (tenant_id, x_account_id) do update set "
                "posts_per_24h = excluded.posts_per_24h, posts_per_month = excluded.posts_per_month, "
                "reads_per_month = excluded.reads_per_month, "
                "near_limit_ratio = excluded.near_limit_ratio, "
                "reservation_ttl = excluded.reservation_ttl, updated_at = now()",
                (
                    new_id(), ctx.tenant_id, account_id, policy.posts_per_24h, policy.posts_per_month,
                    policy.reads_per_month, policy.near_limit_ratio, policy.reservation_ttl,
                ),
            )

        await _db(self).transaction(ctx, work)

    async def quota_history(
        self, ctx: Context, account_id: XAccountId, page: PageRequest,
    ) -> PageOf[XQuotaEntry]:
        """Ledger lines, newest first."""

        async def work(session):
            cursor = None if page.cursor is None else datetime.fromisoformat(page.cursor)
            wanted = page.limit + 1
            rows = await session.fetch_all(
                "select id, kind, text_hash, created_at, post, publication_id, state, deleted_at "
                "from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and (%s is null or created_at < %s) "
                "order by created_at desc, id desc limit %s",
                (ctx.tenant_id, account_id, cursor, cursor, wanted),
            )
            has_next = len(rows) > page.limit
            items = rows[: page.limit]
            next_cursor = items[-1]["created_at"].isoformat() if has_next else None
            entries = tuple(
                XQuotaEntry(
                    id=row["id"], account_id=account_id,
                    kind=XPublicationKind(row["kind"]), text_hash=row["text_hash"],
                    created_at=row["created_at"], post=row["post"],
                    publication_id=row["publication_id"],
                    released=(row["state"] == "released"), deleted_at=row["deleted_at"],
                )
                for row in items
            )
            return entries, next_cursor

        entries, next_cursor = await _db(self).transaction(ctx, work)
        return PageOf(items=entries, next_cursor=next_cursor)

    async def record_read(
        self, ctx: Context, account_id: XAccountId, operation_id: str, units: int,
    ) -> None:
        """Count posts read, for plans that bill or cap reads."""

        async def work(session):
            await session.execute(
                "insert into x_quota_reads (id, tenant_id, x_account_id, operation_id, units, "
                "created_at, updated_at) values (%s, %s, %s, %s, %s, now(), now())",
                (new_id(), ctx.tenant_id, account_id, operation_id, units),
            )

        await _db(self).transaction(ctx, work)

    async def reads_since(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        """Posts read since *since*, by KazSocial's own count."""

        async def work(session):
            return int(await session.fetch_value(
                "select coalesce(sum(units), 0) from x_quota_reads where tenant_id = %s and x_account_id = %s "
                "and created_at >= %s",
                (ctx.tenant_id, account_id, since),
            ) or 0)

        return await _db(self).transaction(ctx, work)
