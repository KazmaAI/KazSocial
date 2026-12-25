"""Round nine: a connection whose consent was withdrawn is closed for good and erased.

Connecting the platform account again makes a new account. Each test states the
failure it guards against.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_gaps_receive as gaps
import test_inbound_events as inbound
import test_private_approval as private
import test_round7_inlet as inlet
import test_round8_consent as consent
import test_round8_send as send
import test_runtime_repair as repair
from kazsocial.kernel.errors import ConfigError, NotRecorded, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccountId,
    EventEffect,
    FetchResult,
    PlatformEvent,
    Publication,
    PublicationState,
    ReceivedInteraction,
    ReplyWindow,
    require_open,
)
from kazsocial.modules.flows.services.loop import _delivery_key
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _one(ready, sql: str) -> str:  # noqa: F811
    return await consent._sql(ready, sql)


async def _status(ready, account) -> str:  # noqa: F811
    return await _one(ready, (
        "select status || ':' || (withdrawn_at is not null)::text "
        f"from conv_accounts where id = '{account}'"))


async def _copy(world):
    return await world.store.get_account(world.ctx, world.account.id)


async def _close(world, copy) -> None:
    await world.store.require_sign_in(world.ctx, copy.id, copy.connected_at, withdrawn=True)


def _anew(copy):
    """The same platform account, connected again."""
    return replace(
        copy, id=ConnectedAccountId(new_id()), status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc))


async def _again(world, copy):
    saved = await world.store.save_account(world.ctx, _anew(copy))
    return await world.store.get_account(world.ctx, saved)


async def _tags(ready, account, person: str) -> str:  # noqa: F811
    return await _one(ready, (
        "select coalesce(string_agg(array_to_string(tags, '+'), ','), '') from conv_people "
        f"where account_id = '{account}' and external_user_id = '{person}'"))


async def _named(ready, account) -> str:  # noqa: F811
    return await _one(ready, (
        "select count(*)::text from conv_people "
        f"where account_id = '{account}' and (handle <> '' or display_name <> '')"))


async def _waits(ready, task, what: str) -> None:  # noqa: F811
    """Until *task*'s statement is seen waiting for a database lock.

    It looks over a connection of its own: the statement it looks for may hold
    the administrator connection's lock until it ends.
    """
    import psycopg

    async with asyncio.timeout(60):
        async with await psycopg.AsyncConnection.connect(
                ready.vault._values[repair._REF], autocommit=True) as watcher:
            while True:
                found = await (await watcher.execute(
                    "select count(*) from pg_stat_activity "
                    "where datname = current_database() and wait_event_type = 'Lock' "
                    "and query like %s", (f"%{what}%",))).fetchone()
                if found[0]:
                    return
                assert not task.done(), "it ended and never waited"
                await asyncio.sleep(0.05)


def _break_erasing(monkeypatch):
    """The erasing of people fails until ``undo`` is called."""
    from kazsocial.modules.conversations.adapters import store_sql

    async def broken(session, ctx, account_id, events):
        del session, ctx, account_id, events
        raise ConnectionError("no answer")

    monkeypatch.setattr(store_sql, "_delete_people", broken)


# -- what a send hears is stored with its note --------------------------------


async def _withdrawing(ready, label: str):  # noqa: F811
    world = await consent._asking(ready, "public-reply", label)

    async def reply(ctx, permit, account_id, in_reply_to, content):
        del ctx, permit, account_id, in_reply_to, content
        raise consent._withdrawn()

    world.sender.reply = reply
    return world


def test_a_withdrawal_at_a_send_survives_a_stop_at_the_journal(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _withdrawing(ready, "r9-journal")

        async def dies(*args, **kwargs):
            raise RuntimeError("the worker stopped")

        world.flows._effects._journal.refuse = dies
        with pytest.raises(Exception):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _note(ready, world.account_id) == "withdrawn:false"
        await world.flows._conversations.erase_due(world.ctx)
        assert await _status(ready, world.account_id) == "disconnected:true"
        assert await consent._left(ready, world, world.account_id) == ("0", "0", "0")

    run(body())


async def _note(ready, account) -> str:  # noqa: F811
    """What is noted of *account*: what was said, and whether it is applied."""
    return await _one(ready, (
        "select coalesce(string_agg(said || ':' || (applied_at is not null)::text, ','), '') "
        f"from conv_platform_notes where account_id = '{account}'"))


async def _revoked(ready, world, interaction_id) -> str:  # noqa: F811
    return await _one(ready, (
        f"select kazsocial_dispatch_revoked('{world.ctx.tenant_id}', '{interaction_id}', "
        "null, '{}')"))


async def _cannot_close(session, ctx, account_id):
    del session, ctx, account_id
    raise ConnectionError("no answer")


def test_a_withdrawal_is_noted_first_and_stops_before_it_is_applied(
    ready, monkeypatch,  # noqa: F811
) -> None:
    """The closing fails. The note stands, stops, and the scheduled work applies it."""
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await _withdrawing(ready, "r9-noted")
        with monkeypatch.context() as broken:
            broken.setattr(store_sql, "_close", _cannot_close)
            try:
                await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
            except Exception:
                pass
            assert await _note(ready, world.account_id) == "withdrawn:false"
            assert await _status(ready, world.account_id) == "connected:false"
            assert await _revoked(ready, world, world.interaction.id) == "closed"
        await world.flows._conversations.erase_due(world.ctx)
        assert await _note(ready, world.account_id) == "withdrawn:true"
        assert await _status(ready, world.account_id) == "disconnected:true"

    run(body())


def test_a_send_whose_note_cannot_be_written_is_left_started(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _withdrawing(ready, "r9-no-note")

        async def down(*args, **kwargs):
            raise ConnectionError("no answer")

        world.flows._conversations.note_platform_said = down
        with pytest.raises(NotRecorded):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _one(ready, (
            "select string_agg(status, ',') from effect_journal "
            f"where tenant_id = '{world.ctx.tenant_id}' and target = '{world.account_id}'"
        )) == "running"

    run(body())


def test_a_noted_account_takes_no_new_message(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await world.store.note_platform_said(world.ctx, copy.id)
        await world.store.note_platform_said(world.ctx, copy.id)
        assert await _note(ready, copy.id) == "withdrawn:false"
        with pytest.raises(PolicyRefused):
            await inbound._deliver(world, gaps._said("late", "words", private=False))

    run(body())


def test_connecting_again_applies_a_withdrawal_still_noted(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await world.store.note_platform_said(world.ctx, copy.id)
        fresh = await _again(world, copy)
        assert fresh.id != copy.id
        assert await _status(ready, copy.id) == "disconnected:true"
        assert await _note(ready, copy.id) == "withdrawn:true"

    run(body())


def test_a_gone_note_stops_the_copy_of_every_connection(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        first = await _copy(world)
        old = await _interaction_id(ready, first.id, "m1")
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("m1", private=False))
        new = await _interaction_id(ready, world.account.id, "m1")
        await world.store.note_platform_said(world.ctx, first.id, old)
        assert await _revoked(ready, world, new) == "deleted"
        await world.store.apply_platform_notes(world.ctx)
        assert await _one(ready, (
            "select count(*)::text from conv_platform_notes "
            f"where interaction_id = '{old}' and applied_at is not null")) == "1"
        assert await _one(ready, (
            "select (deleted_on_network_at is not null and text = '')::text "
            f"from conv_interactions where id = '{new}'")) == "true"

    run(body())


def test_a_note_that_waits_for_a_lock_does_not_starve_the_others(ready) -> None:  # noqa: F811
    async def body() -> None:
        import psycopg

        world = await consent._filled(ready)
        first = await _copy(world)
        second = await world.store.save_account(
            world.ctx, replace(_anew(first), external_id=f"another-{first.id}"))
        await world.store.note_platform_said(world.ctx, first.id)
        await world.store.note_platform_said(world.ctx, second)
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        try:
            await holder.execute(
                "select set_config('kazsocial.tenant_id', %s, true)",
                (str(world.ctx.tenant_id),))
            await holder.execute(
                "select 1 from conv_accounts where id = %s for update", (first.id,))
            await asyncio.wait_for(world.store.apply_platform_notes(world.ctx), 60)
            assert await _status(ready, second) == "disconnected:true"
        finally:
            await holder.close()
        await world.store.apply_platform_notes(world.ctx)
        assert await _status(ready, first.id) == "disconnected:true"

    run(body())


# -- a closed row refuses at once, and never opens ----------------------------


def test_a_closed_account_takes_nothing_before_it_is_erased(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        with monkeypatch.context() as broken:
            _break_erasing(broken)
            await _close(world, copy)
        await inbound._deliver(
            world, gaps._said("late", "new words", person="p9", private=False))
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{copy.id}' and external_id = 'late'")) == "0"
        with pytest.raises(Exception, match="closed for good"):
            await ready.migrator.execute(
                "insert into conv_publications (id, tenant_id, account_id, action, state, "
                f"created_at) values ('{new_id()}', '{world.ctx.tenant_id}', '{copy.id}', "
                "'conversations.reply', 'pending', now())")

    run(body())


def test_a_reply_to_a_closed_accounts_message_is_not_sent(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._asking(ready, "public-reply", "r9-closed-send")
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        async def nothing(adapter, ctx, account_id, budget=None):
            del adapter, ctx, account_id, budget
            raise ConnectionError("no answer")

        with monkeypatch.context() as broken:
            broken.setattr(store_sql, "_finish_erasing", nothing)
            await store.require_sign_in(
                world.ctx, account.id, account.connected_at, withdrawn=True)
        # The message itself is as it was: only the closed row refuses.
        assert await _one(ready, (
            "select (deleted_on_network_at is null and text <> '')::text "
            f"from conv_interactions where id = '{world.interaction.id}'")) == "true"
        with pytest.raises(PolicyRefused):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []

    run(body())


@pytest.mark.parametrize("change", [
    "status = 'connected', withdrawn_at = null",
    "status = 'needs_reauth'",
    "withdrawn_at = clock_timestamp()",
    "external_id = 'another'",
])
def test_a_closed_row_never_changes_back(ready, change) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await _close(world, copy)
        with pytest.raises(Exception, match="closed for good"):
            await ready.migrator.execute(
                f"update conv_accounts set {change} where id = '{copy.id}'")
        assert await _status(ready, copy.id) == "disconnected:true"

    run(body())


def test_a_save_of_a_closed_row_saves_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await _close(world, copy)
        stale = replace(copy, connected_at=datetime.now(timezone.utc), handle="renamed")
        with pytest.raises(PolicyRefused):
            await world.store.save_account(world.ctx, stale)
        new = await _again(world, copy)
        # Also once the platform account is connected again.
        with pytest.raises(PolicyRefused):
            await world.store.save_account(world.ctx, stale)
        assert (await world.store.get_account(world.ctx, new.id)).handle == copy.handle
        assert await _status(ready, copy.id) == "disconnected:true"

    run(body())


@pytest.mark.parametrize("first", ["renewal", "closing"])
def test_a_withdrawal_ends_the_row_whatever_sign_in_it_was_reported_for(
    ready, first,  # noqa: F811
) -> None:
    """A renewal at the same time does not discard it, in either order."""

    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        copy = await _copy(world)
        held, release = asyncio.Event(), asyncio.Event()

        async def holding(session):
            await session.execute(
                "select 1 from conv_accounts where id = %s for share", (copy.id,))
            held.set()
            await release.wait()

        def renew():
            return world.store.save_account(
                world.ctx, replace(copy, connected_at=datetime.now(timezone.utc)))

        intake = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, holding))
        await asyncio.wait_for(held.wait(), 60)
        starts = {"renewal": renew, "closing": lambda: _close(world, copy)}
        one = asyncio.create_task(starts.pop(first)())
        await _waits(ready, one, "for no key update")
        ((name, start),) = starts.items()
        two = asyncio.create_task(start())
        await _waits(ready, two, "select kazsocial_hold_platform")
        release.set()
        await asyncio.wait_for(intake, 90)
        await asyncio.wait({one, two}, timeout=90)
        assert one.done() and two.done()
        closing = one if first == "closing" else two
        renewing = two if first == "closing" else one
        assert closing.exception() is None
        if first == "closing":
            assert isinstance(renewing.exception(), PolicyRefused)
        else:
            assert renewing.exception() is None
        assert await _status(ready, copy.id) == "disconnected:true"
        await world.store.erase_due(world.ctx)
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


# -- connecting again ---------------------------------------------------------


def test_a_connection_made_while_the_old_one_is_closing_still_knows_of_it(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        copy = await _copy(world)
        closed, release = asyncio.Event(), asyncio.Event()

        async def closing(session):
            await store_sql._close(session, world.ctx, copy.id)
            closed.set()
            await release.wait()

        first = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, closing))
        await asyncio.wait_for(closed.wait(), 60)
        second = asyncio.create_task(world.store.save_account(world.ctx, _anew(copy)))
        await _waits(ready, second, "insert into conv_accounts")
        release.set()
        await asyncio.wait_for(first, 90)
        new = await asyncio.wait_for(second, 90)
        assert new != copy.id
        assert await _one(ready, (
            f"select first_connection_id::text from conv_accounts where id = '{new}'")
        ) == str(copy.id)
        assert await _tags(ready, new, "p2") == "never_reply"

    run(body())


def test_connecting_again_makes_a_new_account_with_the_requests_to_stop_only(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await _close(world, copy)
        new = await _again(world, copy)
        assert new.id != copy.id and new.status is AccountStatus.CONNECTED
        assert new.first_connection_id == copy.id
        assert await _one(ready, (
            "select coalesce(string_agg(external_user_id || ':' || handle || display_name "
            "|| ':' || array_to_string(tags, '+'), ','), '') from conv_people "
            f"where account_id = '{new.id}'")) == "p2::never_reply"
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{new.id}'")) == "0"
        assert await consent._left(ready, world, copy.id) == ("0", "0", "0")
        # A second time: the first connection is still the one they share.
        await world.store.require_sign_in(
            world.ctx, new.id, new.connected_at, withdrawn=True)
        third = await _again(world, new)
        assert third.first_connection_id == copy.id
        assert await _tags(ready, third.id, "p2") == "never_reply"

    run(body())


def test_a_stop_that_reaches_the_closed_row_later_follows_to_the_new_one(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await _close(world, copy)
        new = await _again(world, copy)
        await world.store.honour_reports(
            world.ctx, copy.id, (gaps._said("halt", "stop", person="p7"),))
        assert await _tags(ready, new.id, "p7") == "never_reply"
        assert await _named(ready, new.id) == "0"
        assert await _named(ready, copy.id) == "0"

    run(body())


def test_a_poll_that_outlives_its_connection_stores_nothing_on_either_row(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        found = {}

        async def fetch_new(ctx, account_id, cursor):
            del ctx, account_id, cursor
            await _close(world, copy)
            found["new"] = await _again(world, copy)
            return FetchResult(interactions=world.adapter.named((
                gaps._said("old", "old words", person="p7", private=False),
                gaps._said("halt", "stop", person="p8"),
            )), cursor="next")

        world.adapter.fetch_new = fetch_new
        world.host._registry.mode = "polling"
        await world.host.poll(world.ctx, copy.id)
        new = found["new"].id
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where external_id = 'old' and account_id in ('{copy.id}', '{new}')")) == "0"
        assert await _named(ready, copy.id) == "0"
        assert await _named(ready, new) == "0"
        assert await _tags(ready, new, "p8") == "never_reply"

    run(body())


def test_a_renewal_keeps_the_row_and_drops_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        # The sign-in runs out, and the person signs in again.
        await world.store.require_sign_in(world.ctx, copy.id, copy.connected_at)
        assert await _status(ready, copy.id) == "needs_reauth:false"
        await world.store.save_account(
            world.ctx, replace(copy, connected_at=datetime.now(timezone.utc)))
        assert await _status(ready, copy.id) == "connected:false"
        assert await consent._left(ready, world) != ("0", "0", "0")
        copy = await _copy(world)

        async def fetch_new(ctx, account_id, cursor):
            del account_id, cursor
            saved = await world.store.save_account(
                ctx, replace(copy, connected_at=datetime.now(timezone.utc)))
            assert saved == copy.id
            return FetchResult(interactions=world.adapter.named((
                gaps._said("kept", "kept words", person="p7", private=False),
            )), cursor="next")

        world.adapter.fetch_new = fetch_new
        world.host._registry.mode = "polling"
        await world.host.poll(world.ctx, copy.id)
        assert await _one(ready, (
            "select coalesce(string_agg(text, ','), '') from conv_interactions "
            f"where account_id = '{copy.id}' and external_id = 'kept'")) == "kept words"

    run(body())


def test_a_copy_of_an_older_sign_in_loosens_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await ready.migrator.execute(
            f"update conv_accounts set reply_window = 'none' where id = '{copy.id}'")
        stale = await _copy(world)
        fresh = replace(stale, connected_at=datetime.now(timezone.utc), handle="now")
        await ready.migrator.execute(
            f"update conv_accounts set reply_window = 'timed' where id = '{copy.id}'")
        await world.store.save_account(world.ctx, fresh)
        await world.store.save_account(
            world.ctx, replace(stale, status=AccountStatus.NEEDS_REAUTH))
        assert await _one(ready, (
            "select reply_window || ':' || handle || ':' || status from conv_accounts "
            f"where id = '{copy.id}'")) == "timed:now:connected"

    run(body())


# -- one platform message, one answer -----------------------------------------


def test_a_message_answered_before_gets_no_work_and_no_second_answer(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        key = hashlib.sha256(f"{copy.id}:m1".encode()).hexdigest()
        # The application and the database name one message alike.
        answered = await world.store.interaction_by_external_id(world.ctx, copy.id, "m1")
        assert _delivery_key(answered, copy) == key == await _one(ready, (
            f"select kazsocial_answer_key('{world.ctx.tenant_id}', '{answered.id}')"))
        slot = (
            "insert into flow_answers (id, tenant_id, account_id, post_key, effect_id) "
            f"values ('{{}}', '{world.ctx.tenant_id}', '{{}}', '{key}', {{}})")
        # The answer went out: a reservation with nothing behind it is let go.
        effect = new_id()
        await ready.migrator.execute(
            "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
            "request_digest, status, started_at) values "
            f"('{effect}', '{world.ctx.tenant_id}', 'conversations.reply', '{copy.id}', "
            f"'conversations.reply:{new_id()}:{new_id()}:1', 'd', 'done', now())")
        await ready.migrator.execute(slot.format(new_id(), copy.id, f"'{effect}'"))
        await _close(world, copy)
        world.account = await _again(world, copy)
        await inbound._deliver(
            world, gaps._said("m1", private=False),
            gaps._said("m5", person="p6", private=False))
        work = (
            "select w.status from conv_intake_work w join conv_interactions i "
            "on i.id = w.interaction_id "
            f"where i.account_id = '{world.account.id}' and i.external_id = ")
        assert await _one(ready, work + "'m1'") == "cancelled"
        assert await _one(ready, work + "'m5'") == "pending"
        with pytest.raises(Exception, match="flow_answers_message_idx"):
            await ready.migrator.execute(slot.format(new_id(), world.account.id, "null"))

    run(body())


# -- an erasure keeps what it did, and goes on --------------------------------


def test_one_that_cannot_be_erased_does_not_keep_the_others(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        plain = store_sql._delete_people

        async def not_p1(session, ctx, account_id, events):
            if str(events[0].external_user_id) == "p1":
                raise ConnectionError("no answer")
            await plain(session, ctx, account_id, events)

        with monkeypatch.context() as broken:
            broken.setattr(store_sql, "_delete_people", not_p1)
            with pytest.raises(ConnectionError):
                await world.host.erase_account(world.ctx, world.account.id)
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{world.account.id}' and text <> ''")) == "0"
        assert await _one(ready, (
            "select (erase_due_at is not null)::text from conv_accounts "
            f"where id = '{world.account.id}'")) == "true"
        await world.host.erase_due(world.ctx)
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


def test_a_manual_erasure_keeps_what_arrived_after_it_began(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("m9", "newer words", private=False))
        # Stored after the moment the erasure will take as its end.
        await ready.migrator.execute(
            "update conv_interactions set created_at = now() + interval '1 hour' "
            f"where account_id = '{world.account.id}' and external_id = 'm9'")
        await world.host.erase_account(world.ctx, world.account.id)
        assert await _one(ready, (
            "select coalesce(string_agg(external_id || ':' || text, ',' order by external_id), '') "
            "from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id in ('m1', 'm9')")
        ) == "m1:,m9:newer words"

    run(body())


_UNMARKED = (
    "select count(*)::text from conv_interactions i where i.account_id = '{0}' "
    "and not exists (select 1 from conv_network_deletions d where d.tenant_id = i.tenant_id "
    "and d.account_id = i.account_id and d.external_id = i.external_id "
    "and d.subject = 'content' and d.kind = 'deleted')")


@pytest.mark.parametrize("earlier", [False, True], ids=["account", "person-first"])
def test_erasing_an_account_leaves_a_content_tombstone_for_every_message(
    ready, earlier,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        if earlier:
            await world.host.erase_person(world.ctx, world.account.id, "p1")
        await world.host.erase_account(world.ctx, world.account.id)
        assert await _one(ready, _UNMARKED.format(world.account.id)) == "0"
        assert await world.host.erase_account(world.ctx, world.account.id) == 0

    run(body())


@pytest.mark.parametrize("person", ["gone:42", ""], ids=["looks-retired", "empty"])
def test_an_id_of_any_shape_does_not_keep_a_name(ready, person) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("g1", person=person, private=False))
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'g1'")) == "1"
        await world.host.erase_account(world.ctx, world.account.id)
        assert await consent._left(ready, world) == ("0", "0", "0")
        assert await world.host.erase_account(world.ctx, world.account.id) == 0

    run(body())


def test_a_stored_id_longer_than_intake_writes_is_erased(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await ready.migrator.execute(
            "update conv_people set external_user_id = ("
            "select string_agg(md5(n::text), '') from generate_series(1, 50) n) "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'")
        await asyncio.wait_for(
            world.host.erase_account(world.ctx, world.account.id), 60)
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


def test_an_erasure_that_makes_no_progress_ends_with_an_error(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)

        async def nothing(session, ctx, account_id, events):
            del session, ctx, account_id, events

        monkeypatch.setattr(store_sql, "_delete_people", nothing)
        with pytest.raises(ConfigError):
            await asyncio.wait_for(
                world.host.erase_account(world.ctx, world.account.id), 60)

    run(body())


def test_two_people_that_hang_do_not_take_every_scheduled_turn(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("m3", person="p3", private=False))
        copy = await _copy(world)

        async def stopped(adapter, ctx, account_id, budget=None):
            del adapter, ctx, account_id, budget
            raise ConnectionError("cut")

        with monkeypatch.context() as broken:
            broken.setattr(store_sql, "_finish_erasing", stopped)
            await _close(world, copy)
        plain = store_sql._delete_people

        async def hangs(session, ctx, account_id, events):
            if str(events[0].external_user_id) in ("p1", "p2"):
                await asyncio.sleep(3600)
            await plain(session, ctx, account_id, events)

        monkeypatch.setattr(store_sql, "_delete_people", hangs)
        monkeypatch.setattr(store_sql, "_ERASE_ITEM_S", 3.0)
        monkeypatch.setattr(store_sql, "_ERASE_TURN_S", 4.0)
        for _ in range(4):
            try:
                await asyncio.wait_for(world.store.erase_due(world.ctx), 120)
            except TimeoutError:
                pass
        assert await _one(ready, (
            "select handle || display_name from conv_people "
            f"where account_id = '{copy.id}' and external_user_id = 'p3'")) == ""
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{copy.id}' and text <> ''")) == "0"

    run(body())


# -- names, stops and authors -------------------------------------------------


@pytest.mark.parametrize("how", ["closed", "disconnected"])
def test_a_delivery_to_an_account_that_is_off_keeps_identifiers_only(
    ready, how,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        if how == "closed":
            await _close(world, copy)
        else:
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{copy.id}'")
        await world.store.honour_reports(
            world.ctx, copy.id, (gaps._said("halt", "stop", person="p7"),))
        assert await _tags(ready, copy.id, "p7") == "never_reply"
        assert await _one(ready, (
            "select handle || display_name from conv_people "
            f"where account_id = '{copy.id}' and external_user_id = 'p7'")) == ""
        await ready.migrator.execute(
            "insert into conv_delivery_reports (id, tenant_id, account_id, external_id, reason) "
            f"values ('{new_id()}', '{world.ctx.tenant_id}', '{copy.id}', 'x1', 'Ann blocked')")
        assert await _one(ready, (
            "select reason from conv_delivery_reports "
            f"where account_id = '{copy.id}' and external_id = 'x1'")) == ""

    run(body())


def test_a_request_to_stop_with_no_author_is_not_answered(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("s1", "stop", person=""))
        assert await _one(ready, (
            "select w.status from conv_intake_work w join conv_interactions i "
            "on i.id = w.interaction_id "
            f"where i.account_id = '{world.account.id}' and i.external_id = 's1'")) == "cancelled"
        assert await _one(ready, (
            "select count(*)::text from conv_people "
            f"where account_id = '{world.account.id}' and external_user_id = ''")) == "0"

    run(body())


def test_a_message_with_no_author_takes_no_new_words_from_a_named_one(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("g1", person="", private=False))
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        await inbound._deliver(world, replace(
            gaps._said("g1", "another's words", person="p9", private=False),
            edited_at=later))
        assert await _one(ready, (
            "select text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'g1'")) == ""

    run(body())


def test_a_stop_is_not_lost_to_a_person_coming_back_at_that_moment(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        await world.host.erase_person(world.ctx, world.account.id, "p1")
        looked, release = asyncio.Event(), asyncio.Event()
        plain = store_sql._record_opt_outs

        async def slow(session, ctx, account_id, reports, private_kinds, author, person_of):
            async def found(report):
                person = await person_of(report)
                if not looked.is_set():
                    looked.set()
                    await release.wait()
                return person

            return await plain(
                session, ctx, account_id, reports, private_kinds, author, found)

        monkeypatch.setattr(store_sql, "_record_opt_outs", slow)
        stopping = asyncio.create_task(world.store.honour_reports(
            world.ctx, world.account.id, (gaps._said("halt", "stop"),)))
        await asyncio.wait_for(looked.wait(), 60)
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        coming = asyncio.create_task(inbound._deliver(
            world, gaps._said("back", "hello again", at=later, private=False)))
        await _waits(ready, coming, "kazsocial_hold_ids")
        release.set()
        await asyncio.wait_for(asyncio.gather(stopping, coming), 90)
        assert "never_reply" in await _tags(ready, world.account.id, "p1")
        assert await _one(ready, (
            "select count(*)::text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'back'")) == "1"

    run(body())


# -- a message the platform says is gone --------------------------------------


@pytest.mark.parametrize("words", ["same", "changed"])
def test_a_gone_message_is_closed_with_the_note(ready, words) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await send._gone_world(ready, f"r9-gone-{words}")
        stored = await world.store.get_interaction(world.ctx, world.interaction.id)

        async def dies(*args, **kwargs):
            raise RuntimeError("the worker stopped")

        world.flows._effects._journal.finish = dies
        with pytest.raises(RuntimeError):
            await send.repair._route_automatic(world)
        await world.store.erase_due(world.ctx)
        assert await inlet._interaction(world) == "|true"
        edited = replace(
            stored, id=new_id(), edited_at=datetime.now(timezone.utc) + timedelta(minutes=1),
            text="other words" if words == "changed" else stored.text)

        async def take_the_edit(session):
            await store_sql._apply_edit(session, world.ctx, edited, False, None, None)

        await store_sql._db(world.store).transaction(world.ctx, take_the_edit)
        assert await inlet._interaction(world) == "|true"

    run(body())


def test_a_gone_answer_whose_publication_is_not_updated_is_still_kept(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await send._gone_world(ready, "r9-gone-unstored")
        store = world.flows._conversations
        real = store.set_publication_state

        async def once(*args, **kwargs):
            store.set_publication_state = real
            raise ConnectionError("no answer")

        store.set_publication_state = once
        await send.repair._route_automatic(world)
        assert await _one(ready, (
            "select coalesce(string_agg(status, ','), '') from effect_journal where id in "
            "(select effect_id from conv_publications "
            f"where account_id = '{world.account_id}')")) == "refused"
        assert await inlet._interaction(world) == "|true"

    run(body())


# -- facts of the platform account --------------------------------------------


async def _reconnected(world):
    """Close the world's account and connect the platform account again."""
    copy = await _copy(world)
    await _close(world, copy)
    world.account = await _again(world, copy)
    return copy


def _reply(external: str, parent: str, person: str = "p7"):
    return ReceivedInteraction(
        network=gaps._said("x").network, external_account_id="acct",
        kind="conversations.public_reply", external_id=external, external_user_id=person,
        occurred_at=datetime.now(timezone.utc), visibility=gaps._said("x", private=False).visibility,
        text="stop", in_reply_to_external_id=parent)


async def _published(ready, world, account, external: str) -> str:  # noqa: F811
    publication = new_id()
    await ready.migrator.execute(
        "insert into conv_publications (id, tenant_id, account_id, action, state, external_id) "
        f"values ('{publication}', '{world.ctx.tenant_id}', '{account}', "
        f"'conversations.reply', 'published', '{external}')")
    return publication


def test_a_stop_that_answers_an_earlier_connections_post_is_honoured(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await _published(ready, world, world.account.id, "ours-1")
        await _reconnected(world)
        await inbound._deliver(world, _reply("r1", "ours-1"))
        assert await _tags(ready, world.account.id, "p7") == "never_reply"

    run(body())


def test_a_late_failure_reaches_an_earlier_connections_post(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        publication = await _published(ready, world, world.account.id, "ours-2")
        await _reconnected(world)
        await ready.migrator.execute(
            "insert into conv_delivery_reports (id, tenant_id, account_id, external_id, reason) "
            f"values ('{new_id()}', '{world.ctx.tenant_id}', '{world.account.id}', "
            "'ours-2', 'undeliverable')")
        assert await _one(ready, (
            f"select state from conv_publications where id = '{publication}'")) == "failed"

    run(body())


def _texts(account) -> str:
    return (
        "select coalesce(string_agg(external_id || ':' || text, ',' order by external_id), '') "
        f"from conv_interactions where account_id = '{account}' and external_id in ('m1', 'm2')")


@pytest.mark.parametrize("when", ["before-replay", "after-replay"])
def test_what_the_platform_deleted_stays_deleted_on_a_new_connection(
    ready, when,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        first = world.account.id
        if when == "before-replay":
            await world.store.mark_content_deleted(
                world.ctx, first, "m1", datetime.now(timezone.utc))
        await _reconnected(world)
        await inbound._deliver(
            world, gaps._said("m1", "again", private=False),
            gaps._said("m2", "again", person="p2", private=False))
        if when == "after-replay":
            await world.store.mark_content_deleted(
                world.ctx, first, "m1", datetime.now(timezone.utc))
        # The erasing of the first connection is not a deletion of the platform's.
        assert await _one(ready, _texts(world.account.id)) == "m1:,m2:again"

    run(body())


def test_a_person_the_platform_deleted_stays_deleted_on_a_new_connection(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        await world.host.erase_person(world.ctx, world.account.id, "p1")
        await _reconnected(world)
        assert await _one(ready, (
            "select count(*)::text from conv_network_deletions "
            f"where account_id = '{world.account.id}' and subject = 'person' "
            "and external_id = 'p1'")) == "1"
        assert await _one(ready, (
            "select count(*)::text from conv_network_deletions "
            f"where account_id = '{world.account.id}' and external_id = 'p2'")) == "0"

    run(body())


async def _attempt(ready, world, account, interaction) -> str:  # noqa: F811
    """A send of *account* that left and was not heard of again."""
    effect = new_id()
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, started_at) values "
        f"('{effect}', '{world.ctx.tenant_id}', 'conversations.reply', '{account}', "
        f"'conversations.reply:{interaction}:{new_id()}:1', 'd', 'unknown', now())")
    return effect


async def _interaction_id(ready, account, external: str) -> str:  # noqa: F811
    return await _one(ready, (
        "select id::text from conv_interactions "
        f"where account_id = '{account}' and external_id = '{external}'"))


def test_no_reply_is_claimed_while_an_earlier_connections_attempt_may_land(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        first = world.account.id
        old = await _interaction_id(ready, first, "m1")
        await _attempt(ready, world, first, old)
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("m1", private=False))
        new = await _interaction_id(ready, world.account.id, "m1")
        claim = (
            "select set_config('kazsocial.tenant_id', "
            f"'{world.ctx.tenant_id}', true); "
            f"select kazsocial_claim_delivery('{world.ctx.tenant_id}', '{new_id()}', "
            f"'{world.account.id}', 'k', '{new_id()}', null, 'conversations.reply', "
            f"'{world.account.id}', 'conversations.reply:{new}:{new_id()}:1', 'd', 's', "
            "'system', null)")
        with pytest.raises(Exception, match="may still land"):
            await ready.migrator.execute(claim)

    run(body())


def test_an_approval_that_waited_gives_its_reservation_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        # This organisation asks a person before every reply.
        world = await private._asking_world(ready, "public-reply", "r9-waiting-slot")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        count = (
            "select count(*)::text from flow_answers "
            f"where account_id = '{world.account_id}'")
        assert await _one(ready, count) == "1"
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        await store.require_sign_in(world.ctx, account.id, account.connected_at, withdrawn=True)
        assert await _one(ready, count) == "0"

    run(body())


def test_no_platform_is_asked_through_a_closed_connection(ready) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.networks.x.services.mentions import XMentionService

        world = await consent._asking(ready, "public-reply", "r9-asked")
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        effect = await _attempt(ready, world, account.id, world.interaction.id)
        await store.require_sign_in(world.ctx, account.id, account.connected_at, withdrawn=True)
        asked = []

        async def reconcile(*args, **kwargs):
            asked.append(args)

        world.sender.reconcile = reconcile
        await world.flows._reconcile_stale(world.ctx, world.interaction, effect, "k")
        assert asked == []
        closed = await store.get_account(world.ctx, account.id)
        with pytest.raises(PolicyRefused):
            require_open(closed)

        class _Api:
            async def mentions(self, *args, **kwargs):
                asked.append(args)

        poller = XMentionService(_Api(), None, None, None, None, None, None, store)
        with pytest.raises(PolicyRefused):
            await poller.poll(world.ctx, account.id)
        assert asked == []

    run(body())


def test_a_person_written_while_the_account_is_closing_keeps_no_name(ready) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        copy = await _copy(world)
        closed, release = asyncio.Event(), asyncio.Event()

        async def closing(session):
            await store_sql._close(session, world.ctx, copy.id)
            closed.set()
            await release.wait()

        first = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, closing))
        await asyncio.wait_for(closed.wait(), 60)
        async def writing(session):
            await session.execute(
                "insert into conv_people (id, tenant_id, account_id, network, "
                "external_user_id, handle, display_name, first_seen, last_seen) "
                "values (%s, %s, %s, %s, 'late', 'ann', 'Ann', now(), now())",
                (new_id(), world.ctx.tenant_id, copy.id, str(copy.network)))

        second = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, writing))
        await _waits(ready, second, "insert into conv_people")
        release.set()
        await asyncio.wait_for(asyncio.gather(first, second), 90)
        assert await _one(ready, (
            "select handle || display_name from conv_people "
            f"where account_id = '{copy.id}' and external_user_id = 'late'")) == ""

    run(body())


def test_a_delivery_reports_words_are_erased_with_the_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await ready.migrator.execute(
            "insert into conv_delivery_reports (id, tenant_id, account_id, external_id, reason) "
            f"values ('{new_id()}', '{world.ctx.tenant_id}', '{copy.id}', 'x9', 'Ann blocked')")
        await _close(world, copy)
        assert await _one(ready, (
            "select reason from conv_delivery_reports "
            f"where account_id = '{copy.id}' and external_id = 'x9'")) == ""

    run(body())


def test_a_connection_waits_for_the_platform_accounts_lock(ready) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        copy = await _copy(world)
        held, release = asyncio.Event(), asyncio.Event()
        other = f"another-{copy.id}"

        async def holding(session):
            await session.execute(
                "select kazsocial_hold_platform(%s, %s, %s)",
                (world.ctx.tenant_id, str(copy.network), other))
            held.set()
            await release.wait()

        first = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, holding))
        await asyncio.wait_for(held.wait(), 60)
        second = asyncio.create_task(world.store.save_account(
            world.ctx, replace(_anew(copy), external_id=other)))
        await _waits(ready, second, "select kazsocial_hold_platform")
        release.set()
        await asyncio.wait_for(asyncio.gather(first, second), 90)

    run(body())


# -- a reservation lives as long as something may be delivered -----------------


async def _reserved(ready, world, status: str) -> str:  # noqa: F811
    """A reservation of the world's message m1, its send in *status*."""
    copy, effect = await _copy(world), new_id()
    key = hashlib.sha256(f"{copy.id}:m1".encode()).hexdigest()
    old = await _interaction_id(ready, copy.id, "m1")
    await ready.migrator.execute(
        "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
        "request_digest, status, started_at) values "
        f"('{effect}', '{world.ctx.tenant_id}', 'conversations.reply', '{copy.id}', "
        f"'conversations.reply:{old}:{new_id()}:1', 'd', '{status}', now())")
    await ready.migrator.execute(
        "insert into flow_answers (id, tenant_id, account_id, post_key, effect_id) values "
        f"('{new_id()}', '{world.ctx.tenant_id}', '{copy.id}', '{key}', '{effect}')")
    return effect


def _work(account, external: str = "m1") -> str:
    return (
        "select w.status from conv_intake_work w join conv_interactions i "
        "on i.id = w.interaction_id "
        f"where i.account_id = '{account}' and i.external_id = '{external}'")


@pytest.mark.parametrize("when", ["before-the-message", "after-the-message"])
def test_a_refused_send_reserves_nothing_for_a_new_connection(ready, when) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        first = when == "before-the-message"
        effect = await _reserved(ready, world, "refused" if first else "running")
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("m1", private=False))
        if not first:
            assert await _one(ready, _work(world.account.id)) == "cancelled"
            await ready.migrator.execute(
                f"update effect_journal set status = 'refused' where id = '{effect}'")
        assert await _one(ready, _work(world.account.id)) == "pending"
        assert await _one(ready, (
            "select count(*)::text from flow_answers "
            f"where tenant_id = '{world.ctx.tenant_id}'")) == "0"

    run(body())


def test_a_release_waits_for_the_intake_that_saw_the_reservation(ready) -> None:  # noqa: F811
    async def body() -> None:
        import psycopg

        world = await consent._filled(ready)
        copy = await _copy(world)
        await _close(world, copy)
        world.account = await _again(world, copy)
        await inbound._deliver(world, gaps._said("m1", private=False))
        key = hashlib.sha256(f"{copy.id}:m1".encode()).hexdigest()
        effect = new_id()
        await ready.migrator.execute(
            "insert into effect_journal (id, tenant_id, kind, target, idempotency_key, "
            "request_digest, status, started_at) values "
            f"('{effect}', '{world.ctx.tenant_id}', 'conversations.reply', '{copy.id}', "
            f"'conversations.reply:{new_id()}:{new_id()}:1', 'd', 'running', now())")
        await ready.migrator.execute(
            "insert into flow_answers (id, tenant_id, account_id, post_key, effect_id) "
            f"values ('{new_id()}', '{world.ctx.tenant_id}', '{copy.id}', '{key}', '{effect}')")
        new = await _interaction_id(ready, world.account.id, "m1")
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        settling = None
        try:
            await holder.execute(
                "select set_config('kazsocial.tenant_id', %s, true)",
                (str(world.ctx.tenant_id),))
            # Intake decides to cancel, and has not stored it yet.
            await holder.execute(
                "update conv_intake_work set status = 'pending' where interaction_id = %s",
                (new,))
            settling = asyncio.create_task(ready.migrator.execute(
                f"update effect_journal set status = 'refused' where id = '{effect}'"))
            await _waits(ready, settling, "update effect_journal")
            await holder.commit()
            await asyncio.wait_for(settling, 60)
        finally:
            await holder.close()
            if settling is not None:
                settling.cancel()
        assert await _one(ready, _work(world.account.id)) == "pending"

    run(body())


# -- the latest or strictest fact of the platform account wins -----------------


def _edited(external: str, text: str, person: str, at: datetime, private: bool = True):
    return replace(
        gaps._said(external, text, person=person, private=private), edited_at=at)


def _stored_words(account, external: str) -> str:
    return (
        "select text from conv_interactions "
        f"where account_id = '{account}' and external_id = '{external}'")


def test_words_edited_away_stay_away_on_a_new_connection(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        await inbound._deliver(world, _edited("m1", "other words", "p1", later, False))
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("m1", private=False))
        assert await _one(ready, _stored_words(world.account.id, "m1")) == ""

    run(body())


def test_a_second_reconnection_keeps_the_latest_edit(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        base = datetime.now(timezone.utc)
        first, between, last = (base + timedelta(minutes=n) for n in (1, 2, 3))
        await world.store.honour_reports(
            world.ctx, world.account.id, (_edited("m3", "one", "p3", first),))
        await _reconnected(world)
        await world.store.honour_reports(
            world.ctx, world.account.id, (_edited("m3", "three", "p3", last),))
        await _reconnected(world)
        await inbound._deliver(world, _edited("m3", "two", "p3", between))
        assert await _one(ready, _stored_words(world.account.id, "m3")) == ""

    run(body())


def test_a_refused_early_edit_still_takes_the_words_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        # A private kind reported as public is refused.
        await inbound._deliver(world, replace(
            _edited("m4", "new words", "p4", later), visibility=gaps._said(
                "x", private=False).visibility))
        await inbound._deliver(world, gaps._said("m4", "old words", person="p4"))
        assert await _one(ready, _stored_words(world.account.id, "m4")) == ""

    run(body())


def test_a_platform_deletion_time_only_advances(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        now = datetime.now(timezone.utc)
        older, newer = now - timedelta(hours=3), now - timedelta(hours=2)
        # An erasing of ours: its cutoff is later, and it has no platform time.
        await world.host.erase_account(world.ctx, world.account.id)
        for at in (older, newer, older):
            await world.store.apply_events(world.ctx, world.account.id, (PlatformEvent(
                effect=EventEffect.DELETES_PERSON, external_id="", occurred_at=at,
                external_user_id="p1"),))
        assert await _one(ready, (
            "select (abs(extract(epoch from platform_at) - "
            f"{newer.timestamp()}) < 1 and network_at > platform_at)::text "
            "from conv_network_deletions "
            f"where account_id = '{world.account.id}' and external_id = 'p1'")) == "true"

    run(body())


def test_a_restriction_stays_with_a_person_who_comes_back(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await ready.migrator.execute(
            "update conv_people set restricted = true "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'")
        await world.host.erase_person(world.ctx, world.account.id, "p1")
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        await inbound._deliver(world, gaps._said("back", at=later, private=False))
        assert await _one(ready, (
            "select restricted::text from conv_people "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'")) == "true"

    run(body())


def test_an_older_copy_changes_no_reply_window(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await ready.migrator.execute(
            f"update conv_accounts set reply_window = 'none' where id = '{world.account.id}'")
        stale = await _copy(world)
        await ready.migrator.execute(
            "update conv_accounts set reply_window = 'unknown', connected_at = now() "
            f"where id = '{stale.id}'")
        await world.store.save_account(world.ctx, stale)
        assert await _one(ready, (
            f"select reply_window from conv_accounts where id = '{stale.id}'")) == "unknown"

    run(body())


def test_three_long_ids_of_one_edit_are_kept(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        message, edit, person = (os.urandom(500).hex() for _ in range(3))
        report = replace(
            _edited(message, "words", person, datetime.now(timezone.utc)),
            edit_external_id=edit)
        for _ in range(2):
            await world.store.honour_reports(world.ctx, world.account.id, (report,))
        assert await _one(ready, (
            "select count(*)::text from conv_edit_ids "
            f"where account_id = '{world.account.id}' and external_id = '{message}'")) != "0"

    run(body())


def test_a_stop_that_answers_a_post_with_a_long_id_is_honoured(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        publication, long = new_id(), "a" * 1100
        await world.store.record_publication(world.ctx, Publication(
            id=publication, account_id=world.account.id, action="conversations.reply",
            state=PublicationState.PENDING, created_at=datetime.now(timezone.utc)))
        await world.store.set_publication_state(
            world.ctx, publication, PublicationState.PUBLISHED, long, "")
        await inbound._deliver(world, _reply("r1", long))
        assert await _tags(ready, world.account.id, "p7") == "never_reply"

    run(body())


def test_writing_again_keeps_no_earlier_handle(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await ready.migrator.execute(
            "insert into conv_handles (id, tenant_id, person_id, handle, seen_from) "
            f"select '{new_id()}', tenant_id, id, 'earlier-name', now() from conv_people "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'")
        await ready.migrator.execute(
            "update conv_accounts set erase_due_at = clock_timestamp() "
            f"where id = '{world.account.id}'")
        await inbound._deliver(world, gaps._said("after", private=False))
        await world.store.erase_due(world.ctx)
        assert await _one(ready, (
            "select count(*)::text from conv_handles "
            f"where tenant_id = '{world.ctx.tenant_id}' and handle = 'earlier-name'")) == "0"

    run(body())


# -- one lock per platform account ---------------------------------------------


def test_one_lock_serves_every_connection(ready) -> None:  # noqa: F811
    """A writer on the new connection waits for one that holds the id on the old."""
    async def body() -> None:
        import psycopg

        world = await consent._filled(ready)
        first = await _copy(world)
        await _reconnected(world)
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        arriving = None
        try:
            await holder.execute(
                "select set_config('kazsocial.tenant_id', %s, true)",
                (str(world.ctx.tenant_id),))
            await holder.execute(
                "select kazsocial_hold_external(%s, %s, 'm1')",
                (world.ctx.tenant_id, first.id))
            arriving = asyncio.create_task(
                inbound._deliver(world, gaps._said("m1", private=False)))
            await _waits(ready, arriving, "select kazsocial_hold_ids")
            await holder.commit()
            await asyncio.wait_for(arriving, 60)
        finally:
            await holder.close()
            if arriving is not None:
                arriving.cancel()

    run(body())


def test_an_edit_that_reaches_the_old_connection_clears_the_new_copy(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        first = await _copy(world)
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("m1", "first words", private=False))
        await world.store.honour_reports(world.ctx, first.id, (replace(
            _edited("m1", "other words", "p1", datetime.now(timezone.utc), private=False),
            external_account_id=first.external_id),))
        assert await _one(ready, (
            "select (text = '' and edited_at is not null)::text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'm1'")) == "true"
        assert await _one(ready, _work(world.account.id)) == "cancelled"

    run(body())


def test_an_authorless_message_keeps_its_withdrawal_on_a_new_connection(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        at = datetime.now(timezone.utc)
        await inbound._deliver(world, gaps._said("n1", "words", person="", private=False))
        await inbound._deliver(world, _edited("n1", "other", "", at, private=False))
        await _reconnected(world)
        await inbound._deliver(world, gaps._said("n1", "words", person="", private=False))
        assert await _one(ready, (
            "select (text = '')::text from conv_interactions "
            f"where account_id = '{world.account.id}' and external_id = 'n1'")) == "true"

    run(body())


def test_a_release_takes_the_reservations_lock_before_it_decides(
    ready,  # noqa: F811
) -> None:
    """One release that lets go of nothing still makes the other wait for it."""
    async def body() -> None:
        import psycopg

        world = await consent._filled(ready)
        effect = await _reserved(ready, world, "running")
        await _close(world, await _copy(world))
        answer = await _one(ready, (
            f"select id::text from flow_answers where effect_id = '{effect}'"))
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        settling = None
        try:
            await holder.execute(
                "select set_config('kazsocial.tenant_id', %s, true)",
                (str(world.ctx.tenant_id),))
            await holder.execute(
                "select kazsocial_flows_release_if_unsent(%s, %s)",
                (world.ctx.tenant_id, answer))
            settling = asyncio.create_task(ready.migrator.execute(
                f"update effect_journal set status = 'refused' where id = '{effect}'"))
            await _waits(ready, settling, "update effect_journal")
            await holder.commit()
            await asyncio.wait_for(settling, 60)
        finally:
            await holder.close()
            if settling is not None:
                settling.cancel()
        assert await _one(ready, (
            f"select count(*)::text from flow_answers where id = '{answer}'")) == "0"

    run(body())


def test_a_locked_account_does_not_keep_the_scheduled_erasing_from_the_next(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        import psycopg

        world = await consent._filled(ready)
        first = await _copy(world)
        second = await world.store.save_account(
            world.ctx, replace(_anew(first), external_id=f"another-{first.id}"))
        for account in (first.id, second):
            await ready.migrator.execute(
                f"update conv_accounts set erase_due_at = now() where id = '{account}'")
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        try:
            await holder.execute(
                "select set_config('kazsocial.tenant_id', %s, true)",
                (str(world.ctx.tenant_id),))
            await holder.execute(
                "select 1 from conv_accounts where id = %s for update", (first.id,))
            await asyncio.wait_for(world.store.erase_due(world.ctx), 10)
            assert await _one(ready, (
                f"select (erase_due_at is null)::text from conv_accounts where id = '{second}'"
            )) == "true"
        finally:
            await holder.close()

    run(body())


def test_an_equal_sign_in_time_does_not_loosen_an_unknown_window(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        await ready.migrator.execute(
            f"update conv_accounts set reply_window = 'unknown' where id = '{copy.id}'")
        await world.store.save_account(world.ctx, replace(copy, reply_window=ReplyWindow.NONE))
        assert await _one(ready, (
            f"select reply_window from conv_accounts where id = '{copy.id}'")) == "unknown"

    run(body())
