"""Round nine: a connection whose consent was withdrawn is closed for good and erased.

Connecting the platform account again makes a new account. Each test states the
failure it guards against.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_gaps_receive as gaps
import test_inbound_events as inbound
import test_round7_inlet as inlet
import test_round8_consent as consent
import test_round8_send as send
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccountId,
    FetchResult,
)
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
    """Until *task*'s statement is seen waiting for a database lock."""
    for _ in range(1200):
        found = await ready.migrator.fetch_text(
            "select count(*)::text from pg_stat_activity where datname = current_database() "
            f"and wait_event_type = 'Lock' and query like '%%{what}%%'")
        if found not in (None, "", "0"):
            return
        assert not task.done(), "it ended and never waited"
        await asyncio.sleep(0.05)
    raise AssertionError(f"nothing waits on {what}")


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
        assert await _status(ready, world.account_id) == "disconnected:true"
        await world.flows._conversations.erase_due(world.ctx)
        assert await consent._left(ready, world, world.account_id) == ("0", "0", "0")

    run(body())


def test_a_send_is_not_settled_as_refused_before_the_withdrawal_is_stored(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await _withdrawing(ready, "r9-unstored")
        store = world.flows._conversations
        real = store.set_publication_state

        async def fails(*args, **kwargs):
            if kwargs:  # the write that carries the platform's answer
                raise ConnectionError("no answer")
            await real(*args)

        store.set_publication_state = fails
        try:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        except Exception:
            pass
        finally:
            store.set_publication_state = real
        states = await _one(ready, (
            "select coalesce(string_agg(status, ','), '') from effect_journal where id in "
            f"(select effect_id from conv_publications where account_id = '{world.account_id}')"))
        assert states == "unknown", states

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
        world = await consent._asking(ready, "public-reply", "r9-closed-send")
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        with monkeypatch.context() as broken:
            _break_erasing(broken)
            await store.require_sign_in(
                world.ctx, account.id, account.connected_at, withdrawn=True)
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


def test_a_withdrawal_ends_the_row_whatever_sign_in_it_was_reported_for(
    ready,  # noqa: F811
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

        intake = asyncio.create_task(store_sql._db(world.store).transaction(world.ctx, holding))
        await asyncio.wait_for(held.wait(), 60)
        closing = asyncio.create_task(_close(world, copy))
        await _waits(ready, closing, "for no key update")
        renewing = asyncio.create_task(world.store.save_account(
            world.ctx, replace(copy, connected_at=datetime.now(timezone.utc))))
        await asyncio.sleep(0)
        release.set()
        await asyncio.wait_for(asyncio.gather(intake, closing), 90)
        await asyncio.wait({renewing}, timeout=90)
        assert renewing.done()
        # The renewal came before the close, or was refused after it.
        if renewing.exception() is not None:
            assert isinstance(renewing.exception(), PolicyRefused)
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
            return FetchResult(interactions=(
                gaps._said("old", "old words", person="p7", private=False),
                gaps._said("halt", "stop", person="p8"),
            ), cursor="next")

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

        async def fetch_new(ctx, account_id, cursor):
            del account_id, cursor
            saved = await world.store.save_account(
                ctx, replace(copy, connected_at=datetime.now(timezone.utc)))
            assert saved == copy.id
            return FetchResult(interactions=(
                gaps._said("kept", "kept words", person="p7", private=False),
            ), cursor="next")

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
            "select reply_window || ':' || handle from conv_accounts "
            f"where id = '{copy.id}'")) == "timed:now"

    run(body())


# -- one platform message, one answer -----------------------------------------


def test_a_message_answered_before_gets_no_work_and_no_second_answer(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await _copy(world)
        key = hashlib.sha256(f"{copy.id}:m1".encode()).hexdigest()
        slot = (
            "insert into flow_answers (id, tenant_id, account_id, post_key) values "
            f"('{new_id()}', '{world.ctx.tenant_id}', '{{}}', '{key}')")
        await ready.migrator.execute(slot.format(copy.id))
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
            await ready.migrator.execute(slot.format(world.account.id))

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


def test_a_person_that_hangs_does_not_stop_the_rest_being_erased(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        plain = store_sql._delete_people

        async def hangs(session, ctx, account_id, events):
            if str(events[0].external_user_id) == "p1":
                await asyncio.sleep(3600)
            await plain(session, ctx, account_id, events)

        monkeypatch.setattr(store_sql, "_delete_people", hangs)
        monkeypatch.setattr(store_sql, "_ERASE_ITEM_S", 1.0, raising=False)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(world.host.erase_account(world.ctx, world.account.id), 120)
        assert await _tags(ready, world.account.id, "p2") == "never_reply"
        assert await _one(ready, (
            "select handle || display_name from conv_people "
            f"where account_id = '{world.account.id}' and external_user_id = 'p2'")) == ""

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
        await _waits(ready, coming, "pg_advisory_xact_lock_shared")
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
        assert await inlet._interaction(world) == "|true"
        edited = replace(
            stored, id=new_id(), edited_at=datetime.now(timezone.utc) + timedelta(minutes=1),
            text="other words" if words == "changed" else stored.text)

        async def take_the_edit(session):
            await store_sql._apply_edit(session, world.ctx, edited, False, None, None)

        await store_sql._db(world.store).transaction(world.ctx, take_the_edit)
        assert await inlet._interaction(world) == "|true"

    run(body())


def test_a_gone_answer_that_could_not_be_stored_ends_unknown_and_is_kept(ready) -> None:  # noqa: F811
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
            f"where account_id = '{world.account_id}')")) == "unknown"
        assert await inlet._interaction(world) == "|true"

    run(body())
