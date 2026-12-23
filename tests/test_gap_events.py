"""Events a platform sends after the fact, on Postgres: a send it could not
deliver, our own post deleted, an opt-out word, and an edited message.

The adapter is made up and names no platform.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazmax.kernel.errors import PolicyRefused
from kazmax.kernel.ids import new_id
from kazmax.modules.conversations.ports import (
    EventEffect,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    PlatformEvent,
    Publication,
    PublicationId,
    PublicationState,
    Visibility,
)
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


class _Net(inbound._Net):
    """The made-up adapter, with a kind for a delivery that failed."""

    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**inbound._Net.EVENT_EFFECTS, "made.failed": EventEffect.DELIVERY_FAILED}


async def _world(ready, mode: str = "webhook"):
    world = await inbound._world(ready, mode)
    world.adapter = world.host._registry.adapter = _Net()
    return world


def _failed(external: str, reason: str = "the number is not on the platform"):
    return inbound._message(external, kind="made.failed", text=reason)


async def _publication(world, external: str | None, state=PublicationState.PUBLISHED):
    """One of our own publications, written as a send writes it: first pending."""
    publication = Publication(
        id=PublicationId(new_id()), account_id=world.account.id, action="conversations.reply",
        state=PublicationState.PENDING, created_at=datetime.now(timezone.utc),
    )
    await world.store.record_publication(world.ctx, publication)
    if external is not None:
        await world.store.set_publication_state(world.ctx, publication.id, state, external, "")
    return publication.id


async def _found(world, publication_id) -> tuple[str, str]:
    stored = await world.store.get_publication(world.ctx, publication_id)
    return stored.state.value, stored.detail


async def _told(ready, ctx) -> int:
    return int(await ready.migrator.fetch_text(
        "select count(*)::text from domain_events where event_type = 'flows.run_refused' "
        f"and tenant_id = '{ctx.tenant_id}'"))


# -- A: a delivery that failed after the platform accepted the send -----------


def test_a_reported_failure_marks_the_publication_and_tells_staff_once(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        sent = await _publication(world, "out-1")
        await inbound._deliver(world, _failed("out-1"))
        assert await _found(world, sent) == ("failed", "the number is not on the platform")
        assert await _told(ready, world.ctx) == 1
        # The same report again changes nothing and tells nobody.
        await inbound._deliver(world, _failed("out-1", "another wording"))
        assert await _found(world, sent) == ("failed", "the number is not on the platform")
        assert await _told(ready, world.ctx) == 1
        # An answer about the send that arrives later does not undo it.
        await world.store.set_publication_state(
            world.ctx, sent, PublicationState.PUBLISHED, "out-1", "")
        assert await _found(world, sent) == ("failed", "the number is not on the platform")
        assert world.flows.ran == []
        found = await world.store.publication_by_external_id(
            world.ctx, world.account.id, "out-1")
        assert found is not None and found.id == sent

    run(body())


def test_a_report_for_an_id_we_never_published_changes_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        other = await _publication(world, "out-1")
        await inbound._deliver(world, _failed("never-ours"))
        assert await _found(world, other) == ("published", "")
        assert await _told(ready, world.ctx) == 0
        assert await world.store.publication_by_external_id(
            world.ctx, world.account.id, "never-ours") is None

    run(body())


def test_a_report_that_arrives_before_the_publication_is_written(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        pending = await _publication(world, None)
        await inbound._deliver(world, _failed("out-2"))
        assert await _told(ready, world.ctx) == 0
        await world.store.set_publication_state(
            world.ctx, pending, PublicationState.PUBLISHED, "out-2", "")
        assert await _found(world, pending) == ("failed", "the number is not on the platform")
        assert await _told(ready, world.ctx) == 1
        assert await ready.migrator.fetch_text(
            "select reason from conv_delivery_reports where "
            f"account_id = '{world.account.id}' and external_id = 'out-2'") == ""

    run(body())


def test_a_report_and_its_publication_written_at_once(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        publications = [await _publication(world, None) for _ in range(8)]

        async def write(number, publication):
            await world.store.set_publication_state(
                world.ctx, publication, PublicationState.PUBLISHED, f"race-{number}", "")

        async def report(number):
            await world.store.apply_events(world.ctx, world.account.id, (PlatformEvent(
                effect=EventEffect.DELIVERY_FAILED, external_id=f"race-{number}",
                occurred_at=datetime.now(timezone.utc), detail="refused",
            ),))

        await asyncio.gather(*(
            step for number, publication in enumerate(publications)
            for step in (write(number, publication), report(number))
        ))
        assert [await _found(world, item) for item in publications] == [("failed", "refused")] * 8
        assert await _told(ready, world.ctx) == 8

    run(body())


def test_a_failed_delivery_of_a_sent_reply_leaves_the_journal_and_is_not_resent(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, True, "gap-undelivered")
        await repair._route_automatic(world, "flows.send_private")
        sent = len(world.sender.sent)
        assert sent == 1
        external = await ready.migrator.fetch_text(
            f"select external_id from conv_publications where account_id = '{world.account_id}'")
        await world.flows._conversations.apply_events(world.ctx, world.account_id, (PlatformEvent(
            effect=EventEffect.DELIVERY_FAILED, external_id=external,
            occurred_at=datetime.now(timezone.utc), detail="not delivered",
        ),))
        assert await ready.migrator.fetch_text(
            "select p.state || '|' || p.detail || '|' || j.status from conv_publications p "
            "join effect_journal j on j.id = p.effect_id "
            f"where p.account_id = '{world.account_id}'") == "failed|not delivered|done"
        assert await ready.migrator.fetch_text(
            "select count(*)::text || '|' || coalesce(max(payload->>'run_id'), '') "
            "from domain_events where event_type = 'flows.run_refused' "
            f"and tenant_id = '{world.ctx.tenant_id}'"
        ) == "1|" + await ready.migrator.fetch_text(
            f"select id::text from flow_runs where tenant_id = '{world.ctx.tenant_id}'")
        await world.flows._resume_completed(world.ctx)
        assert len(world.sender.sent) == sent

    run(body())


def test_a_deletion_of_our_own_post_marks_its_publication(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        sent = await _publication(world, "out-3")
        await inbound._deliver(world, inbound._unsend("out-3"))
        assert (await _found(world, sent))[0] == "deleted"
        await world.store.set_publication_state(
            world.ctx, sent, PublicationState.PUBLISHED, "out-3", "")
        assert (await _found(world, sent))[0] == "deleted"
        # Reported before the publication had the id.
        late = await _publication(world, None)
        await inbound._deliver(world, inbound._unsend("out-4"))
        await world.store.set_publication_state(
            world.ctx, late, PublicationState.PUBLISHED, "out-4", "")
        assert (await _found(world, late))[0] == "deleted"

    run(body())


# -- D: an opt-out word in a private message is recorded by the core ----------


def _private(external: str, text: str, **more):
    return replace(
        inbound._message(external, text=text, kind="conversations.private_message", **more),
        visibility=Visibility.PRIVATE,
    )


async def _tags(ready, world, person: str = "p1") -> str:
    return await ready.migrator.fetch_text(
        "select array_to_string(tags, ',') from conv_people "
        f"where account_id = '{world.account.id}' and external_user_id = '{person}'")


@pytest.mark.parametrize("text", [
    "STOP", "Unsubscribe me please", "إِيقَاف", "توقف، لا أريد", "ｃａｎｃｅｌ",
])
def test_an_opt_out_word_in_a_private_message_is_recorded(ready, text) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, _private("dm1", text))
        assert await _tags(ready, world) == "never_reply"
        # The same message again records nothing twice.
        await inbound._deliver(world, _private("dm1", text))
        assert await _tags(ready, world) == "never_reply"

    run(body())


@pytest.mark.parametrize("item", [
    _private("dm2", "please do not stop"),
    _private("dm3", "stopwatch"),
    inbound._message("m4", text="stop"),
], ids=["inside-a-sentence", "longer-word", "public"])
def test_what_is_not_an_opt_out_records_none(ready, item) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, item)
        assert await _tags(ready, world) == ""

    run(body())


def test_the_organisations_own_words_are_added_and_never_replace_the_floor(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await world.store.add_opt_out_words(world.ctx, ("Basta", "كَفَى", "  "))
        await world.store.add_opt_out_words(world.ctx, ("basta", "stop"))
        assert await world.store.opt_out_words(world.ctx) == ("Basta", "stop", "كَفَى")
        await inbound._deliver(
            world, _private("a", "BASTA!", person="a"), _private("b", "كفى", person="b"))
        assert await _tags(ready, world, "a") == "never_reply"
        assert await _tags(ready, world, "b") == "never_reply"
        await world.store.remove_opt_out_words(world.ctx, ("basta", "stop"))
        await inbound._deliver(
            world, _private("c", "basta", person="c"), _private("d", "stop", person="d"))
        assert await _tags(ready, world, "c") == ""
        assert await _tags(ready, world, "d") == "never_reply"
        # Another organisation has its own list.
        other, _store = await inbound._org(ready)
        assert await world.store.opt_out_words(other) == ()

    run(body())


def test_an_opt_out_sent_while_the_account_is_not_taking_in_is_still_recorded(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await inbound._deliver(world, _private("dm5", "stop"), _private("dm6", "hi", person="p2"))
        assert await _tags(ready, world) == "never_reply"
        assert await ready.migrator.fetch_text(
            "select count(*)::text || '|' || (select count(*)::text from conv_people "
            f"where account_id = '{world.account.id}') from conv_interactions "
            f"where account_id = '{world.account.id}'") == "0|1"

    run(body())


def test_after_an_opt_out_no_private_message_is_sent(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, True, "gap-optout")
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        person = await store.get_person(world.ctx, world.person_id)
        now = datetime.now(timezone.utc)
        await store.advance_intake(world.ctx, IntakeCursor(
            id=new_id(), account_id=account.id, stream="gap", receive_via=IntakeReceive.POLLING,
        ), (Interaction(
            id=InteractionId(new_id()), account_id=account.id, network=account.network,
            kind="conversations.private_message", external_id="gap-stop",
            visibility=Visibility.PRIVATE, occurred_at=now, received_at=now,
            person_id=person.id, text="stop", text_expires_at=now + timedelta(days=1),
        ),))
        with pytest.raises(PolicyRefused):
            await private._send(world)
        assert world.sender.sent == []

    run(body())
