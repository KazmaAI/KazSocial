"""Events a platform sends after the fact, on Postgres: a send it could not
deliver, our own post deleted, an opt-out word, and an edited message.

The adapter is made up and names no platform.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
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
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.runtime.services.host import Host
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


class _Net(inbound._Net):
    """The made-up adapter, with a kind for a delivery that failed."""

    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**inbound._Net.EVENT_EFFECTS, "made.failed": EventEffect.DELIVERY_FAILED}


async def _world(ready, mode: str = "webhook"):
    world = await inbound._world(ready, mode)
    adapter = _Net()
    adapter.names = world.adapter.names
    world.adapter = world.host._registry.adapter = adapter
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
    inbound._message("m4", text="stop", kind="conversations.public_reply"),
], ids=["inside-a-sentence", "longer-word", "public-not-to-us"])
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


# -- E: an edited message ------------------------------------------------------


def _edit(external: str, text: str, *, at=None, **more):
    return inbound._message(
        external, text=text, edited_at=at or datetime.now(timezone.utc), **more)


async def _words(ready, world, external: str) -> str:
    return await ready.migrator.fetch_text(
        "select i.text || '|' || i.revision::text || '|' || w.status from conv_interactions i "
        "join conv_intake_work w on w.interaction_id = i.id "
        f"where i.account_id = '{world.account.id}' and i.external_id = '{external}'")


def test_an_edit_replaces_the_words_and_queues_the_message_again(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, inbound._message("m1", text="old words"))
        await inbound._drain(world)
        assert await _words(ready, world, "m1") == "old words|0|done"
        first = datetime.now(timezone.utc)
        await inbound._deliver(world, _edit("m1", "new words", at=first))
        assert await _words(ready, world, "m1") == "new words|1|pending"
        await inbound._drain(world)
        assert len(world.flows.ran) == 2
        # The same edit again, an older one and one by another person change nothing.
        for item in (
            _edit("m1", "new words", at=first),
            _edit("m1", "older words", at=first - timedelta(seconds=5)),
            _edit("m1", "not theirs", person="p9"),
        ):
            await inbound._deliver(world, item)
            assert await _words(ready, world, "m1") == "new words|1|done"
        # A later edit of the same words answers nothing again.
        await inbound._deliver(world, _edit("m1", "new words"))
        assert await _words(ready, world, "m1") == "new words|1|done"

    run(body())


def test_an_edit_of_an_unknown_message_is_a_new_message(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, _edit("m2", "final words"))
        assert await _words(ready, world, "m2") == "final words|0|pending"
        # The original arriving late does not bring the old words back.
        await inbound._deliver(world, inbound._message("m2", text="first words"))
        assert await _words(ready, world, "m2") == "final words|0|pending"

    run(body())


def test_an_edit_while_the_work_is_claimed_runs_it_again_afterwards(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, inbound._message("m3", text="old words"))
        claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        await inbound._deliver(world, _edit("m3", "new words"))
        assert await _words(ready, world, "m3") == "new words|1|claimed"
        assert await world.store.claim_intake_work(world.ctx, world.account.id, ()) is None
        assert await world.store.finish_intake_work(world.ctx, claim)
        assert await _words(ready, world, "m3") == "new words|1|pending"
        claim = await world.store.claim_intake_work(world.ctx, world.account.id, ())
        assert await world.store.finish_intake_work(world.ctx, claim)
        assert await _words(ready, world, "m3") == "new words|1|done"

    run(body())


def test_an_edit_not_taken_in_keeps_no_words(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _world(ready)
        await inbound._deliver(world, inbound._message("m4", text="old words"))
        await ready.migrator.execute(
            f"update conv_accounts set status = 'disconnected' where id = '{world.account.id}'")
        await inbound._deliver(world, _edit("m4", "new words"))
        assert await _words(ready, world, "m4") == "|1|cancelled"

    run(body())


async def _edit_in(world, text: str) -> None:
    """The person edits the message of a matrix world."""
    store = world.flows._conversations
    original = await store.get_interaction(world.ctx, world.interaction.id)
    now = datetime.now(timezone.utc)
    await store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=original.account_id, stream="gap",
        receive_via=IntakeReceive.POLLING,
    ), (replace(
        original, id=InteractionId(new_id()), text=text, edited_at=now, received_at=now,
        text_expires_at=None if original.visibility is Visibility.PUBLIC
        else now + timedelta(days=1),
    ),))


@pytest.mark.parametrize("name", ["public-reply", "private-reply"])
def test_an_edit_supersedes_a_waiting_approval_and_answers_again(ready, name) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._asking_world(ready, name, f"gap-edit-{name}")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        old = await private._run_of(world)
        (request,) = world.desk.requests
        await repair._matrix_approve(world, request)
        await _edit_in(world, "Other words.")
        # Approved, but for words that are gone: never sent.
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert await ready.migrator.fetch_text(
            "select state || '|' || (superseded_at is not null)::text from conv_drafts "
            f"where id = '{world.draft_id}'") == "discarded|true"
        assert (await private._run_of(world)).status.value == "refused"
        assert len(await private._told(world, old.id)) == 1
        with pytest.raises(PolicyRefused):
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        # The new words are drafted, approved and sent once.
        await repair._route_automatic(
            world, "flows.send_private" if name == "private-reply" else "flows.answer")
        (_first, second) = world.desk.requests
        world.label += "-again"
        await repair._matrix_approve(world, second)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["A drafted reply."]

    run(body())


def test_an_edit_while_the_draft_is_written_sends_nothing_from_it(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, False, "gap-edit-racing")
        drafting = world.flows._drafting

        class _Edits:
            async def draft_reply(self, ctx, request):
                world.flows._drafting = drafting
                await _edit_in(world, "Other words.")
                return await drafting.draft_reply(ctx, request)

        world.flows._drafting = _Edits()
        await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []
        # The refused answer holds nothing: the new words are answered.
        await world.flows.run(world.ctx, world.interaction.id)
        assert world.sender.sent == ["A drafted reply."]

    run(body())


def test_an_edit_of_an_answered_message_gets_no_second_reply(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._sending_world(ready, False, "gap-edit-answered")
        await repair._route_automatic(world, "flows.answer")
        await _edit_in(world, "Other words.")
        await world.flows.run(world.ctx, world.interaction.id)
        assert world.sender.sent == ["A drafted reply."]

    run(body())


def test_the_worker_hands_an_edited_message_to_the_flows_again(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await private._asking_world(ready, "public-reply", "gap-edit-worker")
        await world.flows._store.create_flow(world.ctx, Flow(
            id=FlowId(new_id()), name="answer", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.answer",
            approval=FlowApproval.AUTOMATIC,
        ))
        host = Host(SimpleNamespace(), world.flows._conversations, world.flows)
        await host.drain(world.ctx, world.account_id, budget_s=None)
        assert len(world.desk.requests) == 1
        await _edit_in(world, "Other words.")
        await host.drain(world.ctx, world.account_id, budget_s=None)
        assert len(world.desk.requests) == 2
        # Claimed again with nothing changed, it starts nothing more.
        await ready.migrator.execute(
            "update conv_intake_work set status = 'pending' "
            f"where interaction_id = '{world.interaction.id}'")
        await host.drain(world.ctx, world.account_id, budget_s=None)
        assert len(world.desk.requests) == 2
        world.label += "-again"
        await repair._matrix_approve(world, world.desk.requests[1])
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["A drafted reply."]

    run(body())
