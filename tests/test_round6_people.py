"""Round 6, findings 3 to 6: what a person said or did is not lost, on Postgres.

A block that outlives a deletion, a public request to stop that arrives before
the answered post has its id, a private opt-out while the account is off, and
an old message that must not bring an erased name back.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import test_gap_events as events
import test_gaps_receive as receive
import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    NetworkPerson,
    NetworkPersonId,
    PublicationState,
    Visibility,
)
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.storage.ports import CouldNotTell
from test_private_approval import ready, run  # noqa: F401  (the module fixture)

_PUBLIC_REPLY = "conversations.public_reply"


def _earlier(minutes: int = 60) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=minutes)


def _off(ready, world):
    return ready.migrator.execute(
        f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")


async def _blocked(ready, world, who: str = "p1") -> str:
    return await ready.migrator.fetch_text(
        "select blocked_us::text || ':' || (deleted_on_network_at is not null)::text "
        f"from conv_people where account_id = '{world.account.id}' "
        f"and external_user_id = '{who}'")


def _block(at: datetime, kind: str = "made.block"):
    return inbound._message(f"{kind}-{new_id()}", kind=kind, text="", at=at)


# -- 3: a block outlives a deletion ------------------------------------------


@pytest.mark.parametrize("order", ["deleted-first", "blocked-first", "blocked-last"])
def test_a_block_stays_with_the_person_who_returns(ready, order) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        start = _earlier()
        gone = receive._gone(at=start + timedelta(minutes=1))
        block = _block(start + timedelta(minutes=2))
        back = receive._said("m2", "hello again", at=start + timedelta(minutes=3), private=False)
        await inbound._deliver(world, receive._said("m1", at=start, private=False))
        steps = {
            "deleted-first": (gone, block, back),
            "blocked-first": (block, gone, back),
            "blocked-last": (gone, back, block),
        }[order]
        for item in steps:
            await inbound._deliver(world, item)
        assert await _blocked(ready, world) == "true:false"
        # An unblock older than the block clears nothing; a newer one does.
        await inbound._deliver(world, _block(start + timedelta(seconds=90), "made.unblock"))
        assert await _blocked(ready, world) == "true:false"
        await inbound._deliver(world, _block(start + timedelta(minutes=5), "made.unblock"))
        assert await _blocked(ready, world) == "false:false"

    run(body())


# -- 4: a public request to stop that arrives early ---------------------------


def _stop(answers: str, who: str = "p1"):
    return replace(
        inbound._message(f"stop-{new_id()}", text="stop", person=who, kind=_PUBLIC_REPLY),
        in_reply_to_external_id=answers)


async def _early(ready, world):
    """A post on its way, and a request to stop that answers an id nobody holds yet."""
    pending = await events._publication(world, None)
    await inbound._deliver(world, _stop("ours-9"))
    person = await world.store.find_person(world.ctx, world.account.id, "p1")
    return pending, person.id


async def _closed(world, person_id) -> str | None:
    return await FlowService._person_closed(
        SimpleNamespace(_conversations=world.store), world.ctx, person_id)


async def _kept(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select count(*)::text from conv_opt_out_reports "
        f"where account_id = '{world.account.id}'")


@pytest.mark.parametrize("off", [False, True], ids=["on", "off"])
def test_an_early_stop_is_applied_when_the_post_takes_its_id(ready, off) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        pending = await events._publication(world, None)
        if off:
            await _off(ready, world)
        await inbound._deliver(world, _stop("ours-9"))
        await world.store.set_publication_state(
            world.ctx, pending, PublicationState.PUBLISHED, "ours-9", "")
        assert await events._tags(ready, world) == "never_reply"
        assert await _kept(ready, world) == "0"

    run(body())


def test_nothing_is_sent_while_the_answered_post_is_unknown(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        pending, person = await _early(ready, world)
        assert await events._tags(ready, world) == ""
        with pytest.raises(CouldNotTell):
            await _closed(world, person)
        await world.store.set_publication_state(
            world.ctx, pending, PublicationState.OUTCOME_UNKNOWN, None, "")
        with pytest.raises(CouldNotTell):
            await _closed(world, person)
        # Another id: the post answered was not this one.
        await world.store.set_publication_state(
            world.ctx, pending, PublicationState.PUBLISHED, "ours-1", "")
        assert await _closed(world, person) is None
        assert await events._tags(ready, world) == ""

    run(body())


def test_an_early_stop_with_nothing_on_its_way_holds_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        await inbound._deliver(world, _stop("someone-elses"))
        person = await world.store.find_person(world.ctx, world.account.id, "p1")
        # A post made after the request cannot be the one it answered.
        await events._publication(world, None)
        assert await _closed(world, person.id) is None

    run(body())


def test_an_early_stop_ends_after_thirty_days(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        pending, person = await _early(ready, world)
        await ready.migrator.execute(
            "update conv_opt_out_reports set reported_at = now() - interval '31 days' "
            f"where account_id = '{world.account.id}'")
        assert await _closed(world, person) is None
        await world.store.set_publication_state(
            world.ctx, pending, PublicationState.PUBLISHED, "ours-9", "")
        assert await events._tags(ready, world) == ""

    run(body())


def test_an_early_stop_and_the_id_written_at_once(ready) -> None:  # noqa: F811
    async def body() -> None:
        import asyncio

        world = await receive._world(ready)
        posts = [await events._publication(world, None) for _ in range(6)]

        async def write(number, post) -> None:
            await world.store.set_publication_state(
                world.ctx, post, PublicationState.PUBLISHED, f"race-{number}", "")

        async def ask(number) -> None:
            await world.store.honour_reports(
                world.ctx, world.account.id, (_stop(f"race-{number}", f"r{number}"),))

        await asyncio.gather(*(
            step for number, post in enumerate(posts)
            for step in (write(number, post), ask(number))
        ))
        assert [await events._tags(ready, world, f"r{n}") for n in range(6)] == ["never_reply"] * 6

    run(body())


def test_a_stop_that_arrives_while_a_reply_leaves_holds_it(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, True, "r6-early")
        store = world.flows._conversations
        person = await store.get_person(world.ctx, world.interaction.person_id)
        account = SimpleNamespace(id=world.account_id)
        earlier = await events._publication(
            SimpleNamespace(store=store, ctx=world.ctx, account=account), None)
        stop = replace(_stop("ours-9"), external_user_id=person.external_user_id)
        record = store.record_publication

        async def recorded(ctx, publication):
            found = await record(ctx, publication)
            await store.honour_reports(ctx, world.account_id, (stop,))
            return found

        store.record_publication = recorded
        try:
            with pytest.raises(CouldNotTell):
                await repair._route_automatic(world, "flows.send_private")
        finally:
            del store.record_publication
        assert world.sender.sent == []
        await store.set_publication_state(
            world.ctx, earlier, PublicationState.PUBLISHED, "ours-9", "")
        closed = await store.get_person(world.ctx, person.id)
        assert "never_reply" in closed.tags

    run(body())


# -- 5: one classifier for every path -----------------------------------------


def test_a_private_kind_reported_public_opts_out_while_the_account_is_off(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        await _off(ready, world)
        item = inbound._message("m1", text="stop", kind="conversations.private_message")
        assert item.visibility is Visibility.PUBLIC
        await inbound._deliver(world, item)
        assert await events._tags(ready, world) == "never_reply"

    run(body())


# -- 6: an old observation brings no erased name back --------------------------

_HANDLES = (
    "select coalesce(string_agg(distinct h.handle, ',' order by h.handle), '') "
    "from conv_handles h join conv_people p on p.id = h.person_id "
    "where p.account_id = '{account}'")


def _person(world, at: datetime | None) -> NetworkPerson:
    return NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=world.account.id,
        network=world.account.network, external_user_id="p1", handle="ann",
        display_name="Ann", first_seen=at, last_seen=at)


@pytest.mark.parametrize("path", ["intake", "observe", "upsert"])
def test_an_old_observation_renames_nobody_after_a_deletion(ready, path) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        start = _earlier()
        await inbound._deliver(world, receive._said("m1", at=start))
        await inbound._deliver(world, receive._gone(at=start + timedelta(minutes=1)))
        await inbound._deliver(
            world, replace(receive._said("m3", "hello again"), handle="bea", display_name="Bea"))
        if path == "intake":
            await inbound._deliver(world, receive._said("late", at=start))
        else:
            write = getattr(world.store, f"{path}_person")
            await write(world.ctx, _person(world, start))
            # With no time at all, it counts as old.
            await write(world.ctx, _person(world, None))
        assert await receive._rows(
            ready, world, receive._PEOPLE.replace("{who}", "p1")) == "p1:bea:Bea:"
        assert await receive._rows(ready, world, _HANDLES) == "bea"

    run(body())


def test_an_opted_out_person_takes_no_name_again(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        start = _earlier()
        await inbound._deliver(world, receive._said("m1", "stop", at=start))
        await inbound._deliver(world, receive._gone(at=start + timedelta(minutes=1)))
        await inbound._deliver(world, receive._said("m2", "hello again"))
        await world.store.observe_person(world.ctx, _person(world, datetime.now(timezone.utc)))
        assert await receive._rows(
            ready, world, receive._PEOPLE.replace("{who}", "p1")) == "p1:::never_reply"
        assert await receive._rows(ready, world, _HANDLES) == ""

    run(body())
