"""A publication that was not written takes what the effect journal says."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

import test_private_approval as private
from test_private_approval import ready, run  # noqa: F401
from test_reply_record_failures import _failing_record


async def _unwritten(ready, label: str):
    """A confirmed reply whose publication could never be written."""
    world = await private._sending_world(ready, True, label)
    _failing_record(world, 9)
    await private._send(world)
    return world


def _where(world) -> str:
    return f"account_id = '{world.account_id}'"


async def _rows(world) -> str:
    return await world.ready.migrator.fetch_text(
        "select string_agg(state || ':' || coalesce(external_id, '-') || ':' || "
        "(published_at is not null)::text, ',' order by created_at, id) "
        f"from conv_publications where {_where(world)}")


async def _journal(world, assignments: str) -> None:
    await world.ready.migrator.execute(
        f"update effect_journal set {assignments} where id in "
        f"(select effect_id from conv_publications where {_where(world)})")


async def _publication(world, assignments: str) -> None:
    await world.ready.migrator.execute(
        f"update conv_publications set {assignments} where {_where(world)}")


def _repair(world, **how):
    return world.flows._conversations.settle_publications(
        world.ctx, world.flows._effects.get, **how)


def test_a_published_reply_gets_its_state_and_id(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-done")
        external = await world.ready.migrator.fetch_text(
            "select external_id from effect_journal where id = (select effect_id "
            f"from conv_publications where {_where(world)})")
        assert await _rows(world) == "pending:-:false"
        assert await _repair(world) == 1
        assert await _rows(world) == f"published:{external}:true"
        assert await _repair(world) == 0

    run(scenario())


@pytest.mark.parametrize("journal, start, after", [
    ("pending", "pending", "pending"),
    ("running", "pending", "pending"),
    ("unknown", "pending", "pending"),
    ("unknown", "outcome_unknown", "outcome_unknown"),
    ("reconciled_done", "outcome_unknown", "published"),
    ("refused", "pending", "failed"),
    ("reconciled_absent", "outcome_unknown", "failed"),
    ("abandoned", "pending", "outcome_unknown"),
    ("abandoned", "outcome_unknown", "outcome_unknown"),
])
def test_each_journal_state(ready, journal, start, after) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, f"repair-{journal[:9]}-{start[:3]}")
        await _publication(world, f"state = '{start}'")
        await _journal(world, f"status = '{journal}'")
        assert await _repair(world) == (0 if after == start else 1)
        assert (await _rows(world)).split(":")[0] == after

    run(scenario())


def test_an_earlier_attempt_of_a_send_is_failed_not_published(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-attempts")
        await world.ready.migrator.execute(
            "insert into conv_publications (id, tenant_id, account_id, action, state, "
            "effect_id, created_at) select "
            f"'{uuid4()}', tenant_id, account_id, action, 'pending', effect_id, "
            f"created_at - interval '1 minute' from conv_publications where {_where(world)}")
        assert await _repair(world) == 2
        states = [row.split(":")[0] for row in (await _rows(world)).split(",")]
        assert states == ["failed", "published"]

    run(scenario())


def test_an_id_another_publication_holds_is_left_to_it(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-held")
        await _journal(world, "external_id = 'held-id'")
        await world.ready.migrator.execute(
            "insert into conv_publications (id, tenant_id, account_id, action, state, "
            "external_id, created_at) select "
            f"'{uuid4()}', tenant_id, account_id, action, 'published', 'held-id', "
            f"created_at - interval '1 minute' from conv_publications where {_where(world)}")
        assert await _repair(world) == 1
        assert await _rows(world) == "published:held-id:false,published:-:true"

    run(scenario())


def test_one_organisation_bounded_and_two_workers(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-bound")
        other = await _unwritten(ready, "repair-other")
        for number in range(3):
            await world.ready.migrator.execute(
                "insert into conv_publications (id, tenant_id, account_id, action, state, "
                "effect_id, created_at) select "
                f"'{uuid4()}', tenant_id, account_id, action, 'pending', effect_id, "
                f"created_at - interval '{number + 1} minutes' from conv_publications "
                f"where {_where(world)} order by created_at desc limit 1")
        assert await _repair(world, limit=1) == 1
        assert sum(await asyncio.gather(_repair(world), _repair(world))) == 3
        assert "pending" not in await _rows(world)
        if other.ctx.tenant_id != world.ctx.tenant_id:
            assert (await _rows(other)).startswith("pending:")

    run(scenario())


def test_the_reconciliation_pass_runs_it(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-host")
        from kazsocial.modules.runtime.services.host import Host

        host = Host(None, world.flows._conversations, world.flows, effects=world.flows._effects)
        assert await host.reconcile_due(world.ctx) == 0
        assert (await _rows(world)).startswith("published:")

    run(scenario())


def test_one_with_no_answer_yet_does_not_keep_the_others_waiting(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await _unwritten(ready, "repair-turns")
        await world.ready.migrator.execute(
            "insert into effect_journal (id, tenant_id, workspace_id, kind, target, "
            "idempotency_key, request_digest, status) select "
            f"'{(waiting := uuid4())}', tenant_id, workspace_id, kind, target, "
            f"'{waiting}', request_digest, 'unknown' from effect_journal where id in "
            f"(select effect_id from conv_publications where {_where(world)})")
        await world.ready.migrator.execute(
            "insert into conv_publications (id, tenant_id, account_id, action, state, "
            f"effect_id) select '{uuid4()}', tenant_id, account_id, action, 'pending', "
            f"'{waiting}' from conv_publications where {_where(world)}")
        await _publication(world, "state = state")  # both looked at now
        await world.ready.migrator.execute(
            f"update conv_publications set state = state where effect_id <> '{waiting}' "
            f"and {_where(world)}")  # the answered one was looked at last
        assert await _repair(world, limit=1) == 0
        assert await _repair(world, limit=1) == 1

    run(scenario())

