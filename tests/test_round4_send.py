"""Round 4 of the outside review: nothing is sent twice, and a send that left is
never recorded as absent."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

import test_private_approval as private
import test_runtime_repair as repair
from test_private_approval import ready, run  # noqa: F401
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import KillSwitchEngaged, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import Conversation, ConversationId, Visibility
from kazsocial.modules.storage.ports import NotYet
from kazsocial.modules.effects.ports import EffectIntent, EffectStatus, delivery_is_stale
from kazsocial.modules.effects.services import service as effect_service
from test_reply_record_failures import _failing_record


async def _value(world, sql: str) -> str:
    return await world.ready.migrator.fetch_text(sql)


async def _age(world, effect_id, column: str, ago: str = "90 seconds") -> None:
    await world.ready.migrator.execute(
        f"update effect_journal set {column} = now() - interval '{ago}' "
        f"where id = '{effect_id}'")


def _intent(world) -> EffectIntent:
    return EffectIntent(
        kind="channel.test", target=str(world.account_id), idempotency_key=f"round4:{uuid4()}",
        request_digest="d",
    )


def _done(effect_id) -> EffectResult:
    return EffectResult(Outcome.DONE, effect_id, external_id="sent-round4")


# 1. A live retry is not reconciled as absent.

def test_a_retry_is_judged_by_its_own_start(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-retry")
        effects, journal = world.flows._effects, world.flows._effects._journal
        first = (await journal.begin(world.ctx, _intent(world))).record
        await journal.refuse(world.ctx, first.id, detail="wait")
        await _age(world, first.id, "created_at")
        retried = await journal.reclaim(world.ctx, first.id, reason="again")
        assert retried.claimed

        assert not delivery_is_stale(retried.record)
        assert await _value(world, (
            "select ask_from > now() from kazsocial_unresolved_effects("
            f"'{world.tenant}') where id = '{first.id}'")) == "t"
        with pytest.raises(PolicyRefused):
            await effects.record_reconciliation(
                world.ctx, first.id, EffectResult(Outcome.REFUSED, first.id),
                checked_by="test", account_id=world.account_id,
            )
        await _value(world, (
            f"select status from kazsocial_reconcile_effect('{world.tenant}', '{first.id}', "
            f"'{world.account_id}', 'reconciled_absent', null, '', 'test')"))
        assert (await journal.get(world.ctx, first.id)).status is EffectStatus.RUNNING

    run(scenario())


def test_a_live_send_renews_its_lease(ready, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(effect_service, "LEASE_RENEW_S", 0.05)

    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-lease")
        effects = world.flows._effects
        seen = []

        async def slow(record):
            await _age(world, record.id, "started_at")  # as if it ran for 90 s
            await asyncio.sleep(0.5)
            seen.append(delivery_is_stale(await effects.get(world.ctx, record.id)))
            return _done(record.id)

        result = await effects.perform(world.ctx, _intent(world), slow, autonomous=True)
        assert result.outcome is Outcome.DONE and seen == [False]

    run(scenario())


@pytest.mark.parametrize("outcome, stored", [
    (Outcome.DONE, "done"), (Outcome.UNKNOWN, "unknown"), (Outcome.REFUSED, "reconciled_absent"),
])
def test_what_a_live_send_found_beats_an_absent_answer(ready, outcome, stored) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, f"r4-late-{outcome.value}")
        effects = world.flows._effects

        async def late(record):
            await _age(world, record.id, "started_at")
            await effects.record_reconciliation(
                world.ctx, record.id, EffectResult(Outcome.REFUSED, record.id),
                checked_by="test", account_id=world.account_id,
            )
            return EffectResult(outcome, record.id, external_id="late")

        result = await effects.perform(world.ctx, _intent(world), late, autonomous=True)
        assert await _value(
            world, f"select status from effect_journal where id = '{result.effect_id}'",
        ) == stored

    run(scenario())


def test_a_reply_answered_absent_while_it_was_leaving_is_recorded_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-absent")
        real, sent = world.sender.send_private, []

        async def answered_absent(ctx, permit, account_id, thread, content):
            effect_id = content.extras["effect_id"]
            await _age(world, effect_id, "started_at")
            account = await world.flows._conversations.get_account(ctx, account_id)
            await world.flows._apply_reconciliation(
                ctx, effect_id, account_id, str(account.network),
                EffectResult(Outcome.REFUSED, effect_id), checked_by="test",
            )
            sent.append(content.text)
            return await real(ctx, permit, account_id, thread, content)

        world.sender.send_private = answered_absent
        result = await private._send(world)
        assert result.outcome is Outcome.DONE and len(sent) == 1
        where = f"account_id = '{world.account_id}'"
        assert await _value(world, (
            f"select status from effect_journal where id = '{result.effect_id}'")) == "done"
        assert await _value(world, (
            f"select string_agg(state, ',') from conv_publications where {where}")) == "published"
        assert await _value(world, (
            f"select string_agg(status, ',') from flow_runs where {where}")) == "done"
        assert await _value(world, (
            f"select count(*) from flow_answers where {where} "
            f"and effect_id = '{result.effect_id}'")) == "1"

    run(scenario())


def test_a_send_whose_lease_was_taken_does_not_leave(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-taken")
        store = world.flows._conversations
        record = store.record_publication

        async def answered_before_dispatch(ctx, publication):
            found = await record(ctx, publication)
            await world.ready.migrator.execute(
                "update effect_journal set status = 'reconciled_absent' "
                f"where id = '{publication.effect_id}'")
            return found

        store.record_publication = answered_before_dispatch
        result = await private._send(world)
        assert world.sender.sent == [] and result.outcome is Outcome.REFUSED

    run(scenario())


def test_an_approved_reply_answered_absent_while_leaving_ends_as_sent(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "private-reply", "r4-absent-wait")
        real, sent = world.sender.send_private, []

        async def answered_absent(ctx, permit, account_id, thread, content):
            effect_id = content.extras["effect_id"]
            await _age(world, effect_id, "started_at")
            account = await world.flows._conversations.get_account(ctx, account_id)
            await world.flows._apply_reconciliation(
                ctx, effect_id, account_id, str(account.network),
                EffectResult(Outcome.REFUSED, effect_id), checked_by="test",
            )
            sent.append(content.text)
            return await real(ctx, permit, account_id, thread, content)

        world.sender.send_private = answered_absent
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await private._approve_and_resume(world)
        assert len(sent) == 1
        where = f"account_id = '{world.account_id}'"
        assert await _value(world, (
            f"select string_agg(status, ',') from flow_runs where {where}")) == "done"
        assert await _value(world, (
            f"select string_agg(state, ',') from conv_publications where {where}")) == "published"

    run(scenario())


# 5. An answer about an effect settles one publication, its last attempt's.

@pytest.mark.parametrize("earlier", ["failed", "pending"])
@pytest.mark.parametrize("external", ["ext-r4", None], ids=["id", "no-id"])
def test_an_answer_settles_the_last_attempt_only(ready, earlier, external) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, f"r4-attempts-{earlier}-{external}")
        _failing_record(world, 9)
        sent = await private._send(world)
        where = f"account_id = '{world.account_id}'"
        await world.ready.migrator.execute(
            f"update effect_journal set status = 'unknown', external_id = null "
            f"where id = '{sent.effect_id}'")
        await world.ready.migrator.execute(
            "insert into conv_publications (id, tenant_id, account_id, action, state, "
            "effect_id, created_at) select "
            f"'{uuid4()}', tenant_id, account_id, action, '{earlier}', effect_id, "
            f"created_at - interval '1 minute' from conv_publications where {where}")
        account = await world.flows._conversations.get_account(world.ctx, world.account_id)
        await world.flows._apply_reconciliation(
            world.ctx, sent.effect_id, world.account_id, str(account.network),
            EffectResult(Outcome.DONE, sent.effect_id, external_id=external), checked_by="test",
        )
        assert await _value(world, (
            "select string_agg(state || ':' || coalesce(external_id, '-'), ',' "
            f"order by created_at) from conv_publications where {where}"
        )) == f"failed:-,published:{external or '-'}"
        assert await _value(world, (
            f"select status from effect_journal where id = '{sent.effect_id}'"
        )) == "reconciled_done"

    run(scenario())


# 13. A dispatch refusal leaves a run a person can see.

async def _refused_runs(world) -> str:
    return await _value(world, (
        "select count(*) || ':' || count(e.id) from flow_runs r left join domain_events e "
        "on e.aggregate_id = r.id::text and e.event_type = 'flows.run_refused' "
        f"where r.account_id = '{world.account_id}' and r.status = 'refused'"
    ))


def test_an_action_the_network_does_not_bind_leaves_a_refused_run(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r4-unbound")
        world.flows._adapters = repair._UnboundNetwork()
        await repair._route_automatic(world)
        assert await _refused_runs(world) == "1:1"
        assert await _value(world, (
            "select count(*) from effect_journal "
            f"where target = '{world.account_id}'")) == "0"

    run(scenario())


def test_a_private_send_with_nowhere_to_go_leaves_a_refused_run(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-no-thread")

        async def no_thread(ctx, record):
            return "runtime.dispatch"

        world.flows._private_problem = no_thread
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.send_private")
        assert await _refused_runs(world) == "1:1"

    run(scenario())


# 14. An older or repeated report does not move a newer reply window.

def test_only_a_later_report_moves_the_reply_window(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-window")
        store = world.flows._conversations
        account = await store.get_account(world.ctx, world.account_id)
        now = datetime.now(timezone.utc).replace(microsecond=0)

        def thread(at: int, window: int | None) -> Conversation:
            return Conversation(
                id=ConversationId(new_id()), account_id=world.account_id,
                network=account.network, external_id="r4-thread",
                visibility=Visibility.PRIVATE, started_at=now,
                last_activity_at=now + timedelta(hours=at),
                reply_window_ends_at=None if window is None else now + timedelta(days=window),
            )

        async def after(at: int, window: int | None) -> int | None:
            found = await store.upsert_conversation(world.ctx, thread(at, window))
            ends = (await store.get_conversation(world.ctx, found)).reply_window_ends_at
            return None if ends is None else round((ends - now) / timedelta(days=1))

        assert await after(0, None) is None
        assert await after(-1, 2) == 2  # nothing was stored: the one report is kept
        assert await after(5, 7) == 7
        assert await after(1, 6) == 7  # an older message, delivered late
        assert await after(5, 9) == 7  # the same message again
        assert await after(6, None) == 7  # a later one that states no window
        assert await after(3, 8) == 7  # older than the last, newer than the window's
        assert await after(8, 1) == 1  # a later one may shorten it

    run(scenario())


# 15. No deferred attempt starts after the bound.

async def _a_day_later(world) -> None:
    await world.ready.migrator.execute(
        "update effect_journal set created_at = now() - interval '25 hours' "
        f"where tenant_id = '{world.tenant}' and target = '{world.account_id}'")


def test_an_automatic_retry_started_past_the_bound_does_not_leave(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "r4-late-auto")
        calls = private._limited(world, times=1)  # asks for one hour, once
        with pytest.raises(NotYet):
            await repair._route_automatic(world, "flows.answer")
        await _a_day_later(world)  # the worker was away
        await repair._route_automatic(world, "flows.answer")
        ended = await private._run_of(world)
        assert world.sender.sent == [] and len(calls) == 1
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert "longer than a reply may wait" in told, told

    run(scenario())


def test_an_approved_retry_started_past_the_bound_does_not_leave(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, calls = await private._rate_limited_approval(ready, "r4-late-approved")
        await _a_day_later(world)
        await private._due_now(world)
        await world.flows._resume_completed(world.ctx)
        ended = await private._run_of(world)
        assert world.sender.sent == [] and len(calls) == 1
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert "longer than a reply may wait" in told, told

    run(scenario())


# 4. What ends the right to send stops it at the handoff.

async def _unsent_at_source(world) -> None:
    await world.flows._conversations.mark_content_deleted(
        world.ctx, world.account_id, world.interaction.external_id, datetime.now(timezone.utc))


async def _source_erased(world) -> None:
    await world.ready.migrator.execute(
        "update conv_interactions set source_erased_at = now() "
        f"where id = '{world.interaction.id}'")


def _person(column: str, value: str):
    async def change(world) -> None:
        await world.ready.migrator.execute(
            f"update conv_people set {column} = {value} where id = '{world.person_id}'")

    return change


async def _suspend(world, status: str = "suspended") -> None:
    await world.ready.migrator.execute(
        f"update tenants set status = '{status}' where id = '{world.tenant}'")


_REVOCATIONS = {
    "deleted": (_unsent_at_source, ("deleted on its network", "was erased")),
    "erased": (_source_erased, ("was erased",)),
    "blocked": (_person("blocked_us", "true"), ("blocked the account",)),
    "restricted": (_person("restricted", "true"), ("opted out or is restricted",)),
    "opted_out": (_person("tags", "'{never_reply}'"), ("opted out or is restricted",)),
}


def _while_the_token_is_taken(world, change, *, before: bool) -> None:
    """*change* commits after the last gate, just before or after the token is taken."""
    store = world.flows._conversations
    take = store.take_reply_token

    async def changing(*args):
        if before:
            await change(world)
        found = await take(*args)
        if not before:
            await change(world)
        return found

    store.take_reply_token = changing


@pytest.mark.parametrize("before", [True, False], ids=["before-take", "after-take"])
@pytest.mark.parametrize("name", list(_REVOCATIONS))
def test_a_revoked_reply_does_not_leave(ready, name, before) -> None:  # noqa: F811
    change, words = _REVOCATIONS[name]

    async def scenario() -> None:
        world = await private._sending_world(ready, True, f"r4-{name}-{before}")
        await private._hold_token(world)
        _vault, seen = private._tokens(world)
        _while_the_token_is_taken(world, change, before=before)
        result = await private._send(world)
        assert seen == [] and world.sender.sent == []
        assert result.outcome is Outcome.REFUSED
        where = f"account_id = '{world.account_id}'"
        assert await _value(world, (
            f"select string_agg(state, ',') from conv_publications where {where}")) == "failed"
        ended = await private._run_of(world)
        assert ended.status.value == "refused"
        (told,) = await private._told(world, ended.id)
        assert any(said in told for said in words), told

    run(scenario())


def test_a_suspension_during_the_token_read_holds_the_reply(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-suspend")
        await private._hold_token(world)
        _vault, seen = private._tokens(world)
        _while_the_token_is_taken(world, _suspend, before=False)
        try:
            with pytest.raises(KillSwitchEngaged):
                await private._send(world)
            assert seen == [] and world.sender.sent == []
        finally:
            await _suspend(world, "active")

    run(scenario())


def test_an_approved_reply_erased_during_the_token_read_does_not_leave(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "private-reply", "r4-approved-erased")
        await private._hold_token(world)
        _vault, seen = private._tokens(world)
        _while_the_token_is_taken(world, _unsent_at_source, before=True)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        run_id = (await private._run_of(world)).id
        await private._approve_and_resume(world)  # raised when the run was gone
        assert seen == [] and world.sender.sent == []
        assert "deleted on its network" in " ".join(await private._told(world, run_id))
        assert await _value(world, (
            "select string_agg(status, ',') from domain_events "
            f"where aggregate_id = '{world.desk.requests[0]}' "
            "and event_type = 'approvals.decided'")) == "dispatched"

    run(scenario())


def test_an_erased_token_is_not_read_as_none(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "r4-erased-token")
        await private._hold_token(world)
        await _unsent_at_source(world)
        found = await world.flows._conversations.take_reply_token(
            world.ctx, world.account_id, world.interaction.id, None)
        assert found.state.value == "erased" and found.value == ""

    run(scenario())
