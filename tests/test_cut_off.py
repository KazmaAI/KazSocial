"""A message that ends the process each time, and runs a crash left open."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.modules.agent.adapters.records import PostgresAgentRecords
from kazsocial.modules.conversations.ports import IntakeClaim
from kazsocial.modules.runtime.services.host import Host

run = asyncio.run


def _ctx() -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")


def _drained(cut_off: int):
    """One claimed message whose holders ended the process *cut_off* times."""
    did: list = []
    claim = IntakeClaim(uuid4(), uuid4(), datetime.now(timezone.utc), cut_off=cut_off)

    class _Conversations:
        claims = [claim]

        async def claim_intake_work(self, ctx, account_id, skip, *, lease_s):
            return self.claims.pop() if self.claims else None

        async def finish_intake_work(self, ctx, claim):
            did.append("finished")
            return True

    class _Flows:
        async def _hand_to_person(self, ctx, interaction_id):
            assert interaction_id == claim.interaction_id
            did.append("person")

    host = Host(None, _Conversations(), _Flows())

    async def hand(ctx, interaction_id):
        did.append("ran")
        return True

    host._hand = hand
    run(host.drain(_ctx(), uuid4()))
    return did


def test_after_three_ends_a_message_goes_to_a_person_and_is_not_run_again() -> None:
    assert _drained(3) == ["person", "finished"]


def test_before_that_it_is_run() -> None:
    assert _drained(2) == ["ran", "finished"]


def test_a_run_a_crash_left_open_is_closed_as_interrupted() -> None:
    said: list = []

    class _Session:
        async def execute(self, sql, values):
            said.append((sql, values))

    class _Database:
        async def transaction(self, ctx, work):
            return await work(_Session())

    ctx = _ctx()
    run(PostgresAgentRecords({"database": _Database()}).close_cut_off_runs(ctx))
    [(sql, values)] = said
    assert "'interrupted'" in sql and "status in ('running', 'queued')" in sql
    assert values == (ctx.tenant_id, 600)
