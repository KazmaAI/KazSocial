"""The one worker: the only place stored work runs, fair across organisations.

A request path stores and wakes. The worker runs completion work, card work
and pending intake work, one unit per organisation per pass, so a busy or
failing organisation does not starve the others. Stop runs no new unit and
keeps what the store holds.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import KillSwitchEngaged
from kazmax.kernel.ids import TenantId
from kazmax.modules.runtime.services.worker import RuntimeWorker
from test_start import run


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="worker",
    )


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class _Flows:
    def __init__(self) -> None:
        self.resumed: list[str] = []

    async def _resume_completed(self, ctx) -> int:
        self.resumed.append(str(ctx.tenant_id))
        return 0


class _Host:
    """Due work per organisation, and a drain the test can make fail or wait."""

    def __init__(self) -> None:
        self.due: dict[str, tuple] = {}
        self.upcoming: dict[str, datetime | None] = {}
        self.open = True
        self.drained: list[tuple[str, str]] = []
        self.fail: set[str] = set()
        self.stop_switch: set[str] = set()
        self.hold: dict[str, asyncio.Event] = {}
        self.started: dict[str, asyncio.Event] = {}

    async def due_accounts(self, ctx):
        return self.due.get(str(ctx.tenant_id), ())

    async def next_work_at(self, ctx):
        return self.upcoming.get(str(ctx.tenant_id))

    async def account_open(self, ctx, account) -> bool:
        return self.open

    async def drain(self, ctx, account) -> int:
        tenant = str(ctx.tenant_id)
        if tenant in self.stop_switch:
            raise KillSwitchEngaged("tenant")
        if tenant in self.fail:
            raise RuntimeError("drafting failed")
        if tenant in self.hold:
            self.started.setdefault(tenant, asyncio.Event()).set()
            await self.hold[tenant].wait()
        self.drained.append((tenant, str(account)))
        return 1


def test_a_pass_serves_every_organisation_once() -> None:
    """A busy organisation does not starve another: each gets one unit per pass."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=_Clock())
        busy, quiet = _ctx(), _ctx()
        for number in range(5):
            worker.wake(busy, f"busy-{number}")
        worker.wake(quiet, "quiet-1")
        await worker.pass_once()
        assert [tenant for tenant, _ in host.drained].count(str(quiet.tenant_id)) == 1
        assert [tenant for tenant, _ in host.drained].count(str(busy.tenant_id)) == 1
        assert flows.resumed == [str(busy.tenant_id), str(quiet.tenant_id)]
        for _ in range(4):
            await worker.pass_once()
        assert [tenant for tenant, _ in host.drained].count(str(busy.tenant_id)) == 5

    run(scenario())


def test_a_failing_organisation_is_set_aside_and_the_rest_run() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=clock)
        bad, good = _ctx(), _ctx()
        host.fail = {str(bad.tenant_id)}
        worker.wake(bad, "bad-1")
        worker.wake(good, "good-1")
        await worker.pass_once()
        assert [tenant for tenant, _ in host.drained] == [str(good.tenant_id)]
        await worker.pass_once()
        assert [tenant for tenant, _ in host.drained] == [str(good.tenant_id)]
        clock.advance(10)
        host.fail = set()
        await worker.pass_once()
        assert str(bad.tenant_id) in [tenant for tenant, _ in host.drained]

    run(scenario())


def test_a_closed_account_keeps_its_work() -> None:
    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=_Clock())
        ctx = _ctx()
        host.open = False
        worker.wake(ctx, "closed-1")
        await worker.pass_once()
        assert host.drained == []

    run(scenario())


def test_the_stop_switch_keeps_the_unit() -> None:
    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=_Clock())
        ctx = _ctx()
        host.stop_switch = {str(ctx.tenant_id)}
        worker.wake(ctx, "kept-1")
        await worker.pass_once()
        assert host.drained == []
        host.stop_switch = set()
        await worker.pass_once()
        assert host.drained == [(str(ctx.tenant_id), "kept-1")]

    run(scenario())


def test_next_due_is_the_earliest_stored_retry() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=clock)
        first, second = _ctx(), _ctx()
        worker.wake(first, "one")
        worker.wake(second, "two")
        later = clock.now + timedelta(seconds=30)
        sooner = clock.now + timedelta(seconds=10)
        host.upcoming = {str(first.tenant_id): later, str(second.tenant_id): sooner}
        await worker.pass_once()
        assert worker.next_due() == sooner

    run(scenario())


def test_stop_finishes_the_unit_and_runs_no_new_one() -> None:
    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=_Clock())
        ctx = _ctx()
        hold = asyncio.Event()
        host.hold = {str(ctx.tenant_id): hold}
        worker.wake(ctx, "held-1")
        worker.start()
        await asyncio.wait_for(host.started.setdefault(str(ctx.tenant_id), asyncio.Event()).wait(), 10)
        stopping = asyncio.create_task(worker.stop())
        await asyncio.sleep(0)
        assert not stopping.done(), "stop left a unit that had not finished"
        hold.set()
        await asyncio.wait_for(stopping, 10)
        assert host.drained == [(str(ctx.tenant_id), "held-1")]
        worker.wake(ctx, "never-1")
        await asyncio.sleep(0.05)
        assert host.drained == [(str(ctx.tenant_id), "held-1")]

    run(scenario())
