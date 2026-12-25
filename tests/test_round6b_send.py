"""Round six, second pass: the send path.

Each test states the failure the review names (send-0 to send-11).
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

import test_private_approval as private
import test_round6_quiet as quiet
import test_runtime_repair as repair
from kazsocial.kernel.context import Actor, ActorKind
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    Draft, DraftId, DraftState, DraftVersion, IntakeCursor, IntakeReceive, Interaction,
    InteractionId, ProposedAction, Visibility,
)
from kazsocial.modules.governor.adapters.postgres import PostgresCircuitStore
from kazsocial.modules.governor.ports import (
    Circuit, CircuitId, CircuitMode, ClosedResponse, CrisisLevel, TrustLevel, UseKind,
)
from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
from kazsocial.modules.storage.ports import CouldNotTell, NotYet
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _second_draft(world, text: str) -> DraftId:
    draft_id = DraftId(new_id())
    now = datetime.now(timezone.utc)
    await world.store.create_draft(world.ctx, Draft(
        id=draft_id, account_id=world.interaction.account_id, action=world.action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=world.interaction.id,
        conversation_id=world.conversation_id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text=text, language="en",
        written_at=now, by_agent=True,
    ))
    return draft_id


def _refuses_first(world) -> list:
    """The platform refuses the first text for good. Returns every text it was given."""
    given: list = []
    send = world.sender.reply

    async def reply(ctx, permit, account_id, target, content):
        given.append(content.text)
        if len(given) == 1:
            return EffectResult(
                Outcome.REFUSED, content.extras["effect_id"],
                detail="The platform said no. رفضت المنصة.",
            )
        return await send(ctx, permit, account_id, target, content)

    world.sender.reply = reply
    return given


def _reply(world, draft_id):
    return world.flows.reply_now(world.ctx, world.interaction.id, draft_id)


async def _scalar(world, statement: str) -> str:
    return str(await world.ready.migrator.fetch_text(statement))


# -- send-0: a second draft goes out when the first certainly did not ----------------


@pytest.mark.parametrize("text", ["Second wording.", "First wording."], ids=["new", "same-words"])
def test_a_second_draft_goes_out_after_the_first_was_refused(ready, text) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, f"r6b-second-{len(text)}")
        given = _refuses_first(world)
        first = await _reply(world, world.draft_id)
        assert first.outcome is Outcome.REFUSED
        # The same draft again reads its own stored refusal: nothing is sent twice.
        again = await _reply(world, world.draft_id)
        assert again.outcome is Outcome.REFUSED and len(given) == 1
        second = await _second_draft(world, text)
        assert (await _reply(world, second)).outcome is Outcome.DONE
        assert given == ["First wording.", text]
        # What went out stays the answer: no draft is sent after it.
        assert (await _reply(world, second)).outcome is Outcome.DONE
        assert (await _reply(world, world.draft_id)).outcome is not Outcome.UNKNOWN
        third = await _second_draft(world, "Third wording.")
        await _reply(world, third)
        assert given == ["First wording.", text]

    run(scenario())


def test_an_approved_second_draft_is_sent_and_recorded(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-second-approved")
        given = _refuses_first(world)
        await _reply(world, world.draft_id)
        await private._approve_and_resume(world)
        second = await _second_draft(world, "Second wording.")
        await _reply(world, second)
        request = world.desk.requests[-1]
        await repair._matrix_approve(replace_label(world, "again"), request)
        await world.flows._resume_completed(world.ctx)
        assert given == ["First wording.", "Second wording."]
        assert await _scalar(
            world, f"select (executed_at is not null)::text from approval_requests "
            f"where id = '{request}'",
        ) == "true"

    run(scenario())


def replace_label(world, suffix: str):
    """The same world under another label, so a second reviewer can be made."""
    world.label = f"{world.label}-{suffix}"
    return world


# -- send-1: an approved reply does not ask the flow's hours again --------------------


def test_an_approved_reply_of_an_automatic_flow_outlives_its_hours(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-hours")
        await private._set(world, "required", "governor.public_approval")
        world.desk = private._Desk(world)
        world.flows._approvals = world.desk
        await repair._route_automatic(world, "flows.answer")

        async def hours_over(world) -> None:
            await world.ready.migrator.execute(
                "update flows set active_timezone = 'UTC', "
                "active_from = (now() at time zone 'utc' + interval '2 hours')::time, "
                "active_until = (now() at time zone 'utc' + interval '3 hours')::time "
                f"where tenant_id = '{world.tenant}'"
            )

        await private._approve_and_resume(world, hours_over)
        assert world.sender.sent == ["A drafted reply."]

    run(scenario())


# -- send-2: a closed circuit judges who asked ----------------------------------------


async def _member_asks(ready, label: str):  # noqa: F811
    world = await private._asking_world(ready, "public-reply", label)
    await private._set(world, "closed", "governor.circuit.default")
    member = await repair._reviewer(ready, world.tenant, f"asker-{label}")
    asking = replace(world.ctx, actor=Actor(ActorKind.MEMBER, member))
    await world.flows.reply_now(asking, world.interaction.id, world.draft_id)
    return world, member


def test_a_members_approved_reply_passes_a_closed_circuit(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, _member = await _member_asks(ready, "r6b-closed")
        await private._approve_and_resume(world)  # the worker resumes as the system
        assert world.sender.sent == ["First wording."]

    run(scenario())


def test_a_member_who_is_gone_opens_no_closed_circuit(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, member = await _member_asks(ready, "r6b-closed-gone")

        async def gone(world) -> None:
            await world.ready.migrator.execute(
                f"update members set status = 'suspended' where id = '{member}'")

        await private._approve_and_resume(world, gone)
        assert world.sender.sent == []

    run(scenario())


# -- send-4: one interaction counts once against the daily limit ----------------------


async def _limit_one(world) -> None:
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        "insert into governor_circuits (id, tenant_id, account_id, use, mode, "
        f"per_person_per_day) values ('{new_id()}', '{world.tenant}', "
        f"'{world.account_id}', 'mention', 'open', 1);\nreset kazsocial.tenant_id;"
    )


def test_a_retry_is_not_counted_against_the_persons_limit(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-limit-retry")
        await _limit_one(world)
        calls = private._limited(world)
        with pytest.raises(NotYet):
            await _reply(world, world.draft_id)
        assert (await _reply(world, world.draft_id)).outcome is Outcome.DONE
        assert len(calls) == 2

    run(scenario())


def test_a_second_interaction_is_counted(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-limit-second")
        await _limit_one(world)
        now = datetime.now(timezone.utc)
        second = Interaction(
            id=InteractionId(new_id()), account_id=world.account_id,
            network=world.interaction.network, kind="conversations.mention",
            external_id=f"second-{world.label}", visibility=Visibility.PUBLIC,
            occurred_at=now, received_at=now, person_id=world.person_id, text="again",
            language="en",
        )
        await world.store.advance_intake(world.ctx, IntakeCursor(
            id=new_id(), account_id=world.account_id, stream="mentions",
            receive_via=IntakeReceive.POLLING, cursor="second", last_polled_at=now,
        ), (second,))

        async def decide(interaction):
            return await world.governor.decide(world.ctx, ProposedAction(
                action="conversations.reply", account_id=world.account_id,
                interaction_id=interaction.id, person_id=world.person_id, text="hi",
            ), UseKind.MENTION)

        assert (await decide(world.interaction)).outcome is GovernorOutcome.ALLOW
        assert (await decide(world.interaction)).outcome is GovernorOutcome.ALLOW
        assert (await decide(second)).outcome is GovernorOutcome.DENY

    run(scenario())


# -- send-5: a saved circuit is the circuit that is stored ----------------------------


def test_saving_a_circuit_again_changes_every_column(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-circuit")
        store = PostgresCircuitStore({"database": ready.app})
        first = Circuit(
            id=CircuitId(new_id()), account_id=world.account_id, use=UseKind.MENTION,
            mode=CircuitMode.OPEN, trust=TrustLevel.ON_ITS_OWN, allowed_people=(uuid4(),),
            allowed_lists=("friends",), allowed_tags=("vip", "press"), members_allowed=True,
            closed_response=ClosedResponse.POLITE_REFUSAL, per_person_per_day=None,
        )
        assert await store.save_circuit(world.ctx, first) == first.id
        second = replace(
            first, id=CircuitId(new_id()), mode=CircuitMode.CLOSED,
            trust=TrustLevel.DRAFT_ONLY, allowed_people=(), allowed_lists=(),
            allowed_tags=("press",), members_allowed=False,
            closed_response=ClosedResponse.SILENCE, per_person_per_day=3,
        )
        assert await world.governor.save_circuit(
            replace(world.ctx, permissions=frozenset({"settings.manage"})), second) == first.id
        (stored,) = await store.circuits(world.ctx, world.account_id)
        assert stored == replace(second, id=first.id)

    run(scenario())


# -- send-6: the time a person takes is not the time quiet hours held ----------------


def test_a_hold_before_the_approval_is_over_when_the_reply_waits(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-held-then-asked")
        rules = quiet._World(world)
        rules.quiet = (quiet._quiet(),)
        with pytest.raises(NotYet):
            await _reply(world, world.draft_id)
        rules.quiet = ()
        await _reply(world, world.draft_id)
        await quiet._age_hold(world)  # a person takes two days
        await private._approve_and_resume(world)
        assert world.sender.sent == ["First wording."]

    run(scenario())


# -- send-7: an approval that ran out during a hold is not used ----------------------


def test_an_approval_that_ran_out_during_quiet_hours_is_not_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-ran-out")
        rules = quiet._World(world)
        await _reply(world, world.draft_id)
        rules.quiet = (quiet._quiet(),)
        await private._approve_and_resume(world)
        await private._expire(world)
        rules.quiet = ()
        await private._due_now(world)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        ended = await private._run_of(world)
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert "expired" in told, told

    run(scenario())


# -- send-8: crisis watch over a request nobody voted on asks a person ----------------


def test_watch_over_an_approval_nobody_gave_asks_a_person(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await quiet._watched(ready, "r6b-watch-late", False)
        rules.level = CrisisLevel.NONE
        await quiet._no_person_policy(world)
        await repair._route_automatic(world, "flows.answer")
        rules.level = CrisisLevel.WATCH
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        state = await world.flows._waiting(world.ctx, await private._run_of(world))
        assert state.request_id != world.desk.requests[0]
        assert await _scalar(
            world, "select status || ' ' || required_approvals from approval_requests "
            f"where id = '{state.request_id}'",
        ) == "pending 1"
        await repair._matrix_approve(world, state.request_id)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["A drafted reply."]
        assert (await private._run_of(world)).status.value == "done"

    run(scenario())


# -- a careful subject asks a person, and a person's yes sends the reply ---------------


def test_a_careful_subject_waits_for_a_person_and_then_sends(  # noqa: F811
    ready, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.modules.governor.ports import SubjectLevel
    from kazsocial.modules.governor.services import decide

    async def careful(self, ctx, account_id, text, outgoing):
        return SubjectLevel.CAREFUL

    monkeypatch.setattr(decide.SubjectPolicyService, "decide", careful)

    async def scenario() -> None:
        world, rules = await quiet._watched(ready, "r6b-careful", False)
        rules.level = CrisisLevel.NONE
        rules.subjects = (SimpleNamespace(archived=False),)
        await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        await private._approve_and_resume(world)
        assert world.sender.sent == ["A drafted reply."]
        assert (await private._run_of(world)).status.value == "done"

    run(scenario())


# -- send-9: a card lasts as long as its request --------------------------------------


def test_a_card_lasts_as_long_as_its_request_and_a_late_press_is_told(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await repair._card_world(ready)
        policy = new_id()
        await ready.migrator.execute(
            "insert into approval_policies (id, tenant_id, action, required_approvals, "
            "priority, expires_after_s, second_approver) "
            f"values ('{policy}', '{repair._RESUME_TENANT}', "
            "'conversations.reply', 1, 0, 259200, false)"
        )
        case = await repair._waiting_card_run(
            ready, world, "three-days", "Three days.", policy=policy, named=False,
        )
        # The run has no flow, so it names no policy: the request has its own.
        await world.flows._store.set_waiting_request(world.ctx, case.run, case.request, None)
        await world.flows._resume_completed(world.ctx)
        found = await ready.migrator.fetch_text(
            "select c.id::text || ' ' || (c.expires_at = r.expires_at)::text || ' ' || "
            "l.external_user_id from channel_approval_cards c "
            "join approval_requests r on r.id = c.approval_request_id "
            "join channel_links l on l.id = c.link_id "
            f"where c.approval_request_id = '{case.request}'"
        )
        card, same, sender = str(found).split(" ", 2)
        assert same == "true"
        await ready.migrator.execute(
            "update channel_approval_cards set expires_at = now() - interval '1 minute' "
            f"where id = '{card}'"
        )
        said = await world.desk._decide(
            world.ctx, world.desk._connection(), sender, "approve", card,
        )
        assert "expired" in said and "انتهت" in said
        assert await repair._card_state(ready, card) == "expired"

    run(scenario())


# -- send-11: a permit that ran out waits, it does not end the approval ---------------


def test_a_permit_that_ran_out_keeps_the_approved_reply(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-permit")
        await _reply(world, world.draft_id)
        issue = world.governor._issue_permit
        issued: list = []

        async def slow(ctx, decision):
            permit = await issue(ctx, decision)
            issued.append(permit)
            if len(issued) > 1:
                return permit
            now = datetime.now(timezone.utc)
            return replace(
                permit, issued_at=now - timedelta(seconds=31),
                expires_at=now - timedelta(seconds=1),
            )

        world.governor._issue_permit = slow
        await private._approve_and_resume(world)
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        await private._due_now(world)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]
        assert len(issued) == 2

    run(scenario())


def test_an_expired_permit_on_a_direct_send_is_could_not_tell(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-permit-direct")
        issue = world.governor._issue_permit

        async def slow(ctx, decision):
            permit = await issue(ctx, decision)
            now = datetime.now(timezone.utc)
            return replace(
                permit, issued_at=now - timedelta(seconds=31),
                expires_at=now - timedelta(seconds=1),
            )

        world.governor._issue_permit = slow
        with pytest.raises(CouldNotTell):
            await _reply(world, world.draft_id)
        assert world.sender.sent == []

    run(scenario())


# -- second review: a permit that runs out after the outer check ----------------------


def test_a_permit_that_runs_out_during_the_last_reads_keeps_the_reply(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-permit-late")
        await _reply(world, world.draft_id)
        issue, changed, send = (
            world.governor._issue_permit, world.flows._changed_meanwhile, world.sender.reply,
        )
        issued: list = []

        async def short(ctx, decision):
            permit = await issue(ctx, decision)
            if not issued:
                permit = replace(
                    permit, expires_at=datetime.now(timezone.utc) + timedelta(seconds=15),
                )
            issued.append(permit)
            return permit

        async def slow(*args):
            found = await changed(*args)
            if len(issued) == 1:
                left = (issued[0].expires_at - datetime.now(timezone.utc)).total_seconds()
                await asyncio.sleep(max(left, 0) + 0.5)
            return found

        async def checked(ctx, permit, account_id, target, content):
            # What the network adapter asks before it calls the platform.
            if datetime.now(timezone.utc) >= permit.expires_at:
                raise PolicyRefused("The permit does not cover this.", policy_id="governor.permit")
            return await send(ctx, permit, account_id, target, content)

        world.governor._issue_permit = short
        world.flows._changed_meanwhile = slow
        world.sender.reply = checked
        await private._approve_and_resume(world)
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        await private._due_now(world)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]

    run(scenario())


# -- second review: a new request ends the hold of the one before ---------------------


def test_a_hold_is_over_when_a_person_is_asked_in_place_of_nobody(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await quiet._watched(ready, "r6b-held-watch", False)
        rules.level = CrisisLevel.NONE
        await quiet._no_person_policy(world)
        await repair._route_automatic(world, "flows.answer")
        rules.quiet = (quiet._quiet(),)
        await world.flows._resume_completed(world.ctx)
        rules.quiet = ()
        rules.level = CrisisLevel.WATCH
        await private._due_now(world)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        state = await world.flows._waiting(world.ctx, await private._run_of(world))
        assert state.request_id != world.desk.requests[0]
        await quiet._age_hold(world)  # the person takes two days
        await repair._matrix_approve(world, state.request_id)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["A drafted reply."]

    run(scenario())


# -- second review: another draft takes over neither an unread row nor an open one ----


def test_a_second_draft_does_not_inherit_the_age_of_an_unread_row(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6b-aged")
        private._limited(world)
        with pytest.raises(NotYet):
            await _reply(world, world.draft_id)
        # Its next try is refused before the journal: the first reply is given up.
        rules = quiet._World(world)
        rules.blackouts = (quiet._blackout(),)
        with contextlib.suppress(PolicyRefused):
            await _reply(world, world.draft_id)
        rules.blackouts = ()
        assert (await private._run_of(world)).status.value == "refused"
        await ready.migrator.execute(
            "update effect_journal set created_at = now() - interval '2 days' "
            f"where tenant_id = '{world.tenant}'"
        )
        second = await _second_draft(world, "Second wording.")
        assert (await _reply(world, second)).outcome is Outcome.DONE
        assert world.sender.sent == ["Second wording."]

    run(scenario())


@pytest.mark.parametrize("finished", [False, True], ids=["open", "finished"])
def test_an_absent_answer_frees_the_draft_key_only_once_finished(ready, finished) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, f"r6b-absent-{finished}")
        given: list = []
        send = world.sender.reply

        async def reply(ctx, permit, account_id, target, content):
            given.append(content.text)
            if len(given) == 1:
                return EffectResult(Outcome.UNKNOWN, content.extras["effect_id"])
            return await send(ctx, permit, account_id, target, content)

        world.sender.reply = reply
        assert (await _reply(world, world.draft_id)).outcome is Outcome.UNKNOWN
        # The platform answers "absent" and the slot is released. With no finish
        # time the first send may still be on its way, and may still land.
        kept = "finished_at" if finished else "null"
        await ready.migrator.execute(
            f"update effect_journal set status = 'reconciled_absent', finished_at = {kept} "
            f"where tenant_id = '{world.tenant}';\n"
            "update flow_runs set status = 'failed', answer_id = null "
            f"where tenant_id = '{world.tenant}';\n"
            f"delete from flow_answers where tenant_id = '{world.tenant}'"
        )
        await _reply(world, await _second_draft(world, "Second wording."))
        assert given == ["First wording.", *(["Second wording."] if finished else [])]

    run(scenario())


# -- second review: an approval that ran out is not sent, however soon it is tried ----


def test_an_approval_that_ran_out_before_the_first_try_is_not_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6b-ran-out-first")
        await _reply(world, world.draft_id)
        await private._approve_and_resume(world, private._expire)
        assert world.sender.sent == []
        ended = await private._run_of(world)
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert "expired" in told, told

    run(scenario())
