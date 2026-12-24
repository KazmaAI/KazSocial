"""Round 4, findings 11 and 12: nothing that hangs holds back anything else.

The worker's own waits are shortened through its module constants, so each test
takes a fraction of a second of real time.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import KillSwitchEngaged
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.runtime.services import worker as worker_module
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from kazsocial.modules.storage.ports import CouldNotTell


@pytest.fixture(autouse=True)
def _short_waits(monkeypatch):
    for name, value in (
        ("_STALLED_AFTER_S", 0.05), ("_COMPANY_EVERY_S", 0.1), ("_MIN_RETRY_S", 0.05),
    ):
        monkeypatch.setattr(worker_module, name, value, raising=False)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="round4",
    )


def run(scenario) -> None:
    asyncio.run(asyncio.wait_for(scenario(), 30))


async def _until(condition, seconds: float = 3.0) -> None:
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.005)


async def _never() -> None:
    await asyncio.Event().wait()


class _Host:
    """Accounts named per organisation; a test says which of them hang or fail."""

    def __init__(self) -> None:
        self.due: dict[str, tuple] = {}
        self.upcoming: dict[str, object] = {}
        self.hang: set[str] = set()
        self.fail: set[str] = set()
        self.switch: dict[str, str] = {}
        self.hang_next: set[str] = set()
        self.hang_due: set[str] = set()
        self.suspended: set[str] = set()
        self.drained: Counter = Counter()
        self.entered: Counter = Counter()
        self.cancelled: list[str] = []

    async def organisation_active(self, ctx) -> bool:
        return str(ctx.tenant_id) not in self.suspended

    async def due_accounts(self, ctx):
        if str(ctx.tenant_id) in self.hang_due:
            await _never()
        due = self.due.get(str(ctx.tenant_id), ())
        return due() if callable(due) else due

    async def next_work_at(self, ctx):
        tenant = str(ctx.tenant_id)
        if tenant in self.hang_next:
            await _never()
        moment = self.upcoming.get(tenant)
        return moment() if callable(moment) else moment

    async def account_open(self, ctx, account) -> bool:
        return True

    async def drain(self, ctx, account, *, lease_s: float = 60.0) -> int:
        self.entered[account] += 1
        if account in self.switch:
            raise KillSwitchEngaged(self.switch[account])
        if account in self.fail:
            raise RuntimeError("made-up failure")
        if account in self.hang:
            try:
                await _never()
            except asyncio.CancelledError:
                self.cancelled.append(account)
                raise
        self.drained[account] += 1
        return 1


class _Flows:
    def __init__(self, hang=(), fail=()) -> None:
        self.hang, self.fail = set(hang), set(fail)
        self.calls: Counter = Counter()
        self.running: Counter = Counter()
        self.most = 0

    async def _resume_completed(self, ctx) -> int:
        tenant = str(ctx.tenant_id)
        self.calls[tenant] += 1
        self.running[tenant] += 1
        self.most = max(self.most, self.running[tenant])
        try:
            if tenant in self.fail:
                raise RuntimeError("made-up failure")
            if tenant in self.hang:
                await _never()
            return 0
        finally:
            self.running[tenant] -= 1


async def _stop(worker) -> None:
    await worker.stop()
    await asyncio.sleep(0)
    left = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    assert left == [], left


@pytest.mark.parametrize("woken", [True, False])
def test_a_hanging_platform_does_not_delay_another_platforms_intake(woken) -> None:
    async def scenario() -> None:
        host, flows, ctx = _Host(), _Flows(), _ctx()
        host.hang = {"a"}
        worker = RuntimeWorker(host, flows, stop_timeout_s=0.1)
        worker.wake(ctx, "a")
        worker.start()
        await _until(lambda: host.entered["a"] == 1)
        if woken:
            worker.wake(ctx, "b")
        else:
            # Stored by another process: nobody wakes this one.
            host.due[str(ctx.tenant_id)] = ("a", "b")
        await _until(lambda: host.drained["b"] >= 1)
        for _ in range(20):
            worker.wake(ctx, "a")
            await asyncio.sleep(0.01)
        assert host.entered["a"] == 1, "one account ran in two units"
        await _stop(worker)
        assert host.cancelled == ["a"]

    run(scenario)


def test_a_hanging_resume_delays_no_intake_and_is_never_run_twice() -> None:
    async def scenario() -> None:
        host, ctx = _Host(), _ctx()
        flows = _Flows(hang=(str(ctx.tenant_id),))
        worker = RuntimeWorker(host, flows, stop_timeout_s=0.1)
        worker.wake(ctx, "a")
        worker.start()
        await _until(lambda: host.drained["a"] == 1)
        worker.wake(ctx, "b")
        await _until(lambda: host.drained["b"] == 1)
        for _ in range(20):
            worker.wake(ctx, "a")
            await asyncio.sleep(0.01)
        assert flows.most == 1 and flows.calls[str(ctx.tenant_id)] == 1
        await _stop(worker)
        assert flows.running[str(ctx.tenant_id)] == 0

    run(scenario)


def test_a_failing_resume_does_not_set_the_intake_aside() -> None:
    async def scenario() -> None:
        host, ctx = _Host(), _ctx()
        flows = _Flows(fail=(str(ctx.tenant_id),))
        worker = RuntimeWorker(host, flows)
        worker.wake(ctx, "a")
        await worker.pass_once()
        assert host.drained["a"] == 1
        host.due[str(ctx.tenant_id)] = ("b",)
        await worker.pass_once()
        assert host.drained["b"] == 1
        assert flows.calls[str(ctx.tenant_id)] == 1, "the resume did not wait its delay"
        assert worker.next_due() is not None

    run(scenario)


@pytest.mark.parametrize("broken", ["fail", "switch"])
def test_one_accounts_failure_or_switch_does_not_hold_the_others(broken) -> None:
    async def scenario() -> None:
        host, flows, ctx = _Host(), _Flows(), _ctx()
        if broken == "fail":
            host.fail = {"a"}
        else:
            host.switch = {"a": "account"}
        worker = RuntimeWorker(host, flows)
        worker.wake(ctx, "a")
        worker.wake(ctx, "b")
        await worker.pass_once()
        await worker.pass_once()
        assert host.drained["b"] == 1, "b waited for a's delay"
        await worker.pass_once()
        assert host.entered["a"] == 1, "a did not wait its own delay"

    run(scenario)


@pytest.mark.parametrize("read", ["hang_next", "hang_due"])
def test_a_stalled_read_does_not_delay_another_organisations_retry(read) -> None:
    async def scenario() -> None:
        host, flows, slow, other = _Host(), _Flows(), _ctx(), _ctx()
        getattr(host, read).add(str(slow.tenant_id))
        # One item now, and a retry that falls due 0.3 s later.
        later = datetime.now(timezone.utc) + timedelta(seconds=0.3)

        def retry():
            return later if host.drained["b"] < 2 else None

        def stored():
            first = host.drained["b"] == 0
            again = host.drained["b"] == 1 and datetime.now(timezone.utc) >= later
            return ("b",) if first or again else ()

        host.upcoming[str(other.tenant_id)] = retry
        host.due[str(other.tenant_id)] = stored
        worker = RuntimeWorker(host, flows, organisations=(slow, other), stop_timeout_s=0.1)
        worker.start()
        # The idle check is 30 s: only the known deadline can bring b back.
        await _until(lambda: host.drained["b"] >= 2)
        await _stop(worker)

    run(scenario)


@pytest.mark.parametrize("read", ["hang_next", "hang_due"])
def test_a_stalled_read_ends_and_gives_its_place_back(read, caplog) -> None:
    async def scenario() -> None:
        host, flows, slow = _Host(), _Flows(), _ctx()
        getattr(host, read).add(str(slow.tenant_id))
        worker = RuntimeWorker(host, flows, organisations=(slow,), read_timeout_s=0.05)
        await asyncio.wait_for(worker.pass_once(), 2)
        assert worker.next_due() is not None, "nothing brings the organisation back"

    run(scenario)
    assert "TimeoutError" in caplog.text


def test_one_organisations_hung_accounts_do_not_take_every_place() -> None:
    async def scenario() -> None:
        host, flows, slow, other = _Host(), _Flows(), _ctx(), _ctx()
        host.hang = {f"a{number}" for number in range(6)}
        worker = RuntimeWorker(host, flows, max_units=4, stop_timeout_s=0.1)
        for account in sorted(host.hang):
            worker.wake(slow, account)
        worker.start()
        await _until(lambda: sum(host.entered.values()) == 3)
        await asyncio.sleep(0.2)
        assert sum(host.entered.values()) == 3, "one organisation took every place"
        worker.wake(other, "b")
        await _until(lambda: host.drained["b"] == 1)
        await _stop(worker)
        assert len(host.cancelled) == 3

    run(scenario)


def test_a_suspended_organisation_does_nothing() -> None:
    async def scenario() -> None:
        host, flows, ctx = _Host(), _Flows(), _ctx()
        host.suspended = {str(ctx.tenant_id)}
        worker = RuntimeWorker(host, flows)
        worker.wake(ctx, "a")
        worker.start()
        await asyncio.sleep(0.2)
        assert not flows.calls and not host.entered
        await _stop(worker)

    run(scenario)


def test_an_ended_block_of_an_account_with_no_more_work_is_forgotten() -> None:
    """Left behind, it read as due for ever: a pass every second."""

    async def scenario() -> None:
        now = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
        host, flows, ctx = _Host(), _Flows(), _ctx()

        async def closed(ctx, account) -> bool:
            return False

        host.account_open = closed
        worker = RuntimeWorker(host, flows, clock=lambda: now[0])
        worker.wake(ctx, "a")
        await worker.pass_once()
        assert worker.next_due() == now[0] + timedelta(seconds=60)
        now[0] += timedelta(seconds=61)
        await worker.pass_once()
        assert worker.next_due() is None

    run(scenario)


@pytest.mark.parametrize("answer", ["unreadable", "stopped"])
def test_a_resume_that_could_not_read_the_organisation_takes_nothing_in(answer) -> None:
    """Fail closed: intake does not send on a missing answer."""

    async def scenario() -> None:
        host, ctx = _Host(), _ctx()

        class _Unreadable(_Flows):
            async def _resume_completed(self, ctx) -> int:
                if answer == "stopped":
                    raise KillSwitchEngaged("tenant")
                raise CouldNotTell("the approvals")

        worker = RuntimeWorker(host, _Unreadable())
        worker.wake(ctx, "a")
        await worker.pass_once()
        await worker.pass_once()
        assert not host.entered
        assert worker._organisations[str(ctx.tenant_id)].retry_at is not None

    run(scenario)


def test_a_failed_due_read_does_not_cut_off_a_send_that_is_under_way() -> None:
    async def scenario() -> None:
        host, ctx, sent = _Host(), _ctx(), []

        def unreadable():
            raise CouldNotTell("the due accounts")

        class Slow:
            async def _resume_completed(self, ctx) -> int:
                await asyncio.sleep(0.2)  # longer than intake waits for it
                sent.append(ctx)
                return 1

        host.due[str(ctx.tenant_id)] = unreadable
        worker = RuntimeWorker(host, Slow(), organisations=(ctx,))
        await worker.pass_once()
        assert sent == [ctx]

    run(scenario)
