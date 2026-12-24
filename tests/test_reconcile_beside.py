"""Asking about unknown sends runs beside the units, never inside one.

A platform that does not answer a reconcile holds neither the organisation's new
messages nor another organisation's asking.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.runtime.services import host as host_module
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from test_start import run


def _organisation() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="beside",
    )


class _Host:
    """One account with work in each organisation; chosen organisations' asks hang."""

    def __init__(self, hanging=(), failing=()) -> None:
        self.hanging = {str(ctx.tenant_id) for ctx in hanging}
        self.failing = {str(ctx.tenant_id) for ctx in failing}
        self.asked: list[str] = []
        self.drained: list[str] = []
        self.cancelled: list[str] = []

    async def reconcile_due(self, ctx) -> int:
        key = str(ctx.tenant_id)
        self.asked.append(key)
        if key in self.failing:
            raise RuntimeError("no answer")
        if key in self.hanging:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled.append(key)
                raise
        return 0

    async def due_accounts(self, ctx):
        return ("account",)

    async def account_open(self, ctx, account_id) -> bool:
        return True

    async def drain(self, ctx, account_id, **_) -> int:
        self.drained.append(str(ctx.tenant_id))
        return 1

    async def next_work_at(self, ctx):
        return None


async def _turns() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


def test_a_hanging_reconcile_delays_neither_a_new_message_nor_another_organisation() -> None:
    async def scenario() -> None:
        slow, other = _organisation(), _organisation()
        host = _Host(hanging=(slow,))
        worker = RuntimeWorker(host, SimpleNamespace(), organisations=(slow, other))
        assert await asyncio.wait_for(worker.pass_once(), 2) == 2
        await _turns()
        assert sorted(host.drained) == sorted([str(slow.tenant_id), str(other.tenant_id)])
        assert str(other.tenant_id) in host.asked

        # A new message of the same organisation, and the others' next asking.
        await asyncio.wait_for(worker.pass_once(), 2)
        await _turns()
        assert host.drained.count(str(slow.tenant_id)) == 2
        assert host.asked.count(str(other.tenant_id)) == 2
        assert host.asked.count(str(slow.tenant_id)) == 1, "a second run beside the first"

        await asyncio.wait_for(worker.stop(), 2)
        assert host.cancelled == [str(slow.tenant_id)], "stop left the asking running"

    run(scenario())


def test_the_whole_run_has_a_time_limit_and_its_own_back_off() -> None:
    async def scenario() -> None:
        slow, broken = _organisation(), _organisation()
        now = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
        host = _Host(hanging=(slow,), failing=(broken,))
        worker = RuntimeWorker(
            host, SimpleNamespace(), organisations=(slow, broken), clock=lambda: now[0],
            reconcile_timeout_s=0.05,
        )
        await worker.pass_once()
        await asyncio.wait_for(worker.reconciled(), 2)
        assert host.cancelled == [str(slow.tenant_id)]
        await worker.pass_once()
        await asyncio.wait_for(worker.reconciled(), 2)
        assert len(host.asked) == 2, "asked again inside the back-off"
        # The failure is the asking's own: the organisation's units go on.
        assert host.drained.count(str(broken.tenant_id)) == 2
        now[0] += timedelta(seconds=6)
        await worker.pass_once()
        await asyncio.wait_for(worker.reconciled(), 2)
        assert len(host.asked) == 4

    run(scenario())


def test_one_hanging_send_does_not_keep_the_others_from_being_asked(monkeypatch) -> None:
    """Every leased send has had its attempt counted, so every one is asked."""
    monkeypatch.setattr(host_module, "RECONCILE_TIMEOUT_S", 0.5)

    async def scenario() -> None:
        ctx = _organisation()
        rows = [{"effect_id": uuid4(), "account_id": uuid4(), "attempts": 1} for _ in range(3)]
        asked: list = []

        async def lease(_ctx):
            return rows

        async def settle(_ctx, _network, _account, effect_id):
            asked.append(effect_id)
            if effect_id == rows[0]["effect_id"]:
                await asyncio.Event().wait()

        async def get_account(_ctx, account_id):
            return SimpleNamespace(id=account_id, network="x.network")

        async def get(_ctx, _effect_id):
            return None

        host = Host.__new__(Host)
        host._flows = SimpleNamespace(_lease_reconciliations=lease)
        host._effects = SimpleNamespace(get=get)
        host._conversations = SimpleNamespace(get_account=get_account)
        host.settle = settle
        running = asyncio.create_task(host.reconcile_due(ctx))
        await asyncio.sleep(0.1)
        assert len(asked) == 3, "the sends behind a hanging one were not asked"
        assert await asyncio.wait_for(running, 3) == 3

    run(scenario())
