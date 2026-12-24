"""Round seven: the send path. Findings 1 to 5 of the review of 80caf4c9.

Each test states the failure the review names.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import test_gap_events as events
import test_gaps_receive as receive
import test_inbound_events as inbound
import test_private_approval as private
import test_round4_send as late
import test_round6_people as people
import test_round6b_send as send
import test_runtime_repair as repair
from kazsocial.kernel.context import Actor, ActorKind
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.conversations.ports import ProposedAction, PublicationState
from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
from kazsocial.modules.governor.ports import UseKind
from kazsocial.modules.storage.ports import CouldNotTell
from test_private_approval import ready, run  # noqa: F401  (the module fixture)


def _on_record(world, step) -> None:
    """*step* happens after the decision and before the last checks of the send."""
    store = world.flows._conversations
    record = store.record_publication

    async def recorded(ctx, publication):
        found = await record(ctx, publication)
        del store.record_publication
        await step()
        return found

    store.record_publication = recorded


async def _expires(world, interval: str) -> None:
    await world.ready.migrator.execute(
        f"update approval_requests set expires_at = now() + interval '{interval}' "
        f"where tenant_id = '{world.tenant}'"
    )


async def _proposed(world):
    draft = await world.store.get_draft(world.ctx, world.draft_id)
    version = (await world.store.versions(world.ctx, world.draft_id))[-1]
    return draft, version, ProposedAction(
        action=draft.action, account_id=world.interaction.account_id,
        interaction_id=world.interaction.id, person_id=world.interaction.person_id,
        text=version.text, draft_id=draft.id, draft_version=version.number,
    )


# -- 1: an approval that ran out never permits ---------------------------------------


def test_an_expired_approval_with_no_waiting_run_is_not_used(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r7-ran-out-card")
        draft, version, proposed = await _proposed(world)
        # A card opened and approved with no run of a flow waiting for it.
        request = await world.desk.open_request(
            world.ctx, world.interaction, draft, version, proposed)
        await repair._matrix_approve(world, request)
        await private._expire(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        # A person is asked again, under a new request.
        waiting = await private._run_of(world)
        assert waiting.status.value == "waiting_for_approval"
        state = await world.flows._waiting(world.ctx, waiting)
        assert str(state.request_id) != str(request)

    run(scenario())


def test_the_governor_gives_no_permit_for_an_expired_approval(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r7-ran-out-permit")
        parts = await repair._matrix_waiting(world)
        await repair._matrix_approve(world, parts.request)
        allowed = await world.governor.decide(
            world.ctx, parts.proposed, UseKind.MENTION, requires_approval=True)
        assert allowed.outcome is GovernorOutcome.ALLOW
        await private._expire(world)
        with pytest.raises(PolicyRefused):
            await world.governor.permit(world.ctx, allowed.id)
        again = await world.governor.decide(
            world.ctx, parts.proposed, UseKind.MENTION, requires_approval=True)
        assert again.outcome is GovernorOutcome.ASK
        stopped = await world.governor.recheck(
            world.ctx, parts.proposed, UseKind.MENTION, allowed.id, requires_approval=True)
        assert stopped is not None and stopped.outcome is GovernorOutcome.DENY

    run(scenario())


def test_a_claimed_approval_that_ran_out_is_not_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r7-ran-out-claimed")
        world.after_claim = private._expire
        await repair._route_recovered(world)
        assert world.sender.sent == []
        ended = await private._run_of(world)
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert "expired" in told, told

    run(scenario())


def test_an_approval_that_runs_out_on_the_way_stops_a_direct_send(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r7-ran-out-handoff")
        draft, version, proposed = await _proposed(world)
        request = await world.desk.open_request(
            world.ctx, world.interaction, draft, version, proposed)
        await repair._matrix_approve(world, request)
        _on_record(world, lambda: private._expire(world))
        result = await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        assert result.outcome is Outcome.REFUSED and "expired" in result.detail, result

    run(scenario())


def test_a_permit_ends_no_later_than_its_approval(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r7-ran-out-bound")
        left: list = []
        reply = world.sender.reply

        async def seen(ctx, permit, account_id, target, content):
            left.append((permit.expires_at - datetime.now(timezone.utc)).total_seconds())
            return await reply(ctx, permit, account_id, target, content)

        world.sender.reply = seen
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

        async def soon(world) -> None:
            await _expires(world, "20 seconds")

        await private._approve_and_resume(world, soon)
        assert len(left) == 1 and left[0] <= 21, left

    run(scenario())


# -- 2: no third draft while the second may still land --------------------------------


def test_no_draft_is_sent_while_another_drafts_attempt_may_land(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r7-third")
        given: list = []
        during: list = []
        real = world.sender.reply
        second = await send._second_draft(world, "Second wording.")
        third = await send._second_draft(world, "Third wording.")
        fourth = await send._second_draft(world, "Fourth wording.")

        async def reply(ctx, permit, account_id, target, content):
            given.append(content.text)
            if len(given) == 1:
                return EffectResult(
                    Outcome.REFUSED, content.extras["effect_id"],
                    detail="The platform said no. رفضت المنصة.")
            if content.text != "Second wording.":
                return await real(ctx, permit, account_id, target, content)
            # The worker lost its lease and the platform was asked: "absent".
            effect_id = content.extras["effect_id"]
            await late._age(world, effect_id, "started_at")
            account = await world.flows._conversations.get_account(ctx, account_id)
            await world.flows._apply_reconciliation(
                ctx, effect_id, account_id, str(account.network),
                EffectResult(Outcome.REFUSED, effect_id), checked_by="test")
            # Two late workers at once, while the second draft is still on its way.
            during.extend(await asyncio.gather(
                send._reply(world, third), send._reply(world, fourth),
                return_exceptions=True))
            return await real(ctx, permit, account_id, target, content)

        world.sender.reply = reply
        assert (await send._reply(world, world.draft_id)).outcome is Outcome.REFUSED
        assert (await send._reply(world, second)).outcome is Outcome.DONE
        assert given == ["First wording.", "Second wording."], (given, during)
        # It landed, and stays the answer.
        await send._reply(world, third)
        assert given == ["First wording.", "Second wording."]

    run(scenario())


# -- 3: a suspended member passes no closed circuit -----------------------------------


async def _member(ready, label: str):  # noqa: F811
    world = await private._sending_world(ready, False, label)
    await private._set(world, "closed", "governor.circuit.default")
    member = await repair._reviewer(ready, world.tenant, f"asker-{label}")
    return world, member, replace(world.ctx, actor=Actor(ActorKind.MEMBER, member))


async def _suspend(world, member) -> None:
    await world.ready.migrator.execute(
        f"update members set status = 'suspended' where id = '{member}'")


def test_an_active_member_passes_a_closed_circuit(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, _member_id, asking = await _member(ready, "r7-active")
        await world.flows.reply_now(asking, world.interaction.id, world.draft_id)
        assert world.sender.sent == ["First wording."]

    run(scenario())


@pytest.mark.parametrize("when", ["before", "on-the-way"])
def test_a_suspended_member_passes_no_closed_circuit(ready, when) -> None:  # noqa: F811
    async def scenario() -> None:
        world, member, asking = await _member(ready, f"r7-gone-{when}")
        if when == "before":
            await _suspend(world, member)
        else:
            _on_record(world, lambda: _suspend(world, member))
        with contextlib.suppress(PolicyRefused):
            await world.flows.reply_now(asking, world.interaction.id, world.draft_id)
        assert world.sender.sent == []

    run(scenario())


# -- 4: a request to stop that waits for an outcome holds the last read ---------------


def test_an_early_stop_that_lands_before_the_last_read_holds_the_send(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r7-early")
        store = world.flows._conversations
        person = await store.get_person(world.ctx, world.interaction.person_id)
        account = SimpleNamespace(id=world.account_id)
        earlier = await events._publication(
            SimpleNamespace(store=store, ctx=world.ctx, account=account), None)
        stop = replace(people._stop("ours-9"), external_user_id=person.external_user_id)
        asked = world.flows._changed_meanwhile

        async def then_stop(*args):
            found = await asked(*args)
            del world.flows._changed_meanwhile
            await store.honour_reports(world.ctx, world.account_id, (stop,))
            return found

        world.flows._changed_meanwhile = then_stop
        with pytest.raises(CouldNotTell):
            await repair._route_automatic(world, "flows.send_private")
        assert world.sender.sent == []
        # Held, not ended: the post turns out to be another one, and the reply leaves.
        await store.set_publication_state(
            world.ctx, earlier, PublicationState.PUBLISHED, "ours-1", "")
        await repair._route_automatic(world, "flows.send_private")
        assert world.sender.sent == ["A drafted reply."]

    run(scenario())


# -- 5: a post that went out without an id keeps a request to stop --------------------


async def _without_id(world, publication_id) -> None:
    await world.store.set_publication_state(
        world.ctx, publication_id, PublicationState.PUBLISHED, None, "")


@pytest.mark.parametrize("order", ["stop-first", "published-first"])
def test_a_stop_is_kept_when_the_post_went_out_without_an_id(ready, order) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        posted = await events._publication(world, None)
        if order == "published-first":
            await _without_id(world, posted)
        await inbound._deliver(world, people._stop("unknown-to-us"))
        if order == "stop-first":
            await _without_id(world, posted)
        assert await events._tags(ready, world) == "never_reply"
        assert await people._kept(ready, world) == "0"

    run(body())


def test_a_stop_to_another_post_changes_nothing_when_every_post_has_its_id(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await receive._world(ready)
        await events._publication(world, "ours-1")
        await inbound._deliver(world, people._stop("someone-elses"))
        assert await events._tags(ready, world) == ""

    run(body())
