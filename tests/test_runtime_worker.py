"""The one worker: the only place stored work runs, fair across organisations.

A request path stores and wakes. The worker runs completion work, card work
and pending intake work, one unit per organisation per pass, so a busy or
failing organisation does not starve the others. Stop runs no new unit and
keeps what the store holds.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import KillSwitchEngaged
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.conversations.ports import (
    AccountStatus, IntakeClaim, IntakeWorkStatus, InteractionId, NetworkId,
)
from kazsocial.modules.effects.ports import (
    EffectId, EffectIntent, EffectRecord, EffectStatus, JournalClaim,
)
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.worker import RuntimeWorker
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
        self.closed: set[str] = set()
        self.drained: list[tuple[str, str]] = []
        self.passes = 0
        self.queries = 0
        self.queries_seen: list[str] = []
        self.fail: set[str] = set()
        self.fail_due: set[str] = set()
        self.fail_next: set[str] = set()
        self.stop_switch: set[str] = set()
        self.hold: dict[str, asyncio.Event] = {}
        self.started: dict[str, asyncio.Event] = {}
        self.cancelled: list[tuple[str, str]] = []
        self.leases: list[float] = []
        self.served = asyncio.Event()
        self.running = 0
        self.most = 0

    async def due_accounts(self, ctx):
        tenant = str(ctx.tenant_id)
        self.queries += 1
        self.queries_seen.append(tenant)
        if tenant in self.fail_due:
            raise RuntimeError("the intake store failed")
        return self.due.get(tenant, ())

    async def next_work_at(self, ctx):
        tenant = str(ctx.tenant_id)
        if tenant in self.fail_next:
            raise RuntimeError("the due time failed")
        return self.upcoming.get(tenant)

    async def account_open(self, ctx, account) -> bool:
        return self.open and str(account) not in self.closed

    async def drain(self, ctx, account, *, lease_s: float = 60.0) -> int:
        tenant = str(ctx.tenant_id)
        self.passes += 1
        self.leases.append(lease_s)
        self.running += 1
        self.most = max(self.most, self.running)
        try:
            if tenant in self.stop_switch:
                raise KillSwitchEngaged("tenant")
            if tenant in self.fail:
                raise RuntimeError("drafting failed")
            if tenant in self.hold:
                self.started.setdefault(tenant, asyncio.Event()).set()
                try:
                    await self.hold[tenant].wait()
                except asyncio.CancelledError:
                    self.cancelled.append((tenant, str(account)))
                    raise
            self.drained.append((tenant, str(account)))
            self.served.set()
            return 1
        finally:
            self.running -= 1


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


def test_a_closed_account_does_not_hold_its_organisations_other_accounts() -> None:
    """W9: a closed account's retry is the account's, not the whole organisation's."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        host.closed = {"closed-1"}
        host.due = {str(ctx.tenant_id): ("closed-1",)}
        worker = RuntimeWorker(host, flows, clock=clock)
        worker.wake(ctx, "closed-1")
        worker.wake(ctx, "open-1")
        await worker.pass_once()
        organisation = worker._organisations[str(ctx.tenant_id)]
        assert organisation.retry_at is None, "the closed account held the whole organisation"
        assert host.drained == []
        assert worker.next_due() == clock.now + timedelta(seconds=1)
        await worker.pass_once()
        assert host.drained == [(str(ctx.tenant_id), "open-1")]
        host.closed = set()
        clock.advance(60)
        await worker.pass_once()
        assert (str(ctx.tenant_id), "closed-1") in host.drained

    run(scenario())


def test_the_stop_switch_keeps_the_unit() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=clock)
        ctx = _ctx()
        host.stop_switch = {str(ctx.tenant_id)}
        worker.wake(ctx, "kept-1")
        await worker.pass_once()
        assert host.drained == []
        host.stop_switch = set()
        clock.advance(5)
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


async def _turns(count: int = 50) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


async def _until(condition, limit: int = 1000) -> None:
    for _ in range(limit):
        if condition():
            return
        await asyncio.sleep(0)
    raise AssertionError("the condition never happened")


def test_start_walks_every_organisation_from_storage() -> None:
    """W2: a restart serves stored work at once, and a new organisation needs no restart."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        first, second, third = _ctx(), _ctx(), _ctx()
        known = [first.tenant_id, second.tenant_id]

        async def tenants():
            return tuple(known)

        worker = RuntimeWorker(host, flows, tenants=tenants)
        worker.start()
        await _until(lambda: {str(first.tenant_id), str(second.tenant_id)} <= set(host.queries_seen))
        known.append(third.tenant_id)
        worker.wake(first, None)
        await _until(lambda: str(third.tenant_id) in host.queries_seen)
        await worker.stop()

    run(scenario())


def test_a_due_card_wakes_the_worker_after_a_quiet_period() -> None:
    """W1: next_due includes stored completions and cards, so the loop wakes for them."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=clock)
        ctx = _ctx()
        due = clock.now + timedelta(seconds=45)
        host.upcoming = {str(ctx.tenant_id): due}
        worker = RuntimeWorker(host, flows, clock=clock, organisations=(ctx,))
        worker.start()
        # The unit runs in its own task now, so wait until the pass has settled.
        await _until(lambda: flows.resumed and worker.next_due() == due)
        assert worker.next_due() == due
        await _turns()
        assert len(flows.resumed) == 1, "the worker passed while nothing was due"
        clock.advance(45)
        worker.wake(ctx)
        await _until(lambda: len(flows.resumed) == 2)
        await worker.stop()

    run(scenario())


def test_blocked_and_stopped_work_does_not_spin_for_an_hour() -> None:
    """W3: closed and stopped work waits its own retry instead of passing in a tight loop."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        host.open = False
        worker = RuntimeWorker(host, flows, clock=clock)
        closed, stopped = _ctx(), _ctx()
        host.stop_switch = {str(stopped.tenant_id)}
        past = clock.now - timedelta(seconds=60)
        host.upcoming = {str(closed.tenant_id): past, str(stopped.tenant_id): past}
        worker.wake(closed, "closed-1")
        worker.wake(stopped, "stopped-1")
        worker.start()
        await _until(lambda: len(flows.resumed) >= 2)
        await _turns(100)
        assert host.passes <= 2, host.passes
        clock.advance(3600)
        worker.wake(closed)
        worker.wake(stopped)
        await _until(lambda: len(flows.resumed) >= 4)
        await _turns(100)
        assert host.passes <= 4, host.passes
        assert host.queries <= 12, host.queries
        await worker.stop()

    run(scenario())


def test_one_failing_organisation_does_not_stop_the_others() -> None:
    """W5: a failure outside a claim is isolated, and repeats wait longer."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        bad, good = _ctx(), _ctx()
        host.fail_due = {str(bad.tenant_id)}
        host.due = {str(bad.tenant_id): ("bad-1",), str(good.tenant_id): ("good-1",)}
        worker = RuntimeWorker(host, flows, clock=clock, organisations=(bad, good))
        await worker.pass_once()
        assert [tenant for tenant, _ in host.drained] == [str(good.tenant_id)]
        organisation = worker._organisations[str(bad.tenant_id)]
        assert organisation.retry_at == clock.now + timedelta(seconds=5)
        first = organisation.retry_at
        await worker.pass_once()
        assert organisation.retry_at == first, "the retry ran before its time"
        clock.advance(5)
        await worker.pass_once()
        assert organisation.retry_at == clock.now + timedelta(seconds=10)
        host.fail_due = set()
        clock.advance(10)
        await worker.pass_once()
        assert str(bad.tenant_id) in [tenant for tenant, _ in host.drained]

    run(scenario())


def test_a_due_time_that_fails_is_isolated_and_retried() -> None:
    """W5: next_work_at of one organisation failing does not hide another's due time."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        bad, good = _ctx(), _ctx()
        host.fail_next = {str(bad.tenant_id)}
        due = clock.now + timedelta(seconds=30)
        host.upcoming = {str(good.tenant_id): due}
        worker = RuntimeWorker(host, flows, clock=clock)
        worker.wake(bad, "bad-1")
        worker.wake(good, "good-1")
        await worker.pass_once()
        assert worker.next_due() == clock.now + timedelta(seconds=5)
        assert worker._organisations[str(bad.tenant_id)].retry_at is not None
        host.fail_next = set()
        clock.advance(5)
        await worker.pass_once()
        assert worker.next_due() == due, "the good organisation's due time was lost"

    run(scenario())


def test_a_pass_serves_a_second_organisation_before_a_busy_one_drains() -> None:
    """W4: A has 500 waiting and B has 1; one rotation serves B."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        busy, quiet = _ctx(), _ctx()
        worker = RuntimeWorker(host, flows, clock=_Clock())
        worker.wake(busy, "busy-1")
        worker.wake(quiet, "quiet-1")
        await worker.pass_once()
        assert (str(quiet.tenant_id), "quiet-1") in host.drained
        assert sum(1 for tenant, _ in host.drained if tenant == str(busy.tenant_id)) == 1
        assert host.leases and host.leases[0] == 60.0

    run(scenario())


def test_stop_cancels_and_gives_back_a_unit_that_does_not_finish() -> None:
    """W7: stop waits a bounded time, cancels, and a second start works."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        worker = RuntimeWorker(host, flows, clock=_Clock(), stop_timeout_s=0.2)
        ctx = _ctx()
        hold = asyncio.Event()
        host.hold = {str(ctx.tenant_id): hold}
        worker.wake(ctx, "held-1")
        worker.start()
        await asyncio.wait_for(host.started.setdefault(str(ctx.tenant_id), asyncio.Event()).wait(), 10)
        await worker.stop()
        assert host.cancelled == [(str(ctx.tenant_id), "held-1")]
        assert host.drained == []
        host.hold = {}
        worker.wake(ctx, "again-1")
        worker.start()
        await _until(lambda: host.drained == [(str(ctx.tenant_id), "again-1")])
        await worker.stop()

    run(scenario())


class _OpenSession:
    """The profile reads ``Host.account_open`` makes; this organisation has all open."""

    async def fetch_value(self, sql, args):
        del args
        if "kazsocial_tenant_active" in sql:
            return True
        if "profile_modules" in sql or "kazsocial_option_enabled" in sql:
            return True
        return None


class _OpenDatabase:
    async def transaction(self, ctx, work):
        del ctx
        return await work(_OpenSession())


class _OpenProfile:
    """What ``account_open`` reads of the real store: a connected account, an open profile."""

    config = {"database": _OpenDatabase()}
    registries = SimpleNamespace(entries=(
        SimpleNamespace(kind=RegistryKind.OPTIONS, id="x.network", module="networks.x"),
    ))

    async def get_account(self, ctx, account_id):
        del ctx
        return SimpleNamespace(
            id=account_id, status=AccountStatus.CONNECTED, network=NetworkId("x.network"),
        )


class _Leased(_OpenProfile):
    """One claimed intake row. The test moves the lease clock by hand."""

    def __init__(self, order: list[str] | None = None) -> None:
        self.now = 0.0
        self.token = None
        self.status = "pending"
        self.expires = 0.0
        self.revoked = False
        self.finished: list = []
        self.released: list = []
        self.order = order if order is not None else []
        self.interaction = InteractionId(uuid4())

    async def claim_intake_work(self, ctx, account_id, skip, *, lease_s=60.0):
        if self.status == "done":
            return None
        if self.status == "claimed" and self.expires > self.now:
            return None
        self.token = uuid4()
        self.status, self.expires = "claimed", self.now + lease_s
        return IntakeClaim(
            interaction_id=self.interaction, token=self.token,
            expires_at=datetime.now(timezone.utc), attempts=0,
        )

    async def renew_intake_work(self, ctx, claim, *, lease_s=60.0):
        if self.revoked:
            self.expires = self.now
            return False
        if self.status != "claimed" or self.token != claim.token or self.expires <= self.now:
            return False
        self.expires = self.now + lease_s
        return True

    async def finish_intake_work(self, ctx, claim):
        if self.status != "claimed" or self.token != claim.token:
            return False
        self.finished.append(claim.token)
        self.status = "done"
        return True

    async def release_intake_work(self, ctx, claim, *, retry=True, error=""):
        self.released.append(claim.token)
        self.order.append("released")
        if self.status != "claimed" or self.token != claim.token:
            return None
        self.status = "pending"
        return IntakeWorkStatus.PENDING

    async def release_interaction_text(self, ctx, interaction_id):
        pass

    async def get_interaction(self, ctx, interaction_id):
        return SimpleNamespace(
            id=interaction_id, deleted_on_network_at=None, person_id=None, account_id="acct",
        )


class _SlowDraft:
    """The first run waits; the second returns. A cancelled first run is recorded."""

    def __init__(self, order: list[str] | None = None) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.runs = 0
        self.cancelled = 0
        self.order = order if order is not None else []

    async def run(self, ctx, interaction_id):
        self.runs += 1
        if self.runs == 1:
            self.entered.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.cancelled += 1
                self.order.append("cancelled")
                raise


def test_a_lost_claim_stops_the_slow_draft() -> None:
    """W6: a claim is renewed while its item runs; a lost renewal stops it, and only the holder finishes."""

    async def scenario() -> None:
        store, flows = _Leased(), _SlowDraft()
        host = Host(SimpleNamespace(), store, flows)
        first = asyncio.create_task(host.drain(_ctx(), "acct", lease_s=0.3))
        await asyncio.wait_for(flows.entered.wait(), 10)
        store.revoked = True
        store.now = 10.0
        second = asyncio.create_task(host.drain(_ctx(), "acct", lease_s=0.3))
        await asyncio.wait_for(second, 10)
        await asyncio.wait_for(first, 10)
        assert flows.cancelled == 1, "the slow draft was not stopped"
        assert flows.runs == 2
        assert store.status == "done"
        assert len(store.finished) == 1, store.finished

    run(scenario())


def test_a_cancelled_unit_gives_its_claim_back() -> None:
    """W7: a cancelled drain releases the claim, so nothing stays claimed."""

    async def scenario() -> None:
        store, flows = _Leased(), _SlowDraft()
        host = Host(SimpleNamespace(), store, flows)
        task = asyncio.create_task(host.drain(_ctx(), "acct"))
        await asyncio.wait_for(flows.entered.wait(), 10)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert store.status == "pending"
        assert len(store.released) == 1

    run(scenario())


def test_a_stopped_drain_stops_the_draft_before_giving_the_claim_back() -> None:
    """W8: stop cancels the item and waits for it, then gives its claim back.

    The review's failure: the claim is released while the draft still runs, so
    it can draft or send after the work belongs to another worker.
    """

    async def scenario() -> None:
        order: list[str] = []
        store, flows = _Leased(order), _SlowDraft(order)
        host = Host(SimpleNamespace(), store, flows)
        task = asyncio.create_task(host.drain(_ctx(), "acct"))
        await asyncio.wait_for(flows.entered.wait(), 10)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert order == ["cancelled", "released"], order
        assert store.status == "pending"
        assert flows.runs == 1, "the draft ran again after it was stopped"

    run(scenario())


class _Journal:
    """One journal row per key, as the SQL journal keeps it: only the insert runs."""

    def __init__(self) -> None:
        self.rows: dict[str, EffectRecord] = {}
        self.reconciled: list = []

    async def in_transaction(self) -> bool:
        return False

    async def begin(self, ctx, intent, slot=None):
        row = self.rows.get(intent.idempotency_key)
        if row is not None:
            return JournalClaim(record=row, claimed=False)
        row = EffectRecord(
            id=EffectId(uuid4()), kind=intent.kind, target=intent.target,
            status=EffectStatus.RUNNING, idempotency_key=intent.idempotency_key,
            attempt=1, created_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        self.rows[intent.idempotency_key] = row
        return JournalClaim(record=row, claimed=True)

    def _one(self, effect_id):
        return next(row for row in self.rows.values() if row.id == effect_id)

    async def finish(self, ctx, effect_id, result):
        row = self._one(effect_id)
        done = replace(row, status=EffectStatus.DONE, external_id=result.external_id)
        self.rows[row.idempotency_key] = done
        return done

    async def refuse(self, ctx, effect_id, *, detail):
        row = self._one(effect_id)
        refused = replace(row, status=EffectStatus.REFUSED, detail=detail)
        self.rows[row.idempotency_key] = refused
        return refused

    async def reclaim(self, ctx, effect_id, *, reason):
        return JournalClaim(record=None, claimed=False)

    async def get(self, ctx, effect_id):
        return next((row for row in self.rows.values() if row.id == effect_id), None)

    async def reconcile(self, ctx, effect_id, finding):
        row = self._one(effect_id)
        if finding.happened is True:
            status = EffectStatus.RECONCILED_DONE
        elif finding.happened is False:
            status = EffectStatus.RECONCILED_ABSENT
        else:
            status = EffectStatus.UNKNOWN
        updated = replace(
            row, status=status, external_id=finding.external_id or row.external_id,
            detail=finding.detail,
        )
        self.rows[row.idempotency_key] = updated
        self.reconciled.append(effect_id)
        return updated


_ACCOUNT = uuid4()


class _SendingFlows:
    """A run that sends through the effect journal. Its send waits for the test."""

    def __init__(self, effects, journal) -> None:
        self.effects = effects
        self.journal = journal
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.sends = 0
        self.attempts = 0

    async def run(self, ctx, interaction_id):
        from kazsocial.modules.effects.ports import STALE_EFFECT
        from kazsocial.testing.permits import _permit_for_check

        self.attempts += 1
        intent = EffectIntent(
            kind="conversations.reply", target=str(_ACCOUNT),
            idempotency_key=f"send:{interaction_id}", request_digest="digest",
            summary="A reply.", network="x.network", interaction_id=UUID(str(interaction_id)),
        )
        permit = _permit_for_check(
            ctx.tenant_id, "conversations.reply", "x.network", str(_ACCOUNT),
            str(interaction_id), "digest",
        )

        async def act(record):
            self.entered.set()
            await self.release.wait()
            self.sends += 1
            return EffectResult(Outcome.DONE, record.id, external_id="sent")

        result = await self.effects.perform(ctx, intent, act, autonomous=True, permit=permit)
        if result.detail == STALE_EFFECT:
            await self.effects.record_reconciliation(
                ctx, result.effect_id,
                EffectResult(Outcome.REFUSED, result.effect_id, detail="No such send."),
                checked_by="x.network", account_id=_ACCOUNT,
            )


def test_a_stopped_drain_never_repeats_its_send() -> None:
    """W8: a send stopped mid-flight is reconciled on the next attempt, not sent again."""

    async def scenario() -> None:
        store = _Leased()
        journal = _Journal()
        effects = EffectService(journal, _NoSwitch(), None)
        flows = _SendingFlows(effects, journal)
        host = Host(SimpleNamespace(), store, flows)
        task = asyncio.create_task(host.drain(_ctx(), "acct"))
        await asyncio.wait_for(flows.entered.wait(), 10)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert flows.sends == 0, "the send finished after its claim was given back"
        flows.release.set()
        await _turns()
        assert flows.sends == 0, "the cancelled hand kept sending"
        assert store.status == "pending"
        assert [row.status for row in journal.rows.values()] == [EffectStatus.RUNNING]
        await host.drain(_ctx(), "acct")
        assert flows.attempts == 2
        assert flows.sends == 0, "the second attempt sent the same effect again"
        assert journal.reconciled, "the in-flight row was not reconciled"
        assert [row.status for row in journal.rows.values()] == [EffectStatus.RECONCILED_ABSENT]

    run(scenario())


class _NoSwitch:
    async def engaged_for(self, ctx, **kwargs):
        return None


class _DueSession:
    def __init__(self, completion, expiry) -> None:
        self.completion = completion
        self.expiry = expiry

    async def fetch_value(self, sql, params):
        return self.completion if "completion" in sql else self.expiry


class _DueDatabase:
    def __init__(self, completion, expiry) -> None:
        self.completion = completion
        self.expiry = expiry

    async def transaction(self, ctx, work):
        return await work(_DueSession(self.completion, self.expiry))


class _DueStore:
    def __init__(self, card, completion, expiry) -> None:
        self.card = card
        self.config = {"database": _DueDatabase(completion, expiry)}

    async def next_card_attempt_at(self, ctx):
        return self.card


def test_work_stored_by_another_process_is_served_within_the_idle_check() -> None:
    """W10: no wake crosses processes, so the idle wait is bounded and looks again."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        worker = RuntimeWorker(host, flows, organisations=(ctx,), idle_s=1)
        worker.start()
        await _until(lambda: host.queries >= 1)
        started = asyncio.get_running_loop().time()
        # Another process stores work. It can only wake its own worker.
        host.due[str(ctx.tenant_id)] = ("stored-elsewhere",)
        RuntimeWorker(host, flows).wake(ctx, "stored-elsewhere")
        await asyncio.wait_for(host.served.wait(), 10)
        assert asyncio.get_running_loop().time() - started < 5, "the idle check did not look again"
        await worker.stop()

    run(scenario())


def test_the_worker_idle_check_is_a_declared_bounded_setting() -> None:
    """W10: the idle wait is a declared setting, and a value outside it is clamped."""
    from kazsocial.modules.runtime.settings import SETTINGS, idle_seconds

    setting = next(item for item in SETTINGS if item.id == "runtime.worker.idle_s")
    assert setting.minimum is not None and setting.maximum is not None
    assert idle_seconds(0) == setting.minimum
    assert idle_seconds(10_000) == setting.maximum
    assert setting.minimum <= idle_seconds(30) <= setting.maximum


def test_units_of_different_organisations_run_together() -> None:
    """W11: a slow unit of one organisation does not hold another's."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        first, second = _ctx(), _ctx()
        host.hold = {
            str(first.tenant_id): asyncio.Event(), str(second.tenant_id): asyncio.Event(),
        }
        worker = RuntimeWorker(host, flows, organisations=(first, second))
        worker.wake(first, "first-1")
        worker.wake(second, "second-1")
        task = asyncio.create_task(worker.pass_once())
        await asyncio.wait_for(
            asyncio.gather(
                host.started.setdefault(str(first.tenant_id), asyncio.Event()).wait(),
                host.started.setdefault(str(second.tenant_id), asyncio.Event()).wait(),
            ),
            10,
        )
        assert host.most == 2
        for event in host.hold.values():
            event.set()
        await asyncio.wait_for(task, 10)

    run(scenario())


def test_the_bound_limits_how_many_units_run_at_once() -> None:
    """W11: three ready organisations, a bound of two, never three at once."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        contexts = [_ctx() for _ in range(3)]
        holds = {str(ctx.tenant_id): asyncio.Event() for ctx in contexts}
        host.hold = holds
        worker = RuntimeWorker(host, flows, organisations=tuple(contexts), max_units=2)
        for number, ctx in enumerate(contexts):
            worker.wake(ctx, f"unit-{number}")
        task = asyncio.create_task(worker.pass_once())
        await _until(lambda: host.running == 2)
        await _turns()
        assert host.most == 2, "more units ran than the bound allows"
        for event in holds.values():
            event.set()
        await asyncio.wait_for(task, 10)

    run(scenario())


def test_one_organisation_runs_one_unit_at_a_time() -> None:
    """W11: two passes never run two units of one organisation together."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        hold = asyncio.Event()
        host.hold = {str(ctx.tenant_id): hold}
        worker = RuntimeWorker(host, flows, organisations=(ctx,))
        worker.wake(ctx, "one")
        worker.wake(ctx, "two")
        first = asyncio.create_task(worker.pass_once())
        await asyncio.wait_for(host.started.setdefault(str(ctx.tenant_id), asyncio.Event()).wait(), 10)
        second = asyncio.create_task(worker.pass_once())
        await _turns()
        assert host.most == 1, "two units of one organisation ran together"
        hold.set()
        await asyncio.wait_for(asyncio.gather(first, second), 10)

    run(scenario())


def test_stop_covers_every_unit() -> None:
    """W11: stop cancels every running unit and waits for each to give back."""

    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        contexts = [_ctx() for _ in range(3)]
        host.hold = {str(ctx.tenant_id): asyncio.Event() for ctx in contexts}
        worker = RuntimeWorker(
            host, flows, organisations=tuple(contexts), max_units=3, stop_timeout_s=0.1,
        )
        for number, ctx in enumerate(contexts):
            worker.wake(ctx, f"unit-{number}")
        worker.start()
        await _until(lambda: host.running == 3)
        await worker.stop()
        assert sorted(tenant for tenant, _ in host.cancelled) == sorted(
            str(ctx.tenant_id) for ctx in contexts
        )
        assert host.running == 0

    run(scenario())


def test_a_slow_unit_does_not_hold_the_next_batch() -> None:
    """W12: a freed place starts the next ready organisation, not the slowest unit's end.

    A's draft takes ten minutes of the test clock. B stores three batches and a
    new organisation C stores one; all are served while A still runs.
    """

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        slow, storing, newcomer = _ctx(), _ctx(), _ctx()
        # Storage names every organisation that exists, as kazsocial_tenant_ids() does.
        known = [slow.tenant_id, storing.tenant_id]
        hold = asyncio.Event()
        host.hold = {str(slow.tenant_id): hold}

        async def tenants():
            return tuple(known)

        worker = RuntimeWorker(
            host, flows, clock=clock, tenants=tenants, max_units=2, stop_timeout_s=0.5,
        )
        worker.wake(slow, "slow-1")
        worker.start()
        await asyncio.wait_for(
            host.started.setdefault(str(slow.tenant_id), asyncio.Event()).wait(), 10,
        )
        clock.advance(600)

        def served(ctx) -> int:
            return sum(1 for tenant, _ in host.drained if tenant == str(ctx.tenant_id))

        for number in range(3):
            worker.wake(storing, f"batch-{number}")
            await _until(lambda: served(storing) > number, limit=5000)
            if number == 0:
                known.append(newcomer.tenant_id)
                host.due[str(newcomer.tenant_id)] = ("new-1",)
        await _until(lambda: served(newcomer) >= 1, limit=5000)
        assert not hold.is_set(), "a unit was still waiting for the slow one"
        hold.set()
        await _until(lambda: (str(slow.tenant_id), "slow-1") in host.drained, limit=5000)
        await worker.stop()
        assert host.running == 0

    run(scenario())


def test_resume_time_is_the_earliest_of_every_store() -> None:
    """W1: cards, completions and approval expiry are all asked, through their owners."""

    async def scenario() -> None:
        now = datetime.now(timezone.utc)
        service = FlowService(_DueStore(
            now + timedelta(seconds=30), now + timedelta(seconds=10), now + timedelta(seconds=20),
        ))
        assert await service._next_resume_at(_ctx()) == now + timedelta(seconds=10)
        empty = FlowService(_DueStore(None, None, None))
        assert await empty._next_resume_at(_ctx()) is None

    run(scenario())


class _Conversations:
    def __init__(self, moment) -> None:
        self.moment = moment

    async def next_intake_work_at(self, ctx):
        return self.moment


class _ResumeFlows:
    def __init__(self, moment) -> None:
        self.moment = moment

    async def _next_resume_at(self, ctx):
        return self.moment


def test_next_work_is_the_earliest_of_every_store() -> None:
    """W1: the host asks intake and the flow's stored work, and takes the earliest."""

    async def scenario() -> None:
        now = datetime.now(timezone.utc)
        later = now + timedelta(seconds=60)
        sooner = now + timedelta(seconds=5)
        host = Host(SimpleNamespace(), _Conversations(later), _ResumeFlows(sooner))
        assert await host.next_work_at(_ctx()) == sooner
        host = Host(SimpleNamespace(), _Conversations(later), _ResumeFlows(None))
        assert await host.next_work_at(_ctx()) == later
        host = Host(SimpleNamespace(), _Conversations(None), _ResumeFlows(None))
        assert await host.next_work_at(_ctx()) is None

    run(scenario())


class _Backlog(_OpenProfile):
    """Many claimable items, then none. Each claim can cost the test clock."""

    def __init__(self, count: int) -> None:
        self.left = count
        self.step = lambda: None

    async def claim_intake_work(self, ctx, account_id, skip, *, lease_s=60.0):
        if self.left == 0:
            return None
        self.left -= 1
        self.step()
        return IntakeClaim(
            interaction_id=InteractionId(uuid4()), token=uuid4(),
            expires_at=datetime.now(timezone.utc), attempts=0,
        )

    async def renew_intake_work(self, ctx, claim, *, lease_s=60.0):
        return True

    async def finish_intake_work(self, ctx, claim):
        return True

    async def release_intake_work(self, ctx, claim, *, retry=True, error=""):
        return IntakeWorkStatus.PENDING

    async def release_interaction_text(self, ctx, interaction_id):
        pass

    async def get_interaction(self, ctx, interaction_id):
        return SimpleNamespace(
            id=interaction_id, deleted_on_network_at=None, person_id=None, account_id="acct",
        )


class _CountingFlows:
    def __init__(self) -> None:
        self.ran = 0

    async def run(self, ctx, interaction_id):
        self.ran += 1


def test_one_unit_hands_on_a_bounded_number_then_yields() -> None:
    """W4: a thousand waiting items do not hold the pass; one unit is a small fixed number."""

    async def scenario() -> None:
        store, flows = _Backlog(500), _CountingFlows()
        host = Host(SimpleNamespace(), store, flows)
        handed = await host.drain(_ctx(), "acct", budget_s=None)
        assert handed == 10
        assert flows.ran == 10
        assert store.left == 490, "the unit did not stop at its bound"
        assert await host.drain(_ctx(), "acct", budget_s=None) == 10

    run(scenario())


def test_a_unit_stops_at_its_time_budget() -> None:
    """W4: a slow item ends the unit at the budget, not at the backlog's end."""

    async def scenario() -> None:
        clock = _Clock()
        store, flows = _Backlog(500), _CountingFlows()
        store.step = lambda: clock.advance(3)
        host = Host(SimpleNamespace(), store, flows, clock=clock)
        handed = await host.drain(_ctx(), "acct", budget_s=5.0)
        assert handed == 2

    run(scenario())


def test_a_failing_housekeeping_does_not_hold_back_the_organisations_work(caplog) -> None:
    """The review: with a failing clean-up, three passes drained 0 units instead of 3."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        attempts: list[datetime] = []

        async def maintenance(ctx) -> int:
            del ctx
            attempts.append(clock.now)
            raise RuntimeError("the clean-up failed on a private word")

        worker = RuntimeWorker(host, flows, clock=clock, maintenance=maintenance)
        ctx = _ctx()
        key = str(ctx.tenant_id)
        for number in range(3):
            worker.wake(ctx, f"work-{number}")
        for _ in range(3):
            await worker.pass_once()
        assert len(host.drained) == 3, "a broken clean-up stopped the organisation's replies"
        # The clean-up runs beside the units now: wait for its failure to be recorded.
        await _until(
            lambda: worker._housekeeping[key].failures == 1
            and key not in worker._housekeeping_tasks
        )
        organisation = worker._organisations[key]
        assert organisation.retry_at is None, "the clean-up set the organisation aside"
        assert organisation.failures == 0
        assert attempts == [clock.now]
        wait = worker._housekeeping[key].at - clock.now
        clock.advance(wait.total_seconds())
        await worker.pass_once()
        await _until(
            lambda: worker._housekeeping[key].failures == 2
            and key not in worker._housekeeping_tasks
        )
        assert len(attempts) == 2
        assert worker._housekeeping[key].at - clock.now > wait, "the second wait is not longer"

    run(scenario())
    assert "RuntimeError" in caplog.text
    assert "private word" not in caplog.text, "the log carried the failure's private text"


def test_housekeeping_is_not_held_back_by_the_stop_switch() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        ran: list[str] = []
        cleaned = asyncio.Event()

        async def maintenance(ctx) -> int:
            ran.append(str(ctx.tenant_id))
            cleaned.set()
            return 1

        worker = RuntimeWorker(host, flows, clock=clock, maintenance=maintenance)
        ctx = _ctx()
        host.stop_switch = {str(ctx.tenant_id)}
        worker.wake(ctx, "stopped-1")
        await worker.pass_once()
        await asyncio.wait_for(cleaned.wait(), 5)
        assert ran == [str(ctx.tenant_id)], "the switch held the housekeeping back"
        assert host.drained == []
        organisation = worker._organisations[str(ctx.tenant_id)]
        assert organisation.retry_at == clock.now + timedelta(seconds=5)
        clock.advance(60)
        cleaned.clear()
        await worker.pass_once()
        await asyncio.wait_for(cleaned.wait(), 5)
        assert len(ran) == 2

    run(scenario())


def test_a_hanging_housekeeping_does_not_hold_back_the_units_or_the_others() -> None:
    """The review: one hanging clean-up delayed every organisation's replies."""

    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        first, second, third = _ctx(), _ctx(), _ctx()
        hanging = str(first.tenant_id)
        started = asyncio.Event()
        cleaned = {str(second.tenant_id): asyncio.Event(), str(third.tenant_id): asyncio.Event()}
        hold = asyncio.Event()

        async def maintenance(ctx) -> int:
            tenant = str(ctx.tenant_id)
            if tenant == hanging:
                started.set()
                await hold.wait()
                return 0
            cleaned[tenant].set()
            return 0

        worker = RuntimeWorker(
            host, flows, clock=clock, maintenance=maintenance,
            organisations=(first, second, third),
        )
        for ctx in (first, second, third):
            worker.wake(ctx, f"work-{ctx.tenant_id}")
        await asyncio.wait_for(worker.pass_once(), 5)
        assert len(host.drained) == 3, "a hanging clean-up held back a unit"
        await asyncio.wait_for(started.wait(), 5)
        await asyncio.wait_for(cleaned[str(second.tenant_id)].wait(), 5)
        await asyncio.wait_for(cleaned[str(third.tenant_id)].wait(), 5)
        hold.set()
        await worker.stop()
        assert worker._housekeeping_tasks == {}, "a task was left behind"

    run(scenario())


def test_a_second_pass_starts_no_second_housekeeping_run() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        calls = 0
        started = asyncio.Event()
        hold = asyncio.Event()

        async def maintenance(given) -> int:
            nonlocal calls
            calls += 1
            started.set()
            await hold.wait()
            return 0

        worker = RuntimeWorker(
            host, flows, clock=clock, maintenance=maintenance, organisations=(ctx,),
        )
        await asyncio.wait_for(worker.pass_once(), 5)
        await asyncio.wait_for(started.wait(), 5)
        clock.advance(3600)
        await asyncio.wait_for(worker.pass_once(), 5)
        assert calls == 1, "a second run started while the first still ran"
        hold.set()
        await worker.stop()

    run(scenario())


def test_stop_cancels_a_hanging_housekeeping_and_leaves_no_task() -> None:
    async def scenario() -> None:
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def maintenance(given) -> int:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return 0

        worker = RuntimeWorker(
            host, flows, maintenance=maintenance, organisations=(ctx,), stop_timeout_s=1,
        )
        await asyncio.wait_for(worker.pass_once(), 5)
        await asyncio.wait_for(started.wait(), 5)
        await asyncio.wait_for(worker.stop(), 5)
        assert cancelled.is_set(), "stop did not cancel the clean-up"
        assert worker._housekeeping_tasks == {}, "stop left a housekeeping task behind"

    run(scenario())


def test_a_timed_out_housekeeping_is_a_failure_and_retries_later() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        ctx = _ctx()
        key = str(ctx.tenant_id)
        attempts = 0
        started = asyncio.Event()
        # The run's own task, taken inside it: a 10 ms limit can pass before the
        # pass returns, and the worker forgets a finished run.
        runs: list[asyncio.Task] = []

        async def maintenance(given) -> int:
            nonlocal attempts
            attempts += 1
            runs.append(asyncio.current_task())
            started.set()
            await asyncio.Event().wait()
            return 0

        worker = RuntimeWorker(
            host, flows, clock=clock, maintenance=maintenance, organisations=(ctx,),
            maintenance_timeout_s=0.01,
        )
        await asyncio.wait_for(worker.pass_once(), 5)
        await asyncio.wait_for(started.wait(), 5)
        first = runs[0]
        await asyncio.wait_for(first, 5)
        assert attempts == 1
        assert worker._housekeeping[key].failures == 1, "a timeout is not a failure"
        assert worker._housekeeping[key].at == clock.now + timedelta(seconds=5)
        started.clear()
        clock.advance(5)
        await asyncio.wait_for(worker.pass_once(), 5)
        await asyncio.wait_for(started.wait(), 5)
        second = runs[1]
        assert second is not first, "the retry reused the finished run"
        await asyncio.wait_for(second, 5)
        assert attempts == 2
        assert worker._housekeeping[key].failures == 2
        assert worker._housekeeping[key].at == clock.now + timedelta(seconds=10)
        await worker.stop()

    run(scenario())


def test_an_organisation_that_is_gone_leaves_no_housekeeping_state() -> None:
    async def scenario() -> None:
        clock = _Clock()
        host, flows = _Host(), _Flows()
        first, second = _ctx(), _ctx()
        known = [first.tenant_id, second.tenant_id]
        cleaned: list[str] = []

        async def tenants():
            return tuple(known)

        async def maintenance(ctx) -> int:
            cleaned.append(str(ctx.tenant_id))
            return 0

        worker = RuntimeWorker(
            host, flows, clock=clock, tenants=tenants, maintenance=maintenance,
        )
        await worker.pass_once()
        await _until(lambda: len(cleaned) == 2 and not worker._housekeeping_tasks)
        assert set(worker._housekeeping) == {str(first.tenant_id), str(second.tenant_id)}
        known.remove(second.tenant_id)
        clock.advance(60)
        await worker.pass_once()
        assert str(second.tenant_id) not in worker._housekeeping, "a gone organisation kept state"
        assert str(first.tenant_id) in worker._housekeeping
        await _until(lambda: len(cleaned) == 3)
        assert cleaned[2] == str(first.tenant_id)
        await worker.stop()

    run(scenario())


def test_start_runs_the_private_text_cleanup() -> None:
    """Second 16: the worker, started, clears expired private text; no request path does."""
    from kazsocial.modules.conversations.services.private import PrivateTextService

    async def scenario() -> None:
        class _Store:
            def __init__(self) -> None:
                self.cleared = 0

            async def clear_expired_private_text(self, ctx) -> int:
                del ctx
                self.cleared += 1
                return 1

        store = _Store()
        service = PrivateTextService(store)  # type: ignore[arg-type]
        ran = asyncio.Event()

        async def maintenance(ctx) -> int:
            count = await service.clear_expired_private_text(ctx)
            ran.set()
            return count

        worker = RuntimeWorker(_Host(), _Flows(), clock=_Clock(), maintenance=maintenance)
        worker.wake(_ctx(), "account-1")
        worker.start()
        try:
            await asyncio.wait_for(ran.wait(), 5)
        finally:
            await worker.stop()
        assert store.cleared >= 1

    run(scenario())
