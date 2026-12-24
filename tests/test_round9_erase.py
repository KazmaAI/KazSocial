"""Round nine: what is erased stays erased. Findings 3 to 9 of the review of 36ef485.

Each test states the failure the review names.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_gaps_receive as gaps
import test_inbound_events as inbound
import test_round7_inlet as inlet
import test_round8_consent as consent
import test_round8_send as send
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import AccountStatus, FetchResult
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _status(ready, account) -> str:  # noqa: F811
    return await consent._sql(ready, f"select status from conv_accounts where id = '{account}'")


def _break_erasing(monkeypatch):
    """The erasing of people fails until ``undo`` is called."""
    from kazsocial.modules.conversations.adapters import store_sql

    async def broken(session, ctx, account_id, found, **kwargs):
        del session, ctx, account_id, found, kwargs
        raise ConnectionError("no answer")

    monkeypatch.setattr(store_sql, "_delete_people", broken)


# -- 3: a withdrawal heard at a send is stored first --------------------------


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
        assert await _status(ready, world.account_id) == "disconnected"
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
        states = await consent._sql(ready, (
            "select coalesce(string_agg(status, ','), '') from effect_journal where id in "
            f"(select effect_id from conv_publications where account_id = '{world.account_id}')"))
        assert states == "unknown", states

    run(body())


def test_a_withdrawal_that_could_not_be_acted_on_is_acted_on_later(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _withdrawing(ready, "r9-later")
        store = world.flows._conversations
        real = store.require_sign_in

        async def fails(*args, **kwargs):
            raise ConnectionError("no answer")

        store.require_sign_in = fails
        try:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        except Exception:
            pass
        finally:
            store.require_sign_in = real
        await store.erase_due(world.ctx)
        assert await _status(ready, world.account_id) == "disconnected"
        assert await consent._left(ready, world, world.account_id) == ("0", "0", "0")

    run(body())


def test_words_stored_while_a_withdrawal_waits_for_the_account_are_erased(ready) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        copy = await world.store.get_account(world.ctx, world.account.id)
        held, release = asyncio.Event(), asyncio.Event()

        async def holding(session):
            # No account row can be written; reading and locking one still can.
            await session.execute("lock table conv_accounts in share mode", ())
            held.set()
            await release.wait()

        locker = asyncio.create_task(
            store_sql._db(world.store).transaction(world.ctx, holding))
        await asyncio.wait_for(held.wait(), 60)
        stopping = asyncio.create_task(world.store.require_sign_in(
            world.ctx, copy.id, copy.connected_at, withdrawn=True))
        await asyncio.sleep(2)  # its transaction has begun
        writing = asyncio.create_task(inbound._deliver(
            world, gaps._said("late", "late words", person="p9", private=False)))
        await asyncio.wait({writing}, timeout=5)
        release.set()
        await asyncio.wait_for(
            asyncio.gather(locker, stopping, writing, return_exceptions=True), 90)
        await world.store.erase_due(world.ctx)
        assert await _status(ready, copy.id) == "disconnected"
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


# -- 4: an account disconnected while the platform was asked ------------------


def test_a_disconnect_during_a_poll_does_not_keep_the_withdrawn_words(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)

        async def fetch_new(ctx, account_id, cursor):
            del ctx, cursor
            await ready.migrator.execute(
                f"update conv_accounts set status = 'disconnected' where id = '{account_id}'")
            raise consent._withdrawn()

        world.adapter.fetch_new = fetch_new
        world.host._registry.mode = "polling"
        await world.host.poll(world.ctx, world.account.id)
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


# -- 5: only a newer sign-in reopens a withdrawn account ----------------------


def test_a_stale_save_does_not_reopen_a_withdrawn_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await world.store.get_account(world.ctx, world.account.id)
        await world.store.require_sign_in(
            world.ctx, copy.id, copy.connected_at, withdrawn=True)
        await world.store.save_account(
            world.ctx, replace(copy, status=AccountStatus.NEEDS_REAUTH, handle="renamed"))
        assert await _status(ready, copy.id) == "disconnected"
        await inbound._deliver(
            world, gaps._said("late", "new words", person="p9", private=False))
        assert await consent._left(ready, world) == ("0", "0", "0")
        await world.store.save_account(world.ctx, replace(
            copy, status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc)))
        assert await _status(ready, copy.id) == "connected"

    run(body())


def test_a_new_sign_in_finishes_the_old_erasing_first(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await world.store.get_account(world.ctx, world.account.id)
        with monkeypatch.context() as broken:
            _break_erasing(broken)
            await world.store.require_sign_in(
                world.ctx, copy.id, copy.connected_at, withdrawn=True)
            fresh = replace(
                copy, status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc))
            with pytest.raises(Exception):
                await world.store.save_account(world.ctx, fresh)
            assert await _status(ready, copy.id) == "disconnected"
        await world.store.save_account(world.ctx, fresh)
        assert await _status(ready, copy.id) == "connected"
        # One who was there before writes again, under the new sign-in.
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        await inbound._deliver(world, gaps._said(
            "after", "after signing in", person="p1", at=later, private=False))
        await world.host.erase_due(world.ctx)
        kept = (
            "select coalesce(string_agg(text, ','), '') from conv_interactions "
            f"where account_id = '{copy.id}' and external_id = ")
        assert await consent._sql(ready, kept + "'after'") == "after signing in"
        assert await consent._sql(ready, kept + "'m1'") == ""

    run(body())


# -- 6: every message the core knows gets a tombstone -------------------------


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
        assert await consent._sql(ready, _UNMARKED.format(world.account.id)) == "0"
        assert await world.host.erase_account(world.ctx, world.account.id) == 0

    run(body())


# -- 7: a person is erased whatever the id looks like -------------------------


@pytest.mark.parametrize("person", ["gone:42", ""], ids=["looks-retired", "empty"])
def test_an_id_of_any_shape_does_not_keep_a_name(ready, person) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("g1", person=person, private=False))
        await world.host.erase_account(world.ctx, world.account.id)
        assert await consent._left(ready, world) == ("0", "0", "0")
        assert await world.host.erase_account(world.ctx, world.account.id) == 0

    run(body())


# -- what was taken in under an older sign-in ---------------------------------


def test_a_poll_that_outlives_its_sign_in_stores_no_word_and_keeps_the_stop(
    ready,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await world.store.get_account(world.ctx, world.account.id)

        async def fetch_new(ctx, account_id, cursor):
            del cursor
            await world.store.require_sign_in(
                ctx, account_id, copy.connected_at, withdrawn=True)
            await world.store.save_account(ctx, replace(
                copy, status=AccountStatus.CONNECTED,
                connected_at=datetime.now(timezone.utc)))
            return FetchResult(interactions=(
                gaps._said("old", "old words", person="p7", private=False),
                gaps._said("halt", "stop", person="p8"),
            ), cursor="next")

        world.adapter.fetch_new = fetch_new
        world.host._registry.mode = "polling"
        await world.host.poll(world.ctx, world.account.id)
        assert (await consent._left(ready, world))[0] == "0"
        assert await consent._sql(ready, (
            "select count(*)::text from conv_people "
            f"where account_id = '{copy.id}' and (display_name <> '' or handle = 'ann')")) == "0"
        assert "never_reply" in await consent._sql(ready, (
            "select coalesce(string_agg(array_to_string(tags, '+'), ','), '') from conv_people "
            f"where account_id = '{copy.id}' and external_user_id = 'p8'"))

    run(body())


@pytest.mark.parametrize(
    "status", [AccountStatus.DISCONNECTED, AccountStatus.NEEDS_REAUTH],
    ids=["disconnected", "needs-reauth"],
)
def test_a_copy_of_an_older_sign_in_does_not_change_the_status(
    ready, status,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await consent._filled(ready)
        copy = await world.store.get_account(world.ctx, world.account.id)
        await world.store.save_account(world.ctx, replace(
            copy, connected_at=datetime.now(timezone.utc)))
        await world.store.save_account(world.ctx, replace(copy, status=status))
        assert await _status(ready, copy.id) == "connected"

    run(body())


# -- ids that name nobody, or are not as intake writes them -------------------


def test_a_message_with_an_empty_person_id_has_no_person(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await inbound._deliver(world, gaps._said("g1", person="", private=False))
        where = f"where account_id = '{world.account.id}'"
        assert await consent._sql(ready, (
            f"select count(*)::text from conv_people {where} and external_user_id = ''")) == "0"
        assert await consent._sql(ready, (
            f"select coalesce(person_id::text, 'nobody') from conv_interactions {where} "
            "and external_id = 'g1'")) == "nobody"
        assert await consent._sql(ready, (
            f"select text from conv_interactions {where} and external_id = 'g1'")) == "my words"

    run(body())


def test_a_stored_id_longer_than_intake_writes_is_erased(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await consent._filled(ready)
        await ready.migrator.execute(
            "update conv_people set external_user_id = repeat('x', 2000) "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'")
        await asyncio.wait_for(
            world.host.erase_account(world.ctx, world.account.id), 60)
        assert await consent._left(ready, world) == ("0", "0", "0")

    run(body())


def test_an_erasure_that_makes_no_progress_ends_with_an_error(ready, monkeypatch) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)

        async def nothing(session, ctx, account_id, found, **kwargs):
            del session, ctx, account_id, found, kwargs

        monkeypatch.setattr(store_sql, "_delete_people", nothing)
        with pytest.raises(ConfigError):
            await asyncio.wait_for(
                world.host.erase_account(world.ctx, world.account.id), 60)

    run(body())


# -- one account never keeps the others waiting -------------------------------


def test_an_account_that_hangs_does_not_stop_the_others_being_erased(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await consent._filled(ready)
        other = await inbound._account(world.ctx, world.store, "acct-other")
        world.adapter.items = (
            inbound._message("o1", account="acct-other", text="words", handle="bo"),)
        await world.host.webhook(world.ctx, other.id, {}, b"{}")
        for account, due in ((world.account.id, "now() - interval '1 hour'"), (other.id, "now()")):
            await ready.migrator.execute(
                f"update conv_accounts set erase_due_at = {due} where id = '{account}'")
        plain = store_sql._erase_batch

        async def hangs(session, ctx, account_id):
            if str(account_id) == str(world.account.id):
                await asyncio.sleep(3600)
            return await plain(session, ctx, account_id)

        monkeypatch.setattr(store_sql, "_erase_batch", hangs)
        monkeypatch.setattr(store_sql, "_ERASE_TURN_S", 2.0, raising=False)
        with pytest.raises(Exception):
            await asyncio.wait_for(world.host.erase_due(world.ctx), 30)
        assert await consent._left(ready, world, other.id) == ("0", "0", "0")

    run(body())


# -- a request to stop beside a returning person ------------------------------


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

            await plain(session, ctx, account_id, reports, private_kinds, author, found)

        monkeypatch.setattr(store_sql, "_record_opt_outs", slow)
        stopping = asyncio.create_task(world.store.honour_reports(
            world.ctx, world.account.id, (gaps._said("halt", "stop"),)))
        await asyncio.wait_for(looked.wait(), 60)
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        coming = asyncio.create_task(inbound._deliver(
            world, gaps._said("back", "hello again", at=later, private=False)))
        await asyncio.wait({coming}, timeout=5)
        release.set()
        await asyncio.wait_for(asyncio.gather(stopping, coming), 90)
        assert "never_reply" in await consent._sql(ready, (
            "select coalesce(string_agg(array_to_string(tags, '+'), ','), '') from conv_people "
            f"where account_id = '{world.account.id}' and external_user_id = 'p1'"))

    run(body())


# -- 8: no floor's own words are kept -----------------------------------------


async def _public_floor(ready, label: str):  # noqa: F811
    async def arrange(world) -> None:
        inlet._floor_quoting(world)

    world = await inlet._refused(ready, label, is_private=False, arrange=arrange)
    world.ready = ready
    return world


def test_a_public_floor_refusal_keeps_the_title_and_names_the_floor(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _public_floor(ready, "r9-title")
        stored = await send._stored_reasons(world)
        told = await send._event_words(world)
        titles = [world.governor._floor_title(floor) for floor in world.sender._floors]
        assert any(title.en in stored and title.ar in stored for title in titles), stored
        assert "hello" not in stored, stored
        assert "hello" not in told and world.sender._floors[0] in told, told

    run(body())


def test_the_upgrade_clears_public_floor_words_already_stored(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _public_floor(ready, "r9-stored")
        floor = world.sender._floors[0]
        # As the old code left them.
        await ready.migrator.execute(
            "update governor_decisions set reason_en = 'Refused: hello', "
            "reason_ar = 'مرفوض: hello' "
            f"where tenant_id = '{world.tenant}' and floor_ids <> '{{}}'")
        await ready.migrator.execute(
            "update domain_events set payload = payload || jsonb_build_object("
            f"'reason_en', 'Refused: hello [{floor}]', "
            f"'reason_ar', 'مرفوض: hello [{floor}]') "
            f"where tenant_id = '{world.tenant}' and event_type = 'flows.run_refused'")
        await send._repairs(world, "governor/migrations/0031_floor_titles.sql")
        await send._repairs(world, "flows/migrations/0018_floor_events.sql")
        stored = await send._stored_reasons(world)
        told = await send._event_words(world)
        assert "hello" not in stored and stored.strip(), stored
        assert "hello" not in told and "A network floor refused this." in told, told

    run(body())


# -- 9: an edit does not hide a message that is gone --------------------------


@pytest.mark.parametrize("words", ["same", "changed"])
def test_an_edit_after_the_send_does_not_keep_a_gone_message(ready, words) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.modules.conversations.adapters import store_sql

        world = await send._gone_world(ready, f"r9-gone-{words}")

        async def dies(*args, **kwargs):
            raise RuntimeError("the worker stopped")

        world.flows._effects._journal.finish = dies
        with pytest.raises(RuntimeError):
            await send.repair._route_automatic(world)
        stored = await world.store.get_interaction(world.ctx, world.interaction.id)
        edited = replace(
            stored, id=new_id(), edited_at=datetime.now(timezone.utc) + timedelta(minutes=1),
            text="other words" if words == "changed" else stored.text)

        async def take_the_edit(session):
            await store_sql._apply_edit(session, world.ctx, edited, False, None, None)

        await store_sql._db(world.store).transaction(world.ctx, take_the_edit)
        await world.flows._lease_reconciliations(world.ctx)
        await world.store.erase_due(world.ctx)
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
        assert await consent._sql(ready, (
            "select coalesce(string_agg(status, ','), '') from effect_journal where id in "
            "(select effect_id from conv_publications "
            f"where account_id = '{world.account_id}')")) == "unknown"
        await world.store.erase_due(world.ctx)
        assert await inlet._interaction(world) == "|true"

    run(body())
