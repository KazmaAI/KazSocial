"""What an organisation sets: circuits, approval policies, timing, engagement, crisis and flows."""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.governor.ports import (
    REMOVAL_ONLY_ACTIONS, ApprovalMode, ApprovalPolicy, ApprovalStep, ApproverKind, ApproverRef,
    Circuit, CircuitMode, CrisisLevel, CrisisMode, EngagementRules, PostingCaps, QuietHours, UseKind,
)
from kazsocial.modules.governor.services.crisis import CrisisService
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.governor.services.engagement import EngagementService, engagement_refusal
from kazsocial.modules.governor.services.policies import ApprovalPolicyService
from kazsocial.modules.governor.services.timing import TimingService, cap_wait, counted, send_kind

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=timezone.utc)


def _ctx(*permissions: str, kind: ActorKind = ActorKind.MEMBER) -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(kind, uuid4()), trace_id="rules",
        permissions=frozenset(permissions),
    )


def _run(coro):
    return asyncio.run(coro)


class _Recorder:
    """A store double: every call is kept, and answers come from ``answers``."""

    def __init__(self, **answers) -> None:
        self.calls: list = []
        self.answers = answers

    def __getattr__(self, name):
        async def call(ctx, *args, **kwargs):
            self.calls.append((name, args))
            return self.answers.get(name)

        return call


def _governor(circuits, default: str | None) -> Governor:
    class _Session:
        async def fetch_value(self, sql, params=()):
            return default

    class _Database:
        async def transaction(self, ctx, work):
            return await work(_Session())

    return Governor(circuits, None, None, None, None, None, None, None, None, _Database())


def _circuit(mode: CircuitMode, **changes) -> Circuit:
    return Circuit(id=uuid4(), account_id=uuid4(), use=UseKind.MENTION, mode=mode, **changes)


def test_a_circuit_needs_the_right_and_keeps_the_default_limit() -> None:
    store = _Recorder(circuits=())
    with pytest.raises(NotPermitted):
        _run(_governor(store, "open").save_circuit(_ctx(), _circuit(CircuitMode.CLOSED)))
    for default in ("closed", "allowlist"):
        with pytest.raises(PolicyRefused) as refused:
            _run(_governor(store, default).save_circuit(
                _ctx("settings.manage"), _circuit(CircuitMode.OPEN)))
        assert refused.value.policy_id == "governor.circuit.default"
    assert [name for name, _ in store.calls] == []
    _run(_governor(store, "closed").save_circuit(
        _ctx("settings.manage"), _circuit(CircuitMode.ALLOWLIST)))
    assert [name for name, _ in store.calls] == ["save_circuit"]


def test_a_circuit_change_is_said_in_both_languages_before_it_is_saved() -> None:
    old = _circuit(CircuitMode.CLOSED)
    new = Circuit(
        id=old.id, account_id=old.account_id, use=old.use, mode=CircuitMode.ALLOWLIST,
        per_person_per_day=3, allowed_tags=("press",),
    )
    store = _Recorder(circuits=(old,))
    change = _run(_governor(store, "closed").preview_circuit(_ctx("settings.view"), new))
    assert change.refused is None
    assert len(change.lines) >= 3
    assert all(line.en and line.ar for line in change.lines)
    assert [name for name, _ in store.calls] == ["circuits"]
    opened = _run(_governor(store, "closed").preview_circuit(
        _ctx("settings.view"), _circuit(CircuitMode.OPEN)))
    assert opened.refused is not None


def test_a_reply_cap_waits_for_the_oldest_to_leave_the_window() -> None:
    caps = PostingCaps(account_id=uuid4(), replies_per_hour=2, min_gap_minutes=5)
    sent = ((NOW - timedelta(minutes=40), "reply"), (NOW - timedelta(minutes=20), "reply"))
    assert cap_wait(caps, sent, "reply", NOW) == NOW + timedelta(minutes=20)
    assert cap_wait(caps, sent, "post", NOW) is None
    recent = ((NOW - timedelta(minutes=1), "post"),)
    assert cap_wait(caps, recent, "reply", NOW) == NOW + timedelta(minutes=4)
    none = PostingCaps(account_id=uuid4(), posts_per_day=0)
    assert cap_wait(none, (), "post", NOW) == NOW + timedelta(days=1)


def test_what_counts_as_a_post_a_reply_and_a_private_message() -> None:
    registries = SimpleNamespace()
    registries.get = lambda kind, entry: (_ for _ in ()).throw(KeyError(entry))
    assert send_kind(registries, "conversations.delete", None) is None
    assert send_kind(registries, "conversations.react", uuid4()) is None
    # A day of deletions does not fill the post cap, so a later post is not held.
    when = NOW
    deletes = tuple(
        (when, "conversations.delete", None, uuid4(), uuid4()) for _ in range(5))
    assert counted(registries, deletes) == ()
    full = PostingCaps(account_id=uuid4(), posts_per_hour=1, posts_per_day=1)
    assert cap_wait(full, counted(registries, deletes), "post", when) is None
    # The stop switch still covers a delete. Only a card clean-up is exempt.
    assert "conversations.delete" not in REMOVAL_ONLY_ACTIONS


def test_quiet_hours_are_checked_and_the_time_zone_is_read() -> None:
    store = _Recorder()
    service = TimingService(store)
    rule = QuietHours(
        id=uuid4(), weekdays=(0,), start=time(22), end=time(6), time_zone="No/Where",
        workspace_id=uuid4(),
    )
    with pytest.raises(ConfigError):
        _run(service.save_quiet_hours(_ctx("settings.manage"), rule))
    with pytest.raises(NotPermitted):
        _run(service.save_quiet_hours(_ctx(), rule))
    assert store.calls == []


def test_a_rule_that_nothing_reads_is_not_saved() -> None:
    store = _Recorder()
    service = EngagementService(store, None, None)
    for rules in (
        EngagementRules(account_id=uuid4(), languages=("ar",)),
        EngagementRules(account_id=uuid4(), min_account_age_days=3),
        EngagementRules(account_id=uuid4(), answer_replies_to_replies=False),
    ):
        with pytest.raises(ConfigError):
            _run(service.save_rules(_ctx("settings.manage"), rules))
    assert store.calls == []
    person = SimpleNamespace(suspected_bot=True, verified=False, followers=None)
    assert engagement_refusal(EngagementRules(account_id=uuid4()), person) is not None
    person.suspected_bot = False
    assert engagement_refusal(EngagementRules(account_id=uuid4()), person) is None
    assert engagement_refusal(EngagementRules(account_id=uuid4(), min_followers=1), person) is not None


def test_a_policy_the_table_cannot_hold_is_refused() -> None:
    store = _Recorder()
    service = ApprovalPolicyService(store)
    step = ApprovalStep((ApproverRef(ApproverKind.MEMBER, str(uuid4())),))
    policy = ApprovalPolicy(
        id=uuid4(), name="made up", action_types=frozenset(), mode=ApprovalMode.SINGLE, steps=(step,))
    with pytest.raises(NotPermitted):
        _run(service.save_policy(_ctx(), policy))
    with pytest.raises(ConfigError):
        _run(service.save_policy(_ctx("approval_policy.manage"), policy))
    assert store.calls == []
    templates = _run(service.templates(_ctx("approval.view")))
    assert any(item.mode is ApprovalMode.FOUR_EYES for item in templates)


def test_a_crisis_is_declared_with_the_right_and_keeps_who() -> None:
    store = _Recorder()
    service = CrisisService(store)
    workspace = uuid4()
    with pytest.raises(NotPermitted):
        _run(service.declare(_ctx(), workspace, CrisisLevel.WATCH, "made up"))
    with pytest.raises(ConfigError):
        _run(service.declare(_ctx("crisis.activate"), workspace, CrisisLevel.NONE, ""))
    ctx = _ctx("crisis.activate")
    _run(service.declare(ctx, workspace, CrisisLevel.ACTIVE, "made up"))
    ((name, (mode,)),) = store.calls
    assert name == "set_crisis_mode"
    assert (mode.level, mode.declared_by) == (CrisisLevel.ACTIVE, ctx.actor.id)
    _run(service.stand_down(ctx, workspace))
    assert store.calls[-1][1][0] == CrisisMode(workspace, CrisisLevel.NONE)


def test_a_flow_is_read_and_changed_only_with_the_right() -> None:
    from kazsocial.modules.flows.services.loop import FlowService

    service = FlowService(None)
    for call in (
        service.flows(_ctx()), service.get(_ctx(), uuid4()),
        service.pause(_ctx("behaviour.view"), uuid4()),
        service.resume(_ctx(), uuid4()), service.archive(_ctx(), uuid4()),
        service.try_message(_ctx(), uuid4(), "made up"),
    ):
        with pytest.raises(NotPermitted):
            _run(call)
