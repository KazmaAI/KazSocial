"""Round 5 of the outside review: the stop switch, cards, templates and settings at
the handoff."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    ConfigError, KillSwitchEngaged, PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
from kazsocial.modules.storage.ports import CouldNotTell
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, Draft, DraftId, DraftState,
    DraftVersion, IntakeCursor, IntakeReceive, Interaction, InteractionId, NetworkId,
    NetworkPerson, NetworkPersonId, ReplyWindow, TemplateStatus, Visibility,
)
from kazsocial.modules.governor.ports import (
    BlackoutPeriod, BlackoutReason, CrisisLevel, CrisisMode, KillScope, PostingCaps,
    QuietAction, QuietHours, SubjectLevel, SubjectPolicy,
)

import test_gap_templates as templates
import test_private_approval as private
import test_round4_approval as round4
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


def _switches(world) -> PostgresKillSwitch:
    return PostgresKillSwitch({"database": world.ready.app})


async def _desk_world(ready, label: str):
    """Round 4's desk, with a chat app that sends what it is given."""
    world = await round4._desk_world(ready, label)
    world.channel.failed = True  # round 4's channel fails only its first send
    return world


async def _unsend(world) -> None:
    """The waiting run still owes its cards, as after a crash."""
    world.flows._approvals = world.real_desk
    await world.ready.migrator.execute(
        "update flow_runs set cards_sent_at = null, card_next_attempt_at = null "
        f"where tenant_id = '{world.tenant}'")


def _worker_ctx(world) -> Context:
    """The context the worker builds: the organisation and no workspace."""
    return Context(
        tenant_id=TenantId(world.ctx.tenant_id), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="worker",
    )


# -- findings 1 and 2: every scope the database accepts, every outward act ----

_SCOPES = tuple(KillScope)


async def _engage(world, scope: KillScope, action: str) -> None:
    ids = {
        KillScope.WORKSPACE: world.workspace, KillScope.ACCOUNT: world.account_id,
    }
    await _switches(world).engage(
        world.ctx, scope, "stop", scope_id=ids.get(scope),
        action=action if scope is KillScope.ACTION_TYPE else None,
    )


async def _attempt(call) -> None:
    """A send or a card may be refused or may wait. It must only not leave."""
    try:
        await call
    except (PolicyRefused, KillSwitchEngaged, CouldNotTell):
        pass  # CouldNotTell: a rule the governor cannot judge holds the send


async def _public_reply(ready, scope) -> list:
    world = await private._sending_world(ready, False, f"stop-pub-{scope.value}")
    await _engage(world, scope, "conversations.reply")
    await _attempt(world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id))
    return world.sender.sent


async def _private_send(ready, scope) -> list:
    world = await private._sending_world(ready, True, f"stop-priv-{scope.value}")
    await _engage(world, scope, "conversations.send_private")
    await _attempt(private._send(world))
    return world.sender.sent


async def _template(ready, scope) -> list:
    world = await templates._closed(ready, f"stop-tpl-{scope.value}")
    await private._set(world, "none")
    template = await world.store.record_template(world.ctx, templates._record(world))
    draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
    await _engage(world, scope, "conversations.send_private")
    await _attempt(templates._send(world, draft_id))
    return world.sender.sent


async def _card(ready, scope) -> list:
    world = await _desk_world(ready, f"stop-card-{scope.value}")
    await _engage(world, scope, "channel.card")
    await _attempt(round4._offer(world))
    return world.channel.cards


async def _card_after_restart(ready, scope) -> list:
    """The card was never sent; a worker with no workspace drains it."""
    world = await _desk_world(ready, f"stop-again-{scope.value}")
    await _unsend(world)
    await _engage(world, scope, "channel.card")
    await world.flows._drain_cards(_worker_ctx(world))
    return world.channel.cards


async def _send_after_restart(ready, scope) -> list:
    """Approved, then stopped before the worker resumes it."""
    world = await private._asking_world(ready, "private-reply", f"stop-resume-{scope.value}")
    await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

    async def stop(world):
        await _engage(world, scope, "conversations.send_private")

    (request,) = world.desk.requests
    await private.repair._matrix_approve(world, request)
    await stop(world)
    await _attempt(world.flows._resume_completed(_worker_ctx(world)))
    return world.sender.sent


_ACTS = {
    "public-reply": _public_reply, "private-send": _private_send, "template": _template,
    "card": _card, "card-after-restart": _card_after_restart,
    "send-after-restart": _send_after_restart,
}


@pytest.mark.parametrize("act", list(_ACTS))
@pytest.mark.parametrize("scope", _SCOPES, ids=[s.value for s in _SCOPES])
def test_every_stop_scope_stops_every_outward_act(ready, scope, act) -> None:  # noqa: F811
    async def scenario() -> None:
        assert await _ACTS[act](ready, scope) == []

    run(scenario())


@pytest.mark.parametrize("act", list(_ACTS))
def test_the_acts_leave_when_nothing_is_stopped(ready, act) -> None:  # noqa: F811
    """The table above means something only if each act would have left."""

    async def scenario() -> None:
        label = KillScope.TENANT
        original = _engage

        async def nothing(world, scope, action):
            del world, scope, action

        globals()["_engage"] = nothing
        try:
            assert len(await _ACTS[act](ready, label)) == 1
        finally:
            globals()["_engage"] = original

    run(scenario())


def test_a_switch_of_one_action_lets_another_action_go(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "stop-other-action")
        await _engage(world, KillScope.ACTION_TYPE, "conversations.reply")
        await private._send(world)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_a_card_is_not_sent_to_a_stopped_workspace_from_another_context(ready) -> None:  # noqa: F811
    """The worker's cached context can carry another workspace."""

    async def scenario() -> None:
        world = await _desk_world(ready, "stop-other-ws")
        await _unsend(world)
        await _engage(world, KillScope.WORKSPACE, "")
        ctx = Context(
            tenant_id=TenantId(world.ctx.tenant_id), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="worker", workspace_id=uuid4(),
        )
        await world.flows._drain_cards(ctx)
        assert world.channel.cards == []

    run(scenario())


@pytest.mark.parametrize("scope, given", [
    (KillScope.ACTION_TYPE, {}),
    (KillScope.ACTION_TYPE, {"action": "conversations.send_privat"}),
    (KillScope.TENANT, {"action": "conversations.reply"}),
    (KillScope.TENANT, {"scope_id": uuid4()}),
    (KillScope.AUTONOMOUS, {"scope_id": uuid4()}),
    (KillScope.WORKSPACE, {"scope_id": uuid4()}),
    (KillScope.ACCOUNT, {"scope_id": uuid4()}),
], ids=["no-action", "unknown-action", "action-on-tenant", "other-tenant",
        "other-autonomous", "no-such-workspace", "no-such-account"])
def test_a_switch_that_could_never_match_is_refused(ready, scope, given) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "stop-refused")
        with pytest.raises(ConfigError):
            await _switches(world).engage(world.ctx, scope, "stop", **given)

    run(scenario())


# -- finding 4: an approved template does not change underneath the send ------

class _Synced(templates._Templates):
    """A platform sync lands between KazSocial's last check and the adapter's call."""

    def __init__(self, floors, store) -> None:
        super().__init__(floors, store)
        self.sync = None
        self.named: list = []

    async def send_private(self, ctx, permit, account_id, person, content):
        if self.sync is not None:
            await self.sync()
        named = await self._store.template_name(ctx, account_id, content.template_id)
        self.named.append(named)
        if named is None:
            raise RefusedBeforeEffect("Not approved now. لم يعد معتمدا.", reason="template")
        return await private.repair._MatrixSender.send_private(
            self, ctx, permit, account_id, person, content)


async def _synced(ready, label: str):
    world = await templates._closed(ready, label)
    sender = _Synced(world.sender._floors, world.store)
    world.sender = world.flows._network = world.governor._network = sender
    record = templates._record(world)
    template = await world.store.record_template(world.ctx, record)
    draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
    return world, record, template, draft_id


@pytest.mark.parametrize("changed", [
    {"name": "other_name", "body": "Another wording."},
    {"body": "Another wording."}, {"name": "other_name"}, {"language": "ar"},
], ids=["name-and-wording", "wording", "name", "language"])
def test_a_template_changed_during_the_send_is_not_sent(ready, changed) -> None:  # noqa: F811
    async def scenario() -> None:
        world, record, _template_id, draft_id = await _synced(ready, f"sync-{'-'.join(changed)}")

        async def sync():
            await world.store.record_template(world.ctx, replace(record, **changed))

        world.sender.sync = sync
        try:
            await templates._send(world, draft_id)
        except PolicyRefused:
            pass
        assert world.sender.named == [None] and world.sender.sent == []

    run(scenario())


def test_a_changed_template_is_another_revision(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, record, first, _draft = await _synced(ready, "revision")
        assert await world.store.record_template(world.ctx, record) == first
        second = await world.store.record_template(
            world.ctx, replace(record, body="Another wording."))
        assert second != first
        old = await world.store.get_template(world.ctx, first)
        assert old.body == record.body and old.status is not TemplateStatus.APPROVED
        assert await world.store.template_name(world.ctx, world.account_id, first) is None
        assert (await world.store.template_name(
            world.ctx, world.account_id, second)).name == record.name
        with pytest.raises(PolicyRefused):
            await world.flows.draft_template(world.ctx, world.interaction.id, first)

    run(scenario())


@pytest.mark.parametrize("change", [
    "name = 'other'", "language = 'ar'", "body = 'Other.'", "external_id = 'other'",
    "retired_at = null",
])
def test_the_database_keeps_a_recorded_wording(ready, change) -> None:  # noqa: F811
    """A second writer cannot change a revision underneath an approval either."""

    async def scenario() -> None:
        world, record, first, _draft = await _synced(ready, "sealed")
        await world.store.record_template(world.ctx, replace(record, body="Another wording."))
        where = first if change.startswith("retired") else await world.store.record_template(
            world.ctx, replace(record, body="Another wording."))
        with pytest.raises(Exception, match="template revision"):
            await world.ready.migrator.execute(
                f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
                f"update conv_message_templates set {change} where id = '{where}';")

    run(scenario())


# -- Telegram module item 12: an execution that was not recorded -------------

async def _edited(world) -> None:
    """The person edited their message, and the reply was drafted again."""
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        f"update conv_interactions set revision = 1 where id = '{world.interaction.id}';\n"
        "reset kazsocial.tenant_id;")
    world.interaction = await world.store.get_interaction(world.ctx, world.interaction.id)
    now = datetime.now(timezone.utc)
    draft = Draft(
        id=DraftId(new_id()), account_id=world.account_id, action=world.action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=world.interaction.id,
        conversation_id=world.conversation_id,
    )
    await world.store.create_draft(world.ctx, draft, DraftVersion(
        id=new_id(), draft_id=draft.id, number=1, text="Second wording.", language="en",
        written_at=now, by_agent=True,
    ))
    world.draft_id = draft.id


@pytest.mark.parametrize("name", ["public-reply", "private-reply"])
def test_an_approved_reply_to_an_edited_message_is_recorded_sent(ready, caplog, name) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, name, f"edited-{name}")
        await _edited(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await private._approve_and_resume(world)
        assert world.sender.sent == ["Second wording."]
        (request,) = world.desk.requests
        assert await world.ready.migrator.fetch_text(
            f"select executed_at is not null from approval_requests where id = '{request}'",
        ) == "t"
        assert "was not recorded" not in caplog.text

    run(scenario())


def test_a_send_that_waits_for_the_platform_is_not_reported_unread(ready, caplog) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "waits")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

        async def later(ctx, permit, account_id, in_reply_to, content):
            refused = RefusedBeforeEffect("Slow down. تمهّل.", reason="rate_limited")
            refused.not_before = datetime.now(timezone.utc) + timedelta(minutes=2)
            raise refused

        world.sender.reply = later
        caplog.set_level(logging.INFO)
        await private._approve_and_resume(world)
        said = [r for r in caplog.records if "completion" in r.getMessage()
                or "approved send" in r.getMessage().lower()]
        assert said and all(r.levelno < logging.WARNING for r in said)
        assert "could not be read" not in caplog.text

    run(scenario())


# -- finding 8: a setting changed before the handoff is seen ------------------

async def _sql(world, statement: str) -> None:
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        f"{statement};\nreset kazsocial.tenant_id;")


def _answers(method: str, value):
    """Change one organisation rule the governor reads through its policy port."""

    async def change(world) -> None:
        async def said(*args, **kwargs):
            del args, kwargs
            return value(world)

        store = world.governor._moderation if method == "policies" else world.governor._policies
        setattr(store, method, said)

    return change


def _approval(value):
    async def change(world) -> None:
        for key in ("governor.private_approval", "governor.public_approval"):
            await private._set(world, value, key)

    return change


async def _circuit_default_closed(world) -> None:
    await private._set(world, "closed", "governor.circuit.default")


async def _circuit_closed(world) -> None:
    use = "private_message" if world.conversation_id else "mention"
    await _sql(world, (
        "insert into governor_circuits (id, tenant_id, account_id, use, mode, members_allowed) "
        f"values ('{new_id()}', '{world.tenant}', '{world.account_id}', '{use}', "
        "'closed', false)"))


_CHANGES = {
    "approval-now-required": _approval("required"),
    "approval-unset": _approval(None),
    "circuit-default-closed": _circuit_default_closed,
    "circuit-closed": _circuit_closed,
    "quiet-hours": _answers("quiet_hours", lambda world: (QuietHours(
        id=new_id(), weekdays=tuple(range(7)), start=time(0, 0), end=time(23, 59, 59),
        time_zone="UTC", action=QuietAction.HOLD),)),
    "blackout": _answers("blackout_periods", lambda world: (BlackoutPeriod(
        id=new_id(), reason=BlackoutReason.CUSTOM,
        start=world.now - timedelta(days=1), end=world.now + timedelta(days=1)),)),
    "posting-cap": _answers("posting_caps", lambda world: PostingCaps(
        account_id=world.account_id, replies_per_day=0, dms_per_day=0)),
    "crisis": _answers("crisis_mode", lambda world: CrisisMode(
        world.workspace, CrisisLevel.ACTIVE)),
    "subject-forbidden": _answers("subject_policies", lambda world: (SubjectPolicy(
        id=new_id(), subject="wording", terms=("wording",),
        level=SubjectLevel.FORBIDDEN),)),
    "moderation": _answers("policies", lambda world: (object(),)),
    "option-off": private.repair._v_option_off,
    "stop-switch": private.repair._v_stop_switch,
}


def _at_the_handoff(world, change) -> None:
    """Run *change* at the last step of the delivery before the handoff."""
    real = world.flows._effects.renew

    async def renew(ctx, record):
        await change(world)
        return await real(ctx, record)

    world.flows._effects.renew = renew


@pytest.mark.parametrize("is_private", [False, True], ids=["public", "private"])
@pytest.mark.parametrize("name", list(_CHANGES))
def test_a_setting_changed_before_the_handoff_is_seen(ready, name, is_private) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, is_private, f"set-{name}-{is_private}")
        _at_the_handoff(world, _CHANGES[name])
        await _attempt(
            private._send(world) if is_private
            else world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id))
        assert world.sender.sent == []

    run(scenario())


@pytest.mark.parametrize("name", ["approval-now-required", "crisis"])
def test_a_setting_changed_after_the_permit_is_seen(ready, name) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, f"permit-{name}")
        real = world.governor.permit

        async def permit(ctx, decision_id):
            found = await real(ctx, decision_id)
            await _CHANGES[name](world)
            return found

        world.governor.permit = permit
        await _attempt(private._send(world))
        assert world.sender.sent == []

    run(scenario())


@pytest.mark.parametrize("change", ["paused", "policy"])
def test_a_flow_changed_before_the_handoff_is_seen(ready, change) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, f"flow-{change}")

        async def alter(world) -> None:
            if change == "paused":
                await _sql(world, "update flows set status = 'paused'")
            else:
                policy = new_id()
                await _sql(world, (
                    "insert into approval_policies "
                    "(id, tenant_id, action, required_approvals, priority) values "
                    f"('{policy}', '{world.tenant}', 'conversations.reply', 1, 0);\n"
                    "update flows set approval = 'policy', "
                    f"approval_policy_id = '{policy}'"))

        _at_the_handoff(world, alter)
        await _attempt(private.repair._route_automatic(world))
        assert world.sender.sent == []

    run(scenario())


def test_the_first_reply_of_a_day_is_not_counted_against_itself(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "limit-one")
        await _sql(world, (
            "insert into governor_circuits (id, tenant_id, account_id, use, mode, "
            f"per_person_per_day) values ('{new_id()}', '{world.tenant}', "
            f"'{world.account_id}', 'mention', 'open', 1)"))
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_an_approved_reply_whose_words_changed_at_the_handoff_is_not_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "text-live")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

        async def newer(world) -> None:
            await world.store.add_version(world.ctx, DraftVersion(
                id=new_id(), draft_id=world.draft_id, number=2, text="Other words.",
                language="en", written_at=datetime.now(timezone.utc), by_agent=True))

        _at_the_handoff(world, newer)
        await private._approve_and_resume(world)
        assert world.sender.sent == []

    run(scenario())


# -- finding 9: one stopped account does not hide another's cards ------------

async def _another_account(world):
    now = datetime.now(timezone.utc)
    account_id = await world.store.save_account(world.ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(world.workspace)),
        network=NetworkId("x.network"), external_id=f"b-{world.label}-{uuid4().hex[:8]}", handle="second",
        status=AccountStatus.CONNECTED, connected_at=now, reply_window=ReplyWindow.NONE,
    ))
    person_id = await world.store.upsert_person(world.ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        external_user_id=f"pb-{world.label}", handle="pb", first_seen=now, last_seen=now,
    ))
    return account_id, person_id


async def _waiting_for(world, account_id, person_id, tag: str) -> None:
    """One more public message to this account, its reply waiting for a person."""
    now = datetime.now(timezone.utc)
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=f"{tag}-{world.label}",
        visibility=Visibility.PUBLIC, occurred_at=now, received_at=now, person_id=person_id,
        text="hello", language="en",
    )
    await world.store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream=f"s-{tag}", receive_via=IntakeReceive.POLLING,
        cursor=tag, last_polled_at=now,
    ), (interaction,))
    draft_id = DraftId(new_id())
    await world.store.create_draft(world.ctx, Draft(
        id=draft_id, account_id=account_id, action="conversations.reply",
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text="Hello back.", language="en",
        written_at=now, by_agent=True,
    ))
    await world.flows.reply_now(world.ctx, interaction.id, draft_id)


async def _crowded(world, stopped_account):
    """Two cards at a time; the stopped account holds the three oldest."""
    await private._set(world, "required", "governor.public_approval")
    world.desk = private._Desk(world)
    world.flows._approvals = world.desk
    for n in range(3):
        await _waiting_for(world, world.account_id, world.person_id, f"a{n}")
    account_id, person_id = await _another_account(world)
    await _waiting_for(world, account_id, person_id, "b")
    await _sql(world, "update flow_runs set cards_sent_at = null, card_next_attempt_at = null")
    sent: list = []

    async def send_card(ctx, interaction, request_id, draft, version):
        del ctx, request_id, draft, version
        if interaction.account_id == world.account_id:
            raise stopped_account
        sent.append(interaction.account_id)
        return []

    world.desk.send_card = send_card
    real = world.flows._store.waiting_runs_without_cards

    async def two(ctx, **kwargs):
        return await real(ctx, **{**kwargs, "limit": 2})

    world.flows._store.waiting_runs_without_cards = two
    return account_id, sent


@pytest.mark.parametrize("why", [
    KillSwitchEngaged("account"), PolicyRefused("wait", policy_id="approval.request"),
], ids=["stopped", "waits"])
def test_one_accounts_stuck_cards_do_not_hide_anothers(ready, why) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, f"crowd-{why.__class__.__name__}")
        other, sent = await _crowded(world, why)
        await world.flows._resume_completed(world.ctx)
        assert sent == [other]
        # What could not be sent has a time of its own, so it is not at the head
        # of every later read.
        assert await world.ready.migrator.fetch_text(
            "select count(*) filter (where card_next_attempt_at > now()) "
            f"from flow_runs where tenant_id = '{world.tenant}' "
            f"and account_id = '{world.account_id}' and cards_sent_at is null") >= "1"

    run(scenario())


def test_stuck_cards_do_not_hide_anothers_from_the_drain(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "crowd-drain")
        other, sent = await _crowded(world, KillSwitchEngaged("account"))
        await world.flows._drain_cards(world.ctx)
        await world.flows._drain_cards(world.ctx)
        assert sent == [other]

    run(scenario())
