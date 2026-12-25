"""X's post ledger in Postgres: reserve, confirm, release, duplicates.

Uses the shared ``ready`` database of ``test_runtime_repair`` and its
organisation of ``_access_world``; each test connects a made-up X account of
its own. These tests are not run on this PC (the owner forbids it); they run
in January.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.errors import (
    ConfigError, KazSocialError, NotRecorded, QuotaExceeded, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId,
)
from kazsocial.modules.networks.x.adapters.quota_ledger import PostgresXQuotaLedger
from kazsocial.modules.networks.x.ports import (
    XPostRef, XPublicationKind, XQuotaPolicy, XQuotaReservation,
)
from test_runtime_repair import _access_world, ready, run  # noqa: F401  (the module fixture)

_POST_1 = XPostRef("1800000000000000001")
_POST_2 = XPostRef("1800000000000000002")
_ARABIC = "إِدَارَةُ المُسْتَشْفَى أَجَابَت"
_ARABIC_PLAIN = "اداره المستشفي اجابت"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture
def ledger(ready: SimpleNamespace) -> SimpleNamespace:  # noqa: F811
    """One X account of the shared organisation, and the ledger over the app role."""

    async def build() -> SimpleNamespace:
        ctx, store = await _access_world(ready)
        label = uuid4().hex[:10]
        account = await store.save_account(ctx, ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
            network=NetworkId("x.network"), external_id=f"ledger-{label}", handle="ledger",
            status=AccountStatus.CONNECTED, connected_at=_now(),
        ))
        app = new_id()

        async def work(session):
            await session.execute(
                "insert into x_apps (id, tenant_id, name) values (%s, %s, %s)",
                (app, ctx.tenant_id, f"ledger-{label}"),
            )
            await session.execute(
                "insert into x_account_details (id, tenant_id, x_app_id) values (%s, %s, %s)",
                (account, ctx.tenant_id, app),
            )

        await ready.app.transaction(ctx, work)
        return SimpleNamespace(ctx=ctx, account=account)

    made = run(build())
    made.adapter = PostgresXQuotaLedger({"database": ready.app})
    made.migrator = ready.migrator
    return made


def _reserve(ledger, text: str, at: datetime | None = None,
             kind: XPublicationKind = XPublicationKind.POST) -> XQuotaReservation:
    return run(ledger.adapter.reserve(ledger.ctx, ledger.account, kind, text, at=at or _now()))


def _confirm(ledger, reservation_id, post=_POST_1, publication_id=None) -> None:
    run(ledger.adapter.confirm(ledger.ctx, reservation_id, post, publication_id))


def _policy(ledger, **caps) -> None:
    run(ledger.adapter.set_quota_policy(ledger.ctx, ledger.account, XQuotaPolicy(**caps)))


def _used(ledger) -> int:
    return run(ledger.adapter.quota_status(ledger.ctx, ledger.account)).used


def _history(ledger, **page):
    return run(ledger.adapter.quota_history(ledger.ctx, ledger.account, PageRequest(**page)))


def test_a_reservation_lasts_as_long_as_the_policy_says(ledger) -> None:
    now = _now()
    first = _reserve(ledger, "made-up one", now)  # no policy row: the defaults
    assert first.expires_at == now + timedelta(minutes=10)
    _policy(ledger, reservation_ttl=timedelta(minutes=3))
    second = _reserve(ledger, "made-up two", now)
    assert second.expires_at == now + timedelta(minutes=3)
    assert _used(ledger) == 2


def test_the_24h_and_monthly_caps_stop_at_the_limit(ledger) -> None:
    _policy(ledger, posts_per_24h=1)
    first = _reserve(ledger, "post one")
    with pytest.raises(QuotaExceeded) as day:
        _reserve(ledger, "post two")
    assert day.value.quota == "posts_per_24h"
    run(ledger.adapter.release(ledger.ctx, first.id, "nothing was sent"))
    _confirm(ledger, _reserve(ledger, "post two").id)
    _policy(ledger, posts_per_month=1)
    with pytest.raises(QuotaExceeded) as month:
        _reserve(ledger, "post three")
    assert month.value.quota == "posts_per_month"


def test_a_caller_with_an_earlier_clock_still_counts_the_later_row(ledger) -> None:
    _policy(ledger, posts_per_24h=1)
    now = _now()
    _reserve(ledger, "first", now + timedelta(seconds=2))
    with pytest.raises(QuotaExceeded):
        _reserve(ledger, "second", now)


def test_an_overdue_reservation(ledger) -> None:
    """It stops counting, still counts as a duplicate, and may be confirmed late."""
    _policy(ledger, posts_per_24h=1)
    old = _reserve(ledger, "late words", _now() - timedelta(hours=1))
    assert _used(ledger) == 0
    assert run(ledger.adapter.count_since(ledger.ctx, ledger.account, _now() - timedelta(days=1))) == 0
    with pytest.raises(RefusedBeforeEffect) as dup:
        _reserve(ledger, "late words")
    assert dup.value.reason == "duplicate_post"
    assert run(ledger.adapter.find_duplicate(
        ledger.ctx, ledger.account, "late words", timedelta(days=1))) is not None
    _reserve(ledger, "other words")
    assert [e.released for e in _history(ledger).items] == [False, False]  # nothing was rewritten
    _confirm(ledger, old.id)
    assert _used(ledger) == 2


def test_a_reply_may_repeat_words_and_a_post_may_not(ledger) -> None:
    words = "Thank you, we will look into it"
    _reserve(ledger, words, kind=XPublicationKind.REPLY)
    _reserve(ledger, words, kind=XPublicationKind.REPLY)
    with pytest.raises(RefusedBeforeEffect):
        _reserve(ledger, words)


def test_a_post_without_words_is_no_duplicate(ledger) -> None:
    _reserve(ledger, "", kind=XPublicationKind.REPOST)
    _reserve(ledger, "", kind=XPublicationKind.REPOST)
    assert _used(ledger) == 2


@pytest.mark.parametrize(
    ("first", "again"), [("Made Up  Words", "made up words"), (_ARABIC, _ARABIC_PLAIN)],
)
def test_folded_text_is_a_duplicate(ledger, first: str, again: str) -> None:
    then = _now() - timedelta(days=3)
    _confirm(ledger, _reserve(ledger, first, then).id)
    match = run(ledger.adapter.find_duplicate(ledger.ctx, ledger.account, again, timedelta(days=7)))
    assert match is not None and match.post == _POST_1 and match.created_at == then
    assert run(ledger.adapter.find_duplicate(
        ledger.ctx, ledger.account, again, timedelta(days=1))) is None
    with pytest.raises(RefusedBeforeEffect):
        _reserve(ledger, again)


def test_confirm_repeats_and_refusals(ledger) -> None:
    publication, other = uuid4(), uuid4()
    one = _reserve(ledger, "text one")
    _confirm(ledger, one.id)
    _confirm(ledger, one.id, publication_id=publication)  # learned later: stored
    _confirm(ledger, one.id)  # without it: accepted, the stored one stays
    _confirm(ledger, one.id, publication_id=publication)
    assert _history(ledger).items[0].publication_id == publication
    with pytest.raises(NotRecorded):
        _confirm(ledger, one.id, publication_id=other)
    with pytest.raises(NotRecorded):
        _confirm(ledger, one.id, post=_POST_2)
    with pytest.raises(NotRecorded):
        _confirm(ledger, _reserve(ledger, "text two").id)  # the post of another reservation
    with pytest.raises(NotRecorded):
        _confirm(ledger, UUID(int=0))


def test_release_rules(ledger) -> None:
    sent = _reserve(ledger, "text one")
    _confirm(ledger, sent.id)
    other = _reserve(ledger, "text two")
    run(ledger.adapter.release(ledger.ctx, other.id, "never sent"))
    run(ledger.adapter.release(ledger.ctx, other.id, "never sent"))  # safe to repeat
    with pytest.raises(KazSocialError):
        run(ledger.adapter.release(ledger.ctx, sent.id, "no"))
    with pytest.raises(KazSocialError):
        run(ledger.adapter.release(ledger.ctx, UUID(int=0), "no"))
    with pytest.raises(NotRecorded):
        _confirm(ledger, other.id, post=_POST_2)
    assert _used(ledger) == 1
    _reserve(ledger, "text two")  # released words are free again


def test_a_post_found_on_x_is_counted_once(ledger) -> None:
    reservation = _reserve(ledger, "found words")

    async def twice() -> None:
        await asyncio.gather(*(
            ledger.adapter.record_external(
                ledger.ctx, ledger.account, XPublicationKind.POST, _POST_1, "found words", at=_now())
            for _ in range(2)
        ))

    run(twice())
    assert run(ledger.adapter.mark_post_deleted(ledger.ctx, ledger.account, _POST_1)) is True
    publication = uuid4()
    _confirm(ledger, reservation.id, publication_id=publication)
    _confirm(ledger, reservation.id, publication_id=publication)
    entries = _history(ledger).items
    assert [(e.id, e.post, e.publication_id) for e in entries] == [(reservation.id, _POST_1, publication)]
    assert entries[0].deleted_at is not None  # the deletion was not lost
    run(ledger.adapter.record_external(
        ledger.ctx, ledger.account, XPublicationKind.POST, _POST_1, "found words", at=_now()))
    assert _used(ledger) == 1


def test_the_database_refuses_a_second_row_for_one_post(ledger, ready) -> None:  # noqa: F811
    run(ledger.adapter.record_external(
        ledger.ctx, ledger.account, XPublicationKind.POST, _POST_1, "words", at=_now()))

    async def second(session):
        await session.execute(
            "insert into x_quota_entries (id, tenant_id, x_account_id, kind, state, post) "
            "values (%s, %s, %s, 'post', 'confirmed', %s)",
            (new_id(), ledger.ctx.tenant_id, ledger.account, _POST_1),
        )

    with pytest.raises(Exception, match="x_quota_entries_post_once_idx"):
        run(ready.app.transaction(ledger.ctx, second))


def test_a_deleted_post_still_counts(ledger) -> None:
    _confirm(ledger, _reserve(ledger, "text one").id)
    assert run(ledger.adapter.mark_post_deleted(ledger.ctx, ledger.account, _POST_1)) is True
    assert run(ledger.adapter.mark_post_deleted(ledger.ctx, ledger.account, _POST_1)) is False
    assert run(ledger.adapter.mark_post_deleted(ledger.ctx, ledger.account, _POST_2)) is False
    assert _used(ledger) == 1
    since = _now() - timedelta(hours=1)
    count = ledger.adapter.count_since
    assert run(count(ledger.ctx, ledger.account, since)) == 1
    assert run(count(ledger.ctx, ledger.account, since, frozenset({XPublicationKind.POST}))) == 1
    assert run(count(ledger.ctx, ledger.account, since, frozenset({XPublicationKind.REPLY}))) == 0


def test_two_reservations_for_the_last_place(ledger) -> None:
    _policy(ledger, posts_per_24h=1)
    now = _now()

    async def both() -> list[object]:
        return await asyncio.gather(*(
            ledger.adapter.reserve(ledger.ctx, ledger.account, XPublicationKind.POST, text, at=now)
            for text in ("first", "second")
        ), return_exceptions=True)

    results = run(both())
    assert sum(isinstance(r, XQuotaReservation) for r in results) == 1, results
    assert [r.quota for r in results if isinstance(r, QuotaExceeded)] == ["posts_per_24h"], results


def test_history_pages_lines_of_the_same_moment(ledger) -> None:
    now = _now()
    made = {_reserve(ledger, text, now).id for text in ("one", "two", "three")}
    first = _history(ledger, limit=2)
    assert len(first.items) == 2 and first.next_cursor is not None
    second = _history(ledger, cursor=first.next_cursor, limit=2)
    assert len(second.items) == 1 and second.next_cursor is None
    assert {e.id for e in (*first.items, *second.items)} == made
    with pytest.raises(RefusedBeforeEffect):
        _history(ledger, cursor="not a cursor")


def test_reads_are_counted(ledger) -> None:
    run(ledger.adapter.record_read(ledger.ctx, ledger.account, "getUsersMentions", 4))
    run(ledger.adapter.record_read(ledger.ctx, ledger.account, "getUsersMentions", 6))
    since = ledger.adapter.reads_since
    assert run(since(ledger.ctx, ledger.account, _now() - timedelta(hours=1))) == 10
    assert run(since(ledger.ctx, ledger.account, _now() + timedelta(hours=1))) == 0
    status = run(ledger.adapter.quota_status(ledger.ctx, ledger.account))
    assert status.reads_used == 10 and status.reads_cap is None


@pytest.mark.parametrize("caps", [
    {"posts_per_24h": -1}, {"near_limit_ratio": 0.0}, {"reservation_ttl": timedelta(0)},
])
def test_a_policy_outside_its_bounds_is_refused(ledger, caps) -> None:
    with pytest.raises(ConfigError):
        _policy(ledger, **caps)


def test_erasing_the_account_erases_its_ledger(ledger) -> None:
    _policy(ledger, posts_per_24h=5)
    _reserve(ledger, "gone with the account")
    run(ledger.adapter.record_read(ledger.ctx, ledger.account, "getUsersMentions", 1))
    run(ledger.migrator.execute(f"delete from conv_accounts where id = '{ledger.account}'"))
    for table in ("x_quota_entries", "x_quota_reads", "x_quota_policies"):
        left = run(ledger.migrator.fetch_text(
            f"select count(*) from {table} where x_account_id = '{ledger.account}'"))
        assert left == "0", table


def test_a_failed_read_raises() -> None:
    class _Gone:
        async def transaction(self, ctx, work):
            raise OSError("the database is gone")

    adapter = PostgresXQuotaLedger({"database": _Gone()})
    with pytest.raises(OSError):
        run(adapter.quota_status(None, uuid4()))
