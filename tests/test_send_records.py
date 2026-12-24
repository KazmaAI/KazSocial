"""What is stored about a send must stay true when a step after it fails.

Each test reproduces one failure a reviewer showed with real Postgres. The
platform here is a fake that remembers what reached it, so ``reconcile`` can
answer from that memory, and every process death is a ``BaseException`` that
no handler in the send path catches.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import DraftVersion, ProposedAction

import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


class _Died(BaseException):
    """The process stops here. Nothing in the send path catches it."""


async def _world(ready):
    world = await repair._resume_org(ready, hold=False)
    sender = world.sender
    sender.delivered = set()
    sender.answer = "truth"
    sender.asks = 0
    plain = sender.reply

    async def reply(ctx, permit, account_id, in_reply_to, content):
        before = getattr(sender, "before_send", None)
        if before is not None:
            await before()
        result = await plain(ctx, permit, account_id, in_reply_to, content)
        sender.delivered.add(content.extras["effect_id"])
        after = getattr(sender, "after_send", None)
        if after is not None:
            await after()
        return result

    async def reconcile(ctx, account_id, effect_id):
        del ctx, account_id
        sender.asks += 1
        if sender.answer == "cannot":
            return EffectResult(Outcome.UNKNOWN, effect_id)
        found = effect_id in sender.delivered
        return EffectResult(
            Outcome.DONE if found else Outcome.REFUSED, effect_id,
            external_id="resumed" if found else None,
        )

    sender.reply = reply
    sender.reconcile = reconcile
    return world


async def _require_role(ready, world) -> str:
    """A role the policy requires, held by the reviewer."""
    role = str(new_id())
    tenant = repair._RESUME_TENANT
    await ready.migrator.execute(
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'must-{role[-8:]}', 'Required', 'مطلوب')"
    )
    await ready.migrator.execute(
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{tenant}', '{world.member}', '{role}', 'tenant')"
    )
    await ready.migrator.execute(
        f"update approval_policies set required_role_ids = array['{role}']::uuid[] "
        f"where tenant_id = '{tenant}'"
    )
    world.required_role = role
    return role


async def _approved(ready, world, label: str) -> dict:
    """A waiting reply whose approval a person has just pressed."""
    case = await repair._waiting_reply(ready, world, label, f"Approved wording {label}.")
    world.channel.press(f"approve:{case['card']}")
    await world.desk.receive(world.ctx, {}, b"{}")
    return case


async def _value(ready, sql: str) -> str:
    return str(await ready.migrator.fetch_text(sql))


async def _story(ready, case) -> dict:
    """What approval, run, effect and publication each say."""
    effect = (
        "from effect_journal where idempotency_key = "
        f"'conversations.reply:{case['interaction']}:1'"
    )
    return {
        "executed": await _value(
            ready,
            "select (executed_at is not null)::text from approval_requests "
            f"where id = '{case['request']}'",
        ),
        "claimed": await _value(
            ready,
            "select (claimed_at is not null)::text from approval_requests "
            f"where id = '{case['request']}'",
        ),
        "run": await repair._run_state(ready, case["run"]),
        "effect": await _value(ready, f"select coalesce(max(status), '') {effect}"),
        "publication": await _value(
            ready,
            "select coalesce(max(state), '') from conv_publications "
            f"where draft_id = '{case['draft']}'",
        ),
    }


_SENT = {
    "executed": "true", "claimed": "true", "run": "done", "effect": "done",
    "publication": "published",
}


async def _new_version(ready, world, case) -> None:
    await world.store.add_version(world.ctx, DraftVersion(
        id=new_id(), draft_id=case["draft"], number=2, text="Newer wording.", language="en",
        written_at=datetime.now(timezone.utc), by_agent=True,
    ))


async def _lose_role(ready, world, case) -> None:
    del case
    await ready.migrator.execute(
        f"delete from member_roles where role_id = '{world.required_role}'"
    )


@pytest.mark.parametrize("change", [_new_version, _lose_role], ids=["new_version", "lost_role"])
def test_a_change_during_the_send_does_not_stop_the_record(ready, change) -> None:
    """The message left. Whether it would still be allowed does not decide the record."""

    async def scenario() -> None:
        world = await _world(ready)
        await _require_role(ready, world)
        case = await _approved(ready, world, change.__name__.strip("_"))

        async def during():
            await change(ready, world, case)

        world.sender.before_send = during
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == [f"Approved wording {change.__name__.strip('_')}."]
        assert await _story(ready, case) == _SENT
        assert await repair._completion(ready, case["request"], "approved") == "dispatched"

    run(scenario())


def test_a_failed_record_is_not_a_failed_send(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready)
        case = await _approved(ready, world, "unrecorded")

        async def broken(ctx, request_id):
            raise RuntimeError("the database went away")

        world.desk._executed = broken
        released = []
        release = world.store.release_interaction_text

        async def noted(ctx, interaction_id):
            released.append(interaction_id)
            await release(ctx, interaction_id)

        world.store.release_interaction_text = noted
        await world.flows._resume_completed(world.ctx)
        story = await _story(ready, case)
        assert (story["run"], story["effect"], story["publication"]) == (
            "done", "done", "published",
        )
        assert await repair._completion(ready, case["request"], "approved") == "dispatched"
        assert released == [case["interaction"]]

    run(scenario())


def test_an_execution_is_not_recorded_without_a_done_effect(ready) -> None:
    """The guard no longer asks whether it still permits; it asks whether it happened."""

    async def scenario() -> None:
        world = await _world(ready)
        case = await _approved(ready, world, "nothing-sent")
        await ready.migrator.execute(
            f"update approval_requests set claimed_at = now() where id = '{case['request']}'"
        )
        with pytest.raises(Exception, match="for an effect that was done"):
            await ready.migrator.execute(
                "update approval_requests set executed_at = now() "
                f"where id = '{case['request']}'"
            )

    run(scenario())


async def _with_effects(ready, world) -> None:
    """The host as the runtime composes it: it can reach the journal."""
    world.host = repair.Host(
        repair._Registry(world.sender), world.store, world.flows, world.flows._effects,
    )


async def _die_during_send(world, *, delivered: bool) -> None:
    async def die():
        raise _Died

    name = "after_send" if delivered else "before_send"
    setattr(world.sender, name, die)
    with pytest.raises(_Died):
        await world.flows._resume_completed(world.ctx)
    setattr(world.sender, name, None)


async def _passes(ready, world, case, count: int) -> None:
    """Real worker passes, each with every stored wait already over."""
    for _ in range(count):
        await ready.migrator.execute(
            "update domain_events set next_attempt_at = null "
            f"where aggregate_id = '{case['request']}' and status = 'pending'"
        )
        if await _value(ready, "select to_regclass('flow_reconciliations') is not null") in ("t", "True"):
            await ready.migrator.execute(
                "update flow_reconciliations set next_at = now() "
                f"where tenant_id = '{repair._RESUME_TENANT}'"
            )
        await repair._work(world.ctx, world.host, world.flows)


async def _make_stale(ready, case) -> None:
    await ready.migrator.execute(
        "update effect_journal set created_at = now() - interval '5 minutes', "
        "started_at = now() - interval '5 minutes' "
        f"where idempotency_key = 'conversations.reply:{case['interaction']}:1'"
    )


async def _told(ready, case, event_type: str) -> list[str]:
    found = await _value(
        ready,
        "select coalesce(string_agg(payload->>'reason_en' || '|' || (payload->>'reason_ar'), "
        "';'), '') from domain_events "
        f"where event_type = '{event_type}' and payload->>'run_id' = '{case['run']}'",
    )
    return [item for item in found.split(";") if item]


@pytest.mark.parametrize("delivered", [True, False], ids=["delivered", "not_delivered"])
def test_a_send_left_running_is_asked_about_and_never_sent_again(ready, delivered) -> None:
    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, f"died-{delivered}")
        await _die_during_send(world, delivered=delivered)
        sent = list(world.sender.sent)
        # Past the last attempt of the completion event, the send still unsettled.
        await _passes(ready, world, case, 12)
        assert await repair._run_state(ready, case["run"]) == "waiting_for_approval"
        assert world.sender.asks == 0, "a live delivery was asked about"
        await _make_stale(ready, case)
        asked_inside = []
        reconcile = world.sender.reconcile

        async def watched(ctx, account_id, effect_id):
            asked_inside.append(ready.app.in_transaction())
            return await reconcile(ctx, account_id, effect_id)

        world.sender.reconcile = watched
        await _passes(ready, world, case, 3)
        assert asked_inside == [False]
        assert world.sender.sent == sent, "it was sent again"
        story = await _story(ready, case)
        assert story["claimed"] == "true"
        if delivered:
            assert (story["run"], story["effect"], story["publication"]) == (
                "done", "reconciled_done", "published",
            )
        else:
            assert (story["run"], story["effect"], story["publication"], story["executed"]) == (
                "refused", "reconciled_absent", "failed", "false",
            )
            told = await _told(ready, case, "flows.run_refused")
            assert len(told) == 1 and "not delivered" in told[0] and "لم تُسلَّم" in told[0]

    run(scenario())


def test_a_platform_that_cannot_answer_ends_with_a_person(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, "cannot")
        await _die_during_send(world, delivered=True)
        world.sender.answer = "cannot"
        await _make_stale(ready, case)
        sent = list(world.sender.sent)
        waits = []
        for _ in range(12):
            await _passes(ready, world, case, 1)
            waits.append(float(await _value(
                ready,
                "select coalesce(max(extract(epoch from next_at - updated_at)), 0)::text "
                f"from flow_reconciliations where tenant_id = '{repair._RESUME_TENANT}'",
            )))
        assert world.sender.asks == 8
        assert waits[:8] == sorted(waits[:8]) and waits[0] > 0 and waits[7] > waits[0]
        assert world.sender.sent == sent
        story = await _story(ready, case)
        assert (story["run"], story["effect"], story["publication"], story["executed"]) == (
            "unknown", "unknown", "outcome_unknown", "false",
        )
        told = await _told(ready, case, "flows.run_unknown")
        assert len(told) == 1 and "person" in told[0] and "شخص" in told[0]

    run(scenario())


async def _raise_lost_answer() -> None:
    raise RuntimeError("the answer was lost")


def test_an_unknown_send_found_delivered_settles_all_four_at_once(ready) -> None:
    """One answer from the platform: approval, run, effect and publication together."""

    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, "lost-answer")
        world.sender.after_send = _raise_lost_answer
        await world.flows._resume_completed(world.ctx)
        assert await _story(ready, case) == {
            "executed": "false", "claimed": "true", "run": "unknown", "effect": "unknown",
            "publication": "outcome_unknown",
        }
        effect_id = await _value(
            ready,
            "select id::text from effect_journal where idempotency_key = "
            f"'conversations.reply:{case['interaction']}:1'",
        )
        await world.host.settle(world.ctx, "x.network", case["account"], UUID(effect_id))
        assert await _story(ready, case) == {**_SENT, "effect": "reconciled_done"}
        assert world.sender.sent == ["Approved wording lost-answer."]

    run(scenario())


def test_an_execution_lost_after_the_run_was_settled_is_recorded_later(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, "died-before-record")

        async def die(ctx, request_id):
            raise _Died

        executed = world.desk._executed
        world.desk._executed = die
        with pytest.raises(_Died):
            await world.flows._resume_completed(world.ctx)
        world.desk._executed = executed
        await _passes(ready, world, case, 2)
        assert await _story(ready, case) == _SENT
        assert len(world.sender.sent) == 1

    run(scenario())


@pytest.mark.parametrize("change", [_lose_role, _new_version], ids=["lost_role", "new_version"])
def test_recovery_after_a_claim_sends_nothing_the_approval_no_longer_permits(
    ready, change,
) -> None:
    """Claimed, nothing journalled, and the permission gone before the send."""

    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        await _require_role(ready, world)
        case = await _approved(ready, world, f"withdrawn-{change.__name__.strip('_')}")
        perform = world.flows._effects.perform

        async def die(*args, **kwargs):
            raise _Died

        world.flows._effects.perform = die
        with pytest.raises(_Died):
            await world.flows._resume_completed(world.ctx)
        world.flows._effects.perform = perform
        await change(ready, world, case)
        await _passes(ready, world, case, 3)
        assert world.sender.sent == []
        story = await _story(ready, case)
        assert (story["claimed"], story["executed"], story["effect"]) == ("true", "false", "")
        assert story["run"] == "refused"
        told = await _told(ready, case, "flows.run_refused")
        assert len(told) == 1 and "no longer permits" in told[0] and "لم يعد" in told[0]

    run(scenario())


@pytest.mark.parametrize("which", ["same_draft", "another_draft", "no_approval"])
def test_reply_now_is_refused_while_a_waiting_run_holds_the_interaction(ready, which) -> None:
    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        if which == "no_approval":
            # Nothing asks for a person, so only the waiting run stands in the way.
            await ready.migrator.execute(
                "update tenant_settings set value = '\"none\"'::jsonb "
                f"where tenant_id = '{repair._RESUME_TENANT}' "
                "and key = 'governor.public_approval'"
            )
        case = await repair._waiting_reply(ready, world, which, f"Approved wording {which}.")
        now = datetime.now(timezone.utc)
        draft = case["draft"]
        if which != "same_draft":
            draft = await repair._draft(
                world.store, world.ctx, case["account"], case["interaction"], "Other wording.", now,
            )
        if which == "another_draft":
            other = await world.governor._open_request(world.ctx, ProposedAction(
                action="conversations.reply", account_id=case["account"],
                interaction_id=case["interaction"], person_id=case["person"],
                text="Other wording.",
            ), draft, 1)
            await ready.migrator.execute(
                "insert into approval_decisions "
                "(id, tenant_id, request_id, decided_by, decision, channel) "
                f"values ('{new_id()}', '{repair._RESUME_TENANT}', '{other}', "
                f"'{world.member}', 'approve', 'desk')"
            )
        if which == "same_draft":
            world.channel.press(f"approve:{case['card']}")
            await world.desk.receive(world.ctx, {}, b"{}")
        permits = []
        permit = world.governor.permit

        async def counted(ctx, decision_id):
            permits.append(decision_id)
            return await permit(ctx, decision_id)

        world.governor.permit = counted
        with pytest.raises(PolicyRefused) as refused:
            await world.flows.reply_now(world.ctx, case["interaction"], draft)
        assert "waiting for approval" in refused.value.safe_message
        assert "ينتظر الاعتماد" in refused.value.safe_message
        assert permits == [] and world.sender.sent == []
        world.governor.permit = permit
        assert await repair._run_state(ready, case["run"]) == "waiting_for_approval"
        # The waiting draft goes out once, on its own approval, and only that one.
        if which != "same_draft":
            world.channel.press(f"approve:{case['card']}")
            await world.desk.receive(world.ctx, {}, b"{}")
        await _passes(ready, world, case, 2)
        assert world.sender.sent == [f"Approved wording {which}."]
        assert await _story(ready, case) == _SENT

    run(scenario())


def test_an_approval_is_not_executed_by_another_drafts_send(ready) -> None:
    """The journal key is the same for two drafts of one version: the draft decides."""

    async def scenario() -> None:
        world = await _world(ready)
        case = await repair._waiting_reply(ready, world, "borrowed", "Same words.")
        other = await repair._draft(
            world.store, world.ctx, case["account"], case["interaction"], "Same words.",
            datetime.now(timezone.utc),
        )
        world.channel.press(f"approve:{case['card']}")
        await world.desk.receive(world.ctx, {}, b"{}")
        await world.flows._resume_completed(world.ctx)
        await ready.migrator.execute(
            "update conv_publications set draft_id = "
            f"'{other}' where draft_id = '{case['draft']}'"
        )
        await ready.migrator.execute(
            "alter table approval_requests disable trigger user; "
            f"update approval_requests set executed_at = null where id = '{case['request']}'; "
            "alter table approval_requests enable trigger user;"
        )
        await world.flows._resume_completed(world.ctx)
        assert (await _story(ready, case))["executed"] == "false"

    run(scenario())


# -- every place a worker can die ---------------------------------------------


async def _pass(worker) -> None:
    """One pass, and the asking it started beside the units."""
    await worker.pass_once()
    await worker.reconciled()


def _restart(ready, world, database=None):
    """A new process: a new flow service, host and worker over the same storage."""
    from kazsocial.modules.channels.services.desk import ApprovalDesk
    from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
    from kazsocial.modules.effects.services.service import EffectService
    from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
    from kazsocial.modules.flows.services.loop import FlowService
    from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
    from kazsocial.modules.runtime.services.worker import RuntimeWorker

    database = ready.app if database is None else database
    config = {"database": database}
    switches = PostgresKillSwitch(config)
    effects = EffectService(PostgresEffectJournal(config), switches, None)
    desk = ApprovalDesk(
        database, world.channel, world.governor._open_request, world.governor._mark_executed,
        registries=ready.started.registries, effects=effects,
    )
    desk.connection = world.desk.connection
    flows = FlowService(
        PostgresFlowStore(config), world.store, ready.started.registries, world.governor,
        effects, world.sender, approvals=desk, modules=ready.started.modules,
    )
    host = repair.Host(repair._Registry(world.sender), world.store, flows, effects)
    return RuntimeWorker(host, flows, organisations=(world.ctx,))


async def _clocks_run_out(ready, case) -> None:
    """Every lease and wait is over: the completion, the effect and the next ask."""
    await ready.migrator.execute(
        "update domain_events set next_attempt_at = null "
        f"where aggregate_id = '{case['request']}' and status = 'pending'"
    )
    await ready.migrator.execute(
        "update effect_journal set created_at = now() - interval '5 minutes', "
        "started_at = now() - interval '5 minutes' "
        f"where idempotency_key = 'conversations.reply:{case['interaction']}:1' "
        "and status in ('pending', 'running')"
    )
    await ready.migrator.execute(
        "update flow_reconciliations set next_at = now() "
        f"where tenant_id = '{repair._RESUME_TENANT}'"
    )


def _die_at(world, point: str) -> None:
    """Make the first process die at *point*. Only this world's objects are changed."""

    async def die(*args, **kwargs):
        raise _Died

    if point == "after_claim":
        world.flows._effects.perform = die
    elif point == "after_journal_row":
        world.flows._conversations = _DiesAtPublication(world.store)
    elif point == "during_send_not_arrived":
        world.sender.before_send = die
    elif point == "during_send_arrived":
        world.sender.after_send = die
    elif point == "after_send_before_record":
        world.flows._effects._journal.finish = die
    elif point == "after_journal_before_run":
        world.flows._store.finish_waiting = die
    else:
        record = world.desk._executed

        async def record_then_die(ctx, request_id):
            await record(ctx, request_id)
            raise _Died

        world.desk._executed = record_then_die


class _DiesAtPublication:
    def __init__(self, store) -> None:
        self._store = store

    def __getattr__(self, name):
        return getattr(self._store, name)

    async def record_publication(self, ctx, publication):
        raise _Died


_ABSENT = {
    "executed": "false", "claimed": "true", "run": "refused", "effect": "reconciled_absent",
    "publication": "failed",
}
#: Sends that reach the platform, and the story each crash point must end with.
_CRASHES = {
    "after_claim": (1, _SENT),
    "after_journal_row": (0, {**_ABSENT, "publication": ""}),
    "during_send_not_arrived": (0, _ABSENT),
    "during_send_arrived": (1, {**_SENT, "effect": "reconciled_done"}),
    "after_send_before_record": (1, {**_SENT, "effect": "reconciled_done"}),
    "after_journal_before_run": (1, _SENT),
    "after_record": (1, _SENT),
}


@pytest.mark.parametrize("point", list(_CRASHES))
def test_a_worker_that_dies_is_recovered_with_at_most_one_send(ready, point) -> None:
    sends, story = _CRASHES[point]

    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, point)
        _die_at(world, point)
        with pytest.raises(_Died):
            await world.flows._resume_completed(world.ctx)
        world.sender.before_send = world.sender.after_send = None
        for _ in range(3):
            await _clocks_run_out(ready, case)
            await _pass(_restart(ready, world))
        assert len(world.sender.delivered) == sends
        assert len(world.sender.sent) <= 1
        assert await _story(ready, case) == story
        assert await repair._completion(ready, case["request"], "approved") == "dispatched"
        slot = await repair._slot_count(ready, case)
        assert slot == ("0" if story["run"] == "refused" else "1")

    run(scenario())


@pytest.mark.parametrize("point", [None, "during_send_arrived", "during_send_not_arrived"])
def test_two_workers_at_once_send_at_most_once_and_tell_once(ready, point) -> None:
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase

    async def scenario() -> None:
        world = await _world(ready)
        await _with_effects(ready, world)
        case = await _approved(ready, world, f"two-{point}")
        if point is not None:
            _die_at(world, point)
            with pytest.raises(_Died):
                await world.flows._resume_completed(world.ctx)
            world.sender.before_send = world.sender.after_send = None

        async def slow() -> None:
            await asyncio.sleep(0.3)

        world.sender.before_send = slow
        databases = [
            PostgresDatabase({"dsn_ref": repair._APP_REF, "secrets": ready.vault})
            for _ in range(2)
        ]
        for _ in range(3):
            if point is not None:
                await _clocks_run_out(ready, case)
            await asyncio.gather(*(
                _pass(_restart(ready, world, database)) for database in databases
            ))
        arrived = point != "during_send_not_arrived"
        assert len(world.sender.delivered) == int(arrived)
        assert len(world.sender.sent) == int(arrived)
        expected = _SENT if point is None else _CRASHES[point][1]
        assert await _story(ready, case) == expected
        told = await _told(ready, case, "flows.run_refused")
        assert len(told) == int(not arrived)
        assert world.sender.asks <= 1

    run(scenario())
