"""Round nine: what is erased stays erased. Findings 3 to 9 of the review of 36ef485.

Each test states the failure the review names.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_gaps_receive as gaps
import test_inbound_events as inbound
import test_round7_inlet as inlet
import test_round8_consent as consent
import test_round8_send as send
from kazsocial.modules.conversations.ports import AccountStatus
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _status(ready, account) -> str:  # noqa: F811
    return await consent._sql(ready, f"select status from conv_accounts where id = '{account}'")


def _break_erasing(monkeypatch):
    """The erasing of people fails until ``undo`` is called."""
    from kazsocial.modules.conversations.adapters import store_sql

    async def broken(session, ctx, account_id, found):
        del session, ctx, account_id, found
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
        real = store.require_sign_in

        async def fails(*args, **kwargs):
            store.require_sign_in = real
            raise ConnectionError("no answer")

        store.require_sign_in = fails
        try:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        except Exception:
            pass
        states = await consent._sql(ready, (
            "select coalesce(string_agg(status, ','), '') from effect_journal where id in "
            f"(select effect_id from conv_publications where account_id = '{world.account_id}')"))
        assert states == "unknown", states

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
        assert stored.strip() and "hello" not in stored, stored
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
        stored = await send._stored_reasons(world)
        told = await send._event_words(world)
        assert "hello" not in stored and stored.strip(), stored
        assert "hello" not in told and floor in told, told

    run(body())


# -- 9: an edit does not hide a message that is gone --------------------------


@pytest.mark.parametrize("words", ["same", "changed"])
def test_an_edit_after_the_send_does_not_keep_a_gone_message(ready, words) -> None:  # noqa: F811
    async def body() -> None:
        world = await send._gone_world(ready, f"r9-gone-{words}")
        store = world.flows._conversations
        real = store.mark_content_deleted

        async def fails(*args):
            store.mark_content_deleted = real
            raise RuntimeError("the database is away")

        store.mark_content_deleted = fails
        await send.repair._route_automatic(world)
        changed = ", text = 'other words', revision = revision + 1" if words == "changed" else ""
        await ready.migrator.execute(
            f"update conv_interactions set edited_at = now() + interval '1 minute'{changed} "
            f"where id = '{world.interaction.id}'")
        await send._later(world)

    run(body())
