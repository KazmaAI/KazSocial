"""Round six: quiet hours, blackouts, crisis watch and the bound on a held reply.

Each test states the failure the review names (findings 10 to 14).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

import pytest

import test_governor_closed as closed
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.adapters.postgres import PostgresPolicyStore
from kazsocial.modules.governor.ports import (
    BlackoutPeriod, BlackoutReason, CrisisLevel, CrisisMode, Outcome, QuietAction, QuietHours,
)
from kazsocial.modules.governor.services.decide import _inside, _quiet_ends
from kazsocial.modules.moderation.adapters.pii import PatternPiiDetector
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore
from kazsocial.modules.moderation.ports import (
    Check, CheckRule, ModerationAction, ModerationPolicy, ModerationRecord, ModerationStage,
    ModerationVerdict,
)
from kazsocial.modules.moderation.services.outgoing import DraftModeration
from kazsocial.modules.moderation.services.policies import ModerationPolicyService
from kazsocial.modules.storage.ports import NotYet
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_END_OF_DAY = time(23, 59, 59, 999999)


def _utc(*parts) -> datetime:
    return datetime(*parts, tzinfo=timezone.utc)


def _quiet(action=QuietAction.HOLD, start=time(0, 0), end=_END_OF_DAY, **more) -> QuietHours:
    more.setdefault("weekdays", tuple(range(7)))
    more.setdefault("time_zone", "UTC")
    return QuietHours(id=new_id(), start=start, end=end, action=action, **more)


def _blackout() -> BlackoutPeriod:
    now = datetime.now(timezone.utc)
    return BlackoutPeriod(
        id=new_id(), reason=BlackoutReason.CUSTOM,
        start=now - timedelta(days=1), end=now + timedelta(days=1),
    )


def _check(policies, governor=None):
    governor = governor or closed._governor(policies=policies)
    return asyncio.run(governor.check_quota(closed._ctx(), closed._proposed(uuid4())))


# -- 10: a refusal wins over a hold ------------------------------------------------


@pytest.mark.parametrize("action", [QuietAction.SKIP, QuietAction.DRAFT_ONLY])
@pytest.mark.parametrize("hold_first", [True, False], ids=["hold-first", "refusal-first"])
def test_a_refusing_quiet_rule_wins_over_a_holding_one(action, hold_first) -> None:
    policies = closed._Policies()
    rows = (_quiet(), _quiet(action))
    policies.quiet = rows if hold_first else rows[::-1]
    found = _check(policies)
    assert found is not None and found.outcome is Outcome.DENY


@pytest.mark.parametrize("restriction", ["blackout", "active-crisis"])
def test_a_restriction_wins_over_a_hold(restriction) -> None:
    policies = closed._Policies()
    policies.quiet = (_quiet(),)
    if restriction == "blackout":
        policies.blackouts = (_blackout(),)
    else:
        policies.crisis = "active"
    found = _check(policies)
    assert found is not None and found.outcome is Outcome.DENY


def test_a_hold_under_crisis_watch_is_still_a_hold() -> None:
    policies = closed._Policies()
    policies.quiet = (_quiet(),)
    policies.crisis = "watch"
    found = _check(policies)
    assert found is not None and found.outcome is Outcome.HOLD


# -- 14: the part after midnight belongs to the day the period began on -------------

_MONDAY_NIGHT = {"start": time(22, 0), "end": time(6, 0), "weekdays": (0,)}


@pytest.mark.parametrize(("moment", "inside"), [
    (_utc(2026, 3, 2, 23), True),   # Monday 23:00
    (_utc(2026, 3, 3, 1), True),    # Tuesday 01:00, Monday's night
    (_utc(2026, 3, 2, 1), False),   # Monday 01:00, Sunday's night
    (_utc(2026, 3, 3, 23), False),  # Tuesday 23:00
    (_utc(2026, 3, 3, 6), False),
])
def test_an_overnight_rule_of_one_weekday(moment, inside) -> None:
    night = _quiet(**_MONDAY_NIGHT)
    assert _inside(night, moment) is inside
    if inside:
        assert _quiet_ends((night,), None, moment) == _utc(2026, 3, 3, 6)


@pytest.mark.parametrize(("start", "end", "moment", "ends"), [
    # London, 29 March 2026: 01:00 GMT becomes 02:00 BST, so 01:30 never comes.
    (time(0, 0), time(1, 30), _utc(2026, 3, 29, 0, 30), _utc(2026, 3, 29, 1, 0)),
    # 25 October 2026: 02:00 BST becomes 01:00 GMT. The second 01:10 ends at the second 01:30.
    (time(0, 0), time(1, 30), _utc(2026, 10, 25, 1, 10), _utc(2026, 10, 25, 1, 30)),
    # The first 00:10 ends at the first 01:30.
    (time(0, 0), time(1, 30), _utc(2026, 10, 24, 23, 10), _utc(2026, 10, 25, 0, 30)),
    # A night over the change back ends at 06:00 GMT.
    (time(22, 0), time(6, 0), _utc(2026, 10, 24, 22, 0), _utc(2026, 10, 25, 6, 0)),
], ids=["gap", "repeated-second", "repeated-first", "overnight"])
def test_the_end_agrees_with_the_clock_over_a_time_change(start, end, moment, ends) -> None:
    quiet = _quiet(start=start, end=end, time_zone="Europe/London")
    assert _inside(quiet, moment) is True
    found = _quiet_ends((quiet,), None, moment)
    assert found == ends
    assert _inside(quiet, found) is False
    assert _inside(quiet, found - timedelta(seconds=1)) is True


# -- 13: a rule of one workspace never touches another ------------------------------


async def _stored_rules(ready, label: str):
    """A sending world whose governor reads the rules from the database."""
    world = await private._sending_world(ready, False, label)
    world.governor._policies = PostgresPolicyStore({"database": ready.app})
    return world


async def _other_workspace(world) -> str:
    other = new_id()
    await world.ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{other}', '{world.tenant}', 'second', 'Second', 'الثانية')"
    )
    return str(other)


async def _own_workspace(world) -> str:
    return await world.ready.migrator.fetch_text(
        f"select workspace_id::text from conv_accounts where id = '{world.interaction.account_id}'"
    )


async def _quiet_row(world, workspace: str) -> None:
    await world.ready.migrator.execute(
        "insert into quiet_hours (id, tenant_id, workspace_id, timezone, starts_at_local, "
        f"ends_at_local, action) values ('{new_id()}', '{world.tenant}', '{workspace}', 'UTC', "
        "'00:00', '23:59:59.999999', 'hold')"
    )


async def _blackout_row(world, workspace: str | None) -> None:
    where = "null" if workspace is None else f"'{workspace}'"
    await world.ready.migrator.execute(
        "insert into blackout_periods (id, tenant_id, workspace_id, name, starts_at, ends_at) "
        f"values ('{new_id()}', '{world.tenant}', {where}, 'made up', "
        "now() - interval '1 day', now() + interval '1 day')"
    )


@pytest.mark.parametrize("rule", [_quiet_row, _blackout_row], ids=["quiet", "blackout"])
def test_a_rule_of_another_workspace_does_not_apply(ready, rule) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _stored_rules(ready, f"r6-other-{rule.__name__}")
        await rule(world, await _other_workspace(world))
        await repair._route_automatic(world, "flows.answer")
        assert len(world.sender.sent) == 1

    run(scenario())


@pytest.mark.parametrize(("rule", "where", "refusal"), [
    (_quiet_row, "own", NotYet),
    (_blackout_row, "own", PolicyRefused),
    (_blackout_row, "organisation", PolicyRefused),
], ids=["quiet-own", "blackout-own", "blackout-organisation"])
def test_a_rule_that_covers_the_account_applies(ready, rule, where, refusal) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _stored_rules(ready, f"r6-own-{rule.__name__}-{where}")
        await rule(world, None if where == "organisation" else await _own_workspace(world))
        with pytest.raises(refusal):
            await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []

    run(scenario())


def test_an_account_with_no_readable_workspace_is_not_permitted() -> None:
    policies = closed._Policies()
    governor = closed._governor(policies=policies)
    governor._people.account.workspace_id = None
    found = _check(policies, governor)
    assert found is not None and found.outcome is Outcome.DENY and found.unread


# -- the rules of one world, turned on and off --------------------------------------


class _World:
    """The governor's rules as one test sets them."""

    def __init__(self, world) -> None:
        self.quiet: tuple = ()
        self.blackouts: tuple = ()
        self.level = CrisisLevel.NONE
        self.subjects: tuple = ()
        real = world.governor._policies
        outer = self

        class _Policies:
            def __getattr__(inner, name):
                return getattr(real, name)

            async def quiet_hours(inner, ctx):
                return outer.quiet

            async def blackout_periods(inner, ctx, since):
                return outer.blackouts

            async def crisis_mode(inner, ctx, workspace_id):
                return CrisisMode(workspace_id, outer.level)

            async def subject_policies(inner, ctx):
                return outer.subjects

        world.governor._policies = _Policies()


# -- 12: crisis watch needs a person, and a person satisfies it ----------------------


async def _watched(ready, label: str, is_private: bool):
    world = await private._sending_world(ready, is_private, label)
    world.desk = private._Desk(world)
    world.flows._approvals = world.desk
    rules = _World(world)
    rules.level = CrisisLevel.WATCH
    return world, rules


@pytest.mark.parametrize("is_private", [False, True], ids=["public", "private"])
def test_an_approval_during_crisis_watch_sends_once(ready, is_private) -> None:  # noqa: F811
    async def scenario() -> None:
        world, _rules = await _watched(ready, f"r6-watch-{is_private}", is_private)
        await repair._route_automatic(
            world, "flows.send_private" if is_private else "flows.answer",
        )
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "waiting_for_approval"
        await private._approve_and_resume(world)
        assert len(world.sender.sent) == 1
        assert (await private._run_of(world)).status.value == "done"

    run(scenario())


def _moderated(world):
    """The moderation the composition gives the governor, over the real store."""
    store = PostgresModerationStore({"database": world.ready.app})
    world.governor._moderation = store
    world.governor._publish = DraftModeration(
        (), PatternPiiDetector(), None, store, ModerationPolicyService(store))
    return store


def test_every_other_check_still_runs_after_crisis_watch(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, _rules = await _watched(ready, "r6-watch-moderation", False)
        await repair._route_automatic(world, "flows.answer")

        async def forbid(world) -> None:
            # Moderation refuses the message being answered, after the person's yes.
            await _moderated(world).record_result(world.ctx, ModerationRecord(
                new_id(), ModerationStage.INCOMING,
                ModerationVerdict(ModerationAction.BLOCK, ()), datetime.now(timezone.utc),
                f"network_post:{world.interaction.id}",
            ))

        await private._approve_and_resume(world, forbid)
        assert world.sender.sent == []
        assert (await private._run_of(world)).status.value == "refused"
        assert any(
            "Moderation refuses this." in line
            for line in await private._told(world, (await private._run_of(world)).id))

    run(scenario())


def test_a_policy_that_cannot_be_judged_holds_a_send_nobody_approved(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await _watched(ready, "r6-unjudged", False)
        rules.level = CrisisLevel.NONE
        real = world.flows._effects.renew

        async def renew(ctx, record):
            # A rule whose check nothing here can answer, in force at the handoff.
            await _moderated(world).save_policy(ctx, ModerationPolicy(
                new_id(), ModerationStage.BEFORE_PUBLISH,
                (CheckRule(Check.TOXICITY, 0.5, ModerationAction.BLOCK),),
            ))
            return await real(ctx, record)

        world.flows._effects.renew = renew
        await repair._route_automatic(world, "flows.answer")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []

    run(scenario())


async def _no_person_policy(world) -> None:
    """A flow that names a policy which needs no person."""
    world.policy_flow = new_id()
    await world.ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver) "
        f"values ('{world.policy_flow}', '{world.tenant}', 'conversations.reply', 0, 0, false)"
    )


def test_an_approval_nobody_gave_does_not_satisfy_crisis_watch(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, _rules = await _watched(ready, "r6-watch-nobody", False)
        await _no_person_policy(world)
        # The request is opened by the store's own SQL, which reads the stored level.
        await world.ready.migrator.execute(
            "insert into crisis_modes (id, tenant_id, workspace_id, level) values "
            f"('{new_id()}', '{world.tenant}', '{world.workspace}', 'watch')"
        )
        await repair._route_automatic(world, "flows.answer")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        await private._approve_and_resume(world)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_watch_declared_at_the_handoff_stops_an_approval_nobody_gave(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await _watched(ready, "r6-watch-handoff", False)
        rules.level = CrisisLevel.NONE
        await _no_person_policy(world)
        real = world.flows._effects.renew

        async def renew(ctx, record):
            rules.level = CrisisLevel.WATCH
            return await real(ctx, record)

        world.flows._effects.renew = renew
        # The policy approves with no vote as the request is opened.
        await repair._route_automatic(world, "flows.answer")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []

    run(scenario())


# -- 11: the bound on a held reply ---------------------------------------------------


async def _age_hold(world) -> None:
    """The first hold was two days ago, and the last hold ended just as long ago."""
    await world.ready.migrator.execute(
        "update flow_holds set held_since = now() - interval '2 days', "
        "held_until = now() - interval '2 days' "
        f"where tenant_id = '{world.tenant}'"
    )


async def _held_automatic(ready, label: str, is_private: bool = False):
    world = await private._sending_world(ready, is_private, label)
    rules = _World(world)
    rules.quiet = (_quiet(),)
    with pytest.raises(NotYet):
        await repair._route_automatic(
            world, "flows.send_private" if is_private else "flows.answer",
        )
    await _age_hold(world)
    return world, rules


async def _given_up(world, words: str) -> None:
    assert world.sender.sent == []
    ran = await private._run_of(world)
    assert ran.status.value == "refused"
    (told,) = await private._told(world, ran.id)
    assert words in told


@pytest.mark.parametrize("present", ["allow", "hold"])
def test_a_reply_held_too_long_is_not_sent_and_staff_hear(ready, present) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await _held_automatic(ready, f"r6-long-{present}")
        if present == "allow":
            rules.quiet = ()
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.answer")
        await _given_up(world, "longer than a reply may wait")

    run(scenario())


def test_a_person_may_still_reply_after_a_held_reply_was_given_up(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, rules = await _held_automatic(ready, "r6-after")
        rules.quiet = ()
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.answer")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_an_approved_reply_past_the_bound_is_not_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "r6-long-approved")
        rules = _World(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        rules.quiet = (_quiet(),)
        await private._approve_and_resume(world)
        await _age_hold(world)
        rules.quiet = ()
        await world.ready.migrator.execute(
            "update domain_events set next_attempt_at = null where status = 'pending'")
        await world.flows._resume_completed(world.ctx)
        await _given_up(world, "longer than a reply may wait")

    run(scenario())


def test_a_held_reply_that_a_rule_then_refuses_is_told(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6-skip")
        rules = _World(world)
        rules.quiet = (_quiet(),)
        with pytest.raises(NotYet):
            await repair._route_automatic(world, "flows.answer")
        rules.quiet = (_quiet(QuietAction.SKIP),)
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.answer")
        await _given_up(world, "Quiet hours do not allow this")

    run(scenario())


@pytest.mark.parametrize("ends", ["opted-out", "no-flow"])
def test_a_held_reply_given_up_before_the_governor_is_told(ready, ends) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, f"r6-early-{ends}")
        rules = _World(world)
        rules.quiet = (_quiet(),)
        with pytest.raises(NotYet):
            await repair._route_automatic(world, "flows.answer")
        rules.quiet = ()
        if ends == "opted-out":
            await world.ready.migrator.execute(
                "update conv_people set tags = '{never_reply}' "
                f"where tenant_id = '{world.tenant}'")
        else:
            await world.ready.migrator.execute(
                f"update flows set status = 'paused' where tenant_id = '{world.tenant}'")
        with pytest.raises(PolicyRefused):
            await world.flows.run(world.ctx, world.interaction.id)
        assert world.sender.sent == []
        ran = await private._run_of(world)
        assert ran.status.value == "refused" and await private._told(world, ran.id)

    run(scenario())


def test_the_bound_runs_from_a_hold_at_the_handoff(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r6-handoff")
        rules = _World(world)
        real = world.flows._effects.renew

        async def renew(ctx, record):
            rules.quiet = (_quiet(),)
            return await real(ctx, record)

        world.flows._effects.renew = renew
        with pytest.raises(NotYet):
            await repair._route_automatic(world, "flows.answer")
        world.flows._effects.renew = real
        rules.quiet = ()
        await _age_hold(world)
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.answer")
        await _given_up(world, "longer than a reply may wait")

    run(scenario())
