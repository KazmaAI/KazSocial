"""The post ledger in Postgres: quota counting and duplicate detection.

``x_quota_ledger`` keeps one row per window with a count. This adapter keeps
one row per post -- ``x_quota_entries`` -- so that reserve, confirm, release,
duplicates and deleted posts are each a row, and a deleted post still counts.
Read counts live in ``x_quota_reads`` and an account's local caps in
``x_quota_policies``. It never talks to X.

A row counts against the caps while it is confirmed, or reserved and not yet
overdue. An overdue reservation is not rewritten: its post may have left with
an unknown outcome, so it still counts as a duplicate and may be confirmed late.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError, KazSocialError, NotRecorded, QuotaExceeded, RefusedBeforeEffect,
)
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

#: The counting windows of the caps.
_POSTING_WINDOW = timedelta(hours=24)
_MONTH = timedelta(days=30)

#: The rows that count against the caps. Its one parameter is the moment asked about.
_COUNTS = "(state = 'confirmed' or (state = 'reserved' and expires_at > %s))"

_UNKNOWN_RESERVATION = "No reservation has that id. لا يوجد حجز بهذا المعرّف."


def _digest(folded: str) -> str:
    """The digest of folded text: compared for duplicates, never stored as text."""
    return hashlib.sha256(folded.encode("utf-8")).hexdigest()


def _db(adapter: PostgresXQuotaLedger):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


async def _lock(session, ctx: Context, account_id: object) -> None:
    """One writer of an account's ledger at a time, until the transaction ends."""
    await session.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"x_quota:{ctx.tenant_id}:{account_id}",),
    )


async def _locked_entry(session, ctx: Context, reservation_id: XQuotaEntryId):
    """The entry, read again under its account's lock; None when there is none."""
    account_id = await session.fetch_value(
        "select x_account_id from x_quota_entries where tenant_id = %s and id = %s",
        (ctx.tenant_id, reservation_id),
    )
    if account_id is None:
        return None
    await _lock(session, ctx, account_id)
    return await session.fetch_one(
        "select x_account_id, state, post, publication_id from x_quota_entries "
        "where tenant_id = %s and id = %s",
        (ctx.tenant_id, reservation_id),
    )


async def _policy(session, ctx: Context, account_id: XAccountId) -> XQuotaPolicy:
    row = await session.fetch_one(
        "select posts_per_24h, posts_per_month, reads_per_month, near_limit_ratio, reservation_ttl "
        "from x_quota_policies where tenant_id = %s and x_account_id = %s",
        (ctx.tenant_id, account_id),
    )
    return XQuotaPolicy() if row is None else XQuotaPolicy(**row)


async def _used(session, ctx: Context, account_id: XAccountId, after: datetime, at: datetime) -> int:
    # No upper bound: a row written by a caller whose clock is ahead still counts.
    return int(await session.fetch_value(
        "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
        f"and {_COUNTS} and created_at > %s",
        (ctx.tenant_id, account_id, at, after),
    ) or 0)


def _position(cursor: str | None) -> tuple[datetime | None, UUID | None]:
    if cursor is None:
        return None, None
    try:
        moment, entry_id = cursor.split("|")
        return datetime.fromisoformat(moment), UUID(entry_id)
    except ValueError:
        raise RefusedBeforeEffect(
            "That page cursor is not valid. مؤشر الصفحة غير صالح.", reason="bad_cursor",
        ) from None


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
        """Hold one slot before sending.

        Raises ``QuotaExceeded`` when a cap is reached, and
        ``RefusedBeforeEffect`` (reason ``duplicate_post``) when the words were
        used in the last 30 days. That check is for posts that stand alone: a
        reply may repeat words, since staff answer many people alike, and a
        post without words has none to repeat. ``find_duplicate`` answers for
        any text, for a caller that wants to ask.

        One transaction takes the account's lock first, so two reservations at
        once can never both take the last place.
        """
        folded = fold(text)
        text_hash = _digest(folded)
        entry_id = new_id()

        async def work(session):
            await _lock(session, ctx, account_id)
            policy = await _policy(session, ctx, account_id)
            for cap, window, quota, message in (
                (policy.posts_per_24h, _POSTING_WINDOW, "posts_per_24h",
                 "The 24-hour post quota is used up. نفدت حصة النشر لأربع وعشرين ساعة."),
                (policy.posts_per_month, _MONTH, "posts_per_month",
                 "The monthly post quota is used up. نفدت حصة النشر الشهرية."),
            ):
                if cap is not None and await _used(session, ctx, account_id, at - window, at) >= cap:
                    raise QuotaExceeded(message, quota=quota)
            if folded and kind is not XPublicationKind.REPLY and await session.fetch_value(
                "select 1 from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and text_hash = %s and state <> 'released' and created_at > %s limit 1",
                (ctx.tenant_id, account_id, text_hash, at - _DUPLICATE_WINDOW),
            ):
                raise RefusedBeforeEffect(
                    "The same words were posted in the last 30 days. "
                    "نُشر الكلام نفسه خلال الثلاثين يومًا الماضية.",
                    reason="duplicate_post",
                )
            expires_at = at + policy.reservation_ttl
            await session.execute(
                "insert into x_quota_entries (id, tenant_id, x_account_id, kind, text_hash, state, "
                "reserved_at, expires_at, created_at) values (%s, %s, %s, %s, %s, 'reserved', %s, %s, %s)",
                (entry_id, ctx.tenant_id, account_id, kind.value, text_hash, at, expires_at, at),
            )
            return expires_at

        expires_at = await _db(self).transaction(ctx, work)
        return XQuotaReservation(
            id=entry_id, account_id=account_id, kind=kind, text_hash=text_hash,
            reserved_at=at, expires_at=expires_at,
        )

    async def confirm(
        self, ctx: Context, reservation_id: XQuotaEntryId, post: XPostRef,
        publication_id: XPublicationId | None = None,
    ) -> None:
        """X accepted the post: the slot is used, even when the reservation is overdue.

        Safe to repeat. A repeat without ``publication_id`` is accepted and keeps
        the stored one; one that brings it first stores it. Another post id or
        another publication id raises ``NotRecorded``: the post may be out, so
        it is never reported as refused. A post already counted as found on X
        is counted once: by this reservation from now on.
        """

        async def work(session):
            row = await _locked_entry(session, ctx, reservation_id)
            if row is None:
                raise NotRecorded(_UNKNOWN_RESERVATION)
            if row["state"] == "released":
                raise NotRecorded("A released reservation cannot be confirmed. لا يمكن تأكيد حجز أُلغي.")
            if row["state"] == "confirmed":
                stored = row["publication_id"]
                if row["post"] != post or (publication_id and stored and stored != publication_id):
                    raise NotRecorded(
                        "The reservation was confirmed with other ids. أُكِّد الحجز بمعرّفات أخرى.",
                    )
                if publication_id and not stored:
                    await session.execute(
                        "update x_quota_entries set publication_id = %s where tenant_id = %s and id = %s",
                        (publication_id, ctx.tenant_id, reservation_id),
                    )
                return
            other = await session.fetch_one(
                "select id, reserved_at, deleted_at from x_quota_entries "
                "where tenant_id = %s and x_account_id = %s and post = %s and state <> 'released'",
                (ctx.tenant_id, row["x_account_id"], post),
            )
            deleted_at = None
            if other is not None:
                if other["reserved_at"] is not None:
                    raise NotRecorded(
                        "That post belongs to another reservation. هذا المنشور يخص حجزًا آخر.",
                    )
                # Found on X before this confirmation: one post keeps one row.
                deleted_at = other["deleted_at"]
                await session.execute(
                    "delete from x_quota_entries where tenant_id = %s and id = %s",
                    (ctx.tenant_id, other["id"]),
                )
            await session.execute(
                "update x_quota_entries set state = 'confirmed', post = %s, publication_id = %s, "
                "deleted_at = %s, confirmed_at = now() where tenant_id = %s and id = %s",
                (post, publication_id, deleted_at, ctx.tenant_id, reservation_id),
            )

        await _db(self).transaction(ctx, work)

    async def release(self, ctx: Context, reservation_id: XQuotaEntryId, reason: str) -> None:
        """Nothing was sent: give the slot back. Never after an unknown outcome."""
        del reason  # nothing to store: a released row is the record that nothing was sent

        async def work(session):
            row = await _locked_entry(session, ctx, reservation_id)
            if row is None:
                raise KazSocialError(_UNKNOWN_RESERVATION)
            if row["state"] == "confirmed":
                raise KazSocialError(
                    "A confirmed reservation is never released. لا يُلغى حجز مؤكَّد أبدًا.",
                )
            if row["state"] == "reserved":
                await session.execute(
                    "update x_quota_entries set state = 'released', released_at = now() "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, reservation_id),
                )

        await _db(self).transaction(ctx, work)

    async def record_external(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, post: XPostRef, text: str,
        *, at: datetime,
    ) -> None:
        """Count a post found on X by reconciliation, which no reservation covered."""
        text_hash = _digest(fold(text))

        async def work(session):
            await _lock(session, ctx, account_id)
            if await session.fetch_value(
                "select 1 from x_quota_entries where tenant_id = %s and x_account_id = %s and post = %s "
                "and state <> 'released'",
                (ctx.tenant_id, account_id, post),
            ):
                return
            await session.execute(
                "insert into x_quota_entries (id, tenant_id, x_account_id, kind, text_hash, state, "
                "confirmed_at, post, created_at) values (%s, %s, %s, %s, %s, 'confirmed', %s, %s, %s)",
                (new_id(), ctx.tenant_id, account_id, kind.value, text_hash, at, post, at),
            )

        await _db(self).transaction(ctx, work)

    async def mark_post_deleted(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> bool:
        """Note a deletion. The post still counts against the quota."""

        async def work(session):
            await _lock(session, ctx, account_id)
            marked = await session.execute(
                "update x_quota_entries set deleted_at = now() where tenant_id = %s "
                "and x_account_id = %s and post = %s and state <> 'released' and deleted_at is null",
                (ctx.tenant_id, account_id, post),
            )
            return int(marked or 0) > 0

        return await _db(self).transaction(ctx, work)

    async def count_since(
        self, ctx: Context, account_id: XAccountId, since: datetime,
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> int:
        """Posts created since *since*, deleted ones included; overdue reservations are not."""
        wanted = [kind.value for kind in kinds] or None

        async def work(session):
            now = await session.fetch_value("select now()")
            return int(await session.fetch_value(
                "select count(*) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                f"and {_COUNTS} and created_at >= %s and (%s::text[] is null or kind = any(%s::text[]))",
                (ctx.tenant_id, account_id, now, since, wanted, wanted),
            ) or 0)

        return await _db(self).transaction(ctx, work)

    async def find_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str, window: timedelta,
    ) -> XDuplicateMatch | None:
        """An earlier post with the same folded text inside *window*; none for empty text."""
        folded = fold(text)
        if not folded:
            return None

        async def work(session):
            row = await session.fetch_one(
                "select created_at, post, publication_id from x_quota_entries "
                "where tenant_id = %s and x_account_id = %s and text_hash = %s and state <> 'released' "
                "and created_at >= now() - %s::interval order by created_at desc limit 1",
                (ctx.tenant_id, account_id, _digest(folded), window),
            )
            return None if row is None else XDuplicateMatch(account_id=account_id, **row)

        return await _db(self).transaction(ctx, work)

    async def quota_status(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        """Used, limit and reset, for the plan page and before each post."""

        async def work(session):
            policy = await _policy(session, ctx, account_id)
            now = await session.fetch_value("select now()")
            used = await _used(session, ctx, account_id, now - _POSTING_WINDOW, now)
            oldest = await session.fetch_value(
                "select min(created_at) from x_quota_entries where tenant_id = %s and x_account_id = %s "
                f"and {_COUNTS} and created_at > %s",
                (ctx.tenant_id, account_id, now, now - _POSTING_WINDOW),
            )
            reads = await session.fetch_value(
                "select coalesce(sum(units), 0) from x_quota_reads "
                "where tenant_id = %s and x_account_id = %s and created_at > %s",
                (ctx.tenant_id, account_id, now - _MONTH),
            )
            limit = policy.posts_per_24h
            return XQuotaStatus(
                account_id=account_id, window=_POSTING_WINDOW, used=used, limit=limit,
                resets_at=None if limit is None or oldest is None else oldest + _POSTING_WINDOW,
                monthly_posts_used=await _used(session, ctx, account_id, now - _MONTH, now),
                monthly_posts_cap=policy.posts_per_month,
                reads_used=int(reads or 0), reads_cap=policy.reads_per_month,
                near_limit=limit is not None and used >= limit * policy.near_limit_ratio,
            )

        return await _db(self).transaction(ctx, work)

    async def set_quota_policy(self, ctx: Context, account_id: XAccountId, policy: XQuotaPolicy) -> None:
        """Change the account's local caps."""
        caps = (policy.posts_per_24h, policy.posts_per_month, policy.reads_per_month)
        if (any(cap is not None and cap < 0 for cap in caps)
                or not 0 < policy.near_limit_ratio <= 1 or policy.reservation_ttl <= timedelta(0)):
            raise ConfigError("The quota policy is out of bounds. سياسة الحصة خارج الحدود.")

        async def work(session):
            await session.execute(
                "insert into x_quota_policies (id, tenant_id, x_account_id, posts_per_24h, "
                "posts_per_month, reads_per_month, near_limit_ratio, reservation_ttl) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, x_account_id) do update set "
                "posts_per_24h = excluded.posts_per_24h, posts_per_month = excluded.posts_per_month, "
                "reads_per_month = excluded.reads_per_month, "
                "near_limit_ratio = excluded.near_limit_ratio, "
                "reservation_ttl = excluded.reservation_ttl",
                (new_id(), ctx.tenant_id, account_id, *caps, policy.near_limit_ratio, policy.reservation_ttl),
            )

        await _db(self).transaction(ctx, work)

    async def quota_history(
        self, ctx: Context, account_id: XAccountId, page: PageRequest,
    ) -> PageOf[XQuotaEntry]:
        """Ledger lines, newest first."""
        moment, last_id = _position(page.cursor)
        limit = max(1, page.limit)

        async def work(session):
            return await session.fetch_all(
                "select id, kind, text_hash, created_at, post, publication_id, state, deleted_at "
                "from x_quota_entries where tenant_id = %s and x_account_id = %s "
                "and (%s::timestamptz is null or (created_at, id) < (%s::timestamptz, %s::uuid)) "
                "order by created_at desc, id desc limit %s",
                (ctx.tenant_id, account_id, moment, moment, last_id, limit + 1),
            )

        rows = await _db(self).transaction(ctx, work)
        items = tuple(
            XQuotaEntry(
                id=row["id"], account_id=account_id, kind=XPublicationKind(row["kind"]),
                text_hash=row["text_hash"], created_at=row["created_at"], post=row["post"],
                publication_id=row["publication_id"], released=row["state"] == "released",
                deleted_at=row["deleted_at"],
            )
            for row in rows[:limit]
        )
        next_cursor = (
            f"{items[-1].created_at.isoformat()}|{items[-1].id}" if len(rows) > limit else None
        )
        return PageOf(items=items, next_cursor=next_cursor)

    async def record_read(
        self, ctx: Context, account_id: XAccountId, operation_id: str, units: int,
    ) -> None:
        """Count posts read, for plans that bill or cap reads."""

        async def work(session):
            await session.execute(
                "insert into x_quota_reads (id, tenant_id, x_account_id, operation_id, units) "
                "values (%s, %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, account_id, operation_id, units),
            )

        await _db(self).transaction(ctx, work)

    async def reads_since(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        """Posts read since *since*, by KazSocial's own count."""

        async def work(session):
            return int(await session.fetch_value(
                "select coalesce(sum(units), 0) from x_quota_reads "
                "where tenant_id = %s and x_account_id = %s and created_at >= %s",
                (ctx.tenant_id, account_id, since),
            ) or 0)

        return await _db(self).transaction(ctx, work)
