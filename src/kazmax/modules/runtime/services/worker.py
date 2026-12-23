"""The one worker for the work a request only stores.

Poll, webhook and the desk's receive store a row and wake this worker; they
never run completion processing, card delivery or pending intake work
themselves. One worker serves every organisation, one unit per organisation
per pass, in rotation, so a busy or failing organisation does not starve the
others.

Contract:

* ``wake(ctx, account_id=None)`` records a unit (an organisation, and the
  account whose work it is) and returns. It is synchronous. It also clears
  that organisation's backoff: a wake means something changed.
* ``pass_once()`` runs one fair pass and returns how many units ran. A unit is
  bounded: the Host hands on a fixed number of items, then yields.
* ``next_due()`` is the earliest stored retry, claim lease or blocked time, or
  None when the worker waits for a wake.
* ``start()`` runs passes in a background task of this loop. The first pass
  runs at once, so stored work after a restart does not wait for a wake. The
  wait between passes is bounded by ``runtime.worker.idle_s``: work another
  process stores wakes nobody here, so storage is looked at again within it.
* ``stop()`` runs no new unit. It waits a bounded time for the current unit,
  then cancels it and gives its claim back.

A pass also starts the maintenance job the worker was given for each
organisation, on its own interval (``runtime.worker.maintenance_s``), so no
request path does that work. Housekeeping runs beside the units, never before
them: one run at a time for an organisation, a bounded number together (one
fewer than the unit bound, so it never takes every place of the database
pool), and a time limit for each run (a timeout is a failure). Housekeeping
fails on its own: a failure is logged by its type only, retried on its own
increasing wait, and it never holds back the organisation's work, nor is it
held back by that work or by the stop switch. ``stop()`` cancels it and waits
for it within the stop bound, leaving no task behind. An organisation that
storage no longer names is forgotten, with its housekeeping state.

Every organisation is served on its own: a failure in one sets it aside with
an increasing delay and the pass goes on with the rest.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazmax.kernel.base import tenantless
from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import KillSwitchEngaged
from kazmax.kernel.ids import TenantId
from kazmax.modules.runtime.services.host import ITEM_DEADLINE_S

logger = logging.getLogger(__name__)

#: A unit whose account is closed (module off, disconnected) is not claimed again
#: for this long; its work stays stored.
_CLOSED_RETRY_S = 60.0
#: An organisation that failed outside a claim waits this long before a new pass,
#: doubling up to the cap while it keeps failing.
_FAILED_RETRY_S = 5.0
_FAILED_RETRY_MAX_S = 300.0
#: The stop switch gave a unit back: look again soon. A release also wakes the worker.
_STOPPED_RETRY_S = 5.0
#: A due time already in the past is retried after this, never in a tight loop.
_MIN_RETRY_S = 1.0
#: stop() waits this long for the running unit, then cancels it and gives it back.
_STOP_TIMEOUT_S = 30.0
#: The longest one housekeeping run may take. It matches the database's statement
#: timeout, so a place is freed even when a locked table holds the run.
_HOUSEKEEPING_TIMEOUT_S = 30.0
#: The longest one organisation's asking about unsettled sends may take, all its
#: asks together. They run at once, each with its own shorter limit.
_RECONCILE_RUN_TIMEOUT_S = 60.0

#: The actor of the worker's own organisation walk. It is system work under a tenant.
_SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-0000000000ff")


@dataclass
class _Organisation:
    """One organisation's queued units, when it may run again, and its failures."""

    ctx: object
    units: deque = field(default_factory=deque)
    retry_at: datetime | None = None
    failures: int = 0
    #: One unit of this organisation at a time.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    #: Its task, running or waiting for a place. Never a second one beside it.
    task: asyncio.Task | None = None

    @property
    def queued(self) -> bool:
        return self.task is not None and not self.task.done()


@dataclass
class _Housekeeping:
    """One organisation's work beside its units: when it may run again, its failures."""

    at: datetime | None = None
    failures: int = 0


class RuntimeWorker:
    """The only place stored work is handed on: completions, cards and intake."""

    def __init__(
        self, host, flows, *, organisations=(), clock=None, lease_s: float = 60.0,
        tenants=None, stop_timeout_s: float = _STOP_TIMEOUT_S, idle_s: float | None = None,
        max_units: int | None = None, maintenance=None, maintenance_s: float | None = None,
        maintenance_timeout_s: float | None = None, reconcile_timeout_s: float | None = None,
    ) -> None:
        from kazmax.modules.runtime.settings import (
            idle_seconds,
            maintenance_seconds,
            units_at_once,
        )

        self._host = host
        self._flows = flows
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lease_s = lease_s
        self._tenants = tenants
        self._stop_timeout_s = stop_timeout_s
        self._idle_s = idle_seconds(idle_s)
        self._max_units = int(units_at_once(max_units))
        #: Periodic housekeeping of one organisation, such as clearing expired
        #: private text, and how often it runs. It runs in a pass, never in a
        #: request path, and its failures stay its own.
        self._maintenance = maintenance
        self._maintenance_s = maintenance_seconds(maintenance_s)
        self._maintenance_timeout_s = (
            _HOUSEKEEPING_TIMEOUT_S
            if maintenance_timeout_s is None or maintenance_timeout_s <= 0
            else float(maintenance_timeout_s)
        )
        self._housekeeping: dict[str, _Housekeeping] = {}
        #: One housekeeping run per organisation, still running.
        self._housekeeping_tasks: dict[str, asyncio.Task] = {}
        #: Housekeeping runs together, but never every place of the pool: a unit
        #: can always take one. A one-place pool must take turns, bounded by the
        #: run's time limit.
        self._housekeeping_places = asyncio.Semaphore(max(1, self._max_units - 1))
        #: Asking a platform about unsettled sends runs beside the units too, on
        #: its own places, so one that does not answer holds nothing else.
        self._reconcile_timeout_s = (
            _RECONCILE_RUN_TIMEOUT_S
            if reconcile_timeout_s is None or reconcile_timeout_s <= 0
            else float(reconcile_timeout_s)
        )
        self._reconciling: dict[str, _Housekeeping] = {}
        self._reconcile_tasks: dict[str, asyncio.Task] = {}
        self._reconcile_places = asyncio.Semaphore(max(2, self._max_units))
        self._organisations: dict[str, _Organisation] = {}
        self._order: deque[str] = deque()
        self._blocked: dict[tuple[str, str], datetime] = {}
        self._wakeup = asyncio.Event()
        #: A unit did work: the next ready organisation starts in its place.
        self._progress = asyncio.Event()
        #: The unit bound is the worker's, not a pass's: passes share it.
        self._places = asyncio.Semaphore(self._max_units)
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._next_due: datetime | None = None
        #: A failed read of the organisations waits, and the known ones stay.
        self._discovery_at: datetime | None = None
        self._discovery_failures = 0
        self._discovering = False
        self._first_pass = True
        for ctx in organisations:
            self._organisation(ctx)

    def wake(self, ctx, account_id=None) -> None:
        """A request stored something, or a switch was released. Record it and return."""
        organisation = self._organisation(ctx)
        organisation.retry_at = None
        if account_id not in organisation.units:
            organisation.units.append(account_id)
        self._wakeup.set()

    def _organisation(self, ctx) -> _Organisation:
        key = str(ctx.tenant_id)
        organisation = self._organisations.get(key)
        if organisation is None:
            organisation = _Organisation(ctx=ctx)
            self._organisations[key] = organisation
            self._order.append(key)
        else:
            organisation.ctx = ctx
        return organisation

    def _system_context(self, tenant_id) -> Context:
        return Context(
            tenant_id=TenantId(tenant_id), actor=Actor(ActorKind.SYSTEM, _SYSTEM_ACTOR),
            trace_id="worker",
        )

    async def _discover(self) -> None:
        """Reconcile the organisations with storage: add every one it names.

        Storage is the authority: an organisation it no longer names is gone,
        and its queued work, block and housekeeping state are forgotten with
        it. One whose unit still runs is kept until that unit is done, so a
        late wake cannot open a second unit for the same organisation.
        """
        if self._tenants is None or self._discovering:
            return
        if self._discovery_at is not None and self._clock() < self._discovery_at:
            return
        self._discovering = True
        try:
            named = {str(tenant_id) for tenant_id in await self._tenants()}
        except Exception as exc:  # the known organisations are still served
            self._discovery_failures += 1
            self._discovery_at = self._clock() + timedelta(
                seconds=self._failure_delay(self._discovery_failures),
            )
            logger.warning(
                "The worker could not read the organisations: %s", type(exc).__name__,
            )
            return
        finally:
            self._discovering = False
        self._discovery_at, self._discovery_failures = None, 0
        for key in named:
            self._organisation(self._system_context(key))
        for key in [key for key in self._organisations if key not in named]:
            if self._organisations[key].queued:
                continue
            del self._organisations[key]
            self._housekeeping.pop(key, None)
            self._reconciling.pop(key, None)
            for pair in [pair for pair in self._blocked if pair[0] == key]:
                del self._blocked[pair]
        self._order = deque(key for key in self._order if key in self._organisations)

    @tenantless
    async def pass_once(self) -> int:
        """One fair pass: at most one bounded unit per organisation, in rotation.

        Units of different organisations run together, up to the bound
        (``runtime.worker.units``, never more than the database pool can
        serve). One organisation runs one unit at a time. A unit runs
        completion processing (which drains cards too) and then the pending
        intake work of its account. An organisation that is stopped or fails
        is set aside until its retry; the pass goes on with the rest.
        """
        await self._discover()
        now = self._clock()
        # Started beside the units, never awaited here: a slow clean-up holds
        # neither this pass, nor the next, nor a wake, nor another organisation.
        self._start_housekeeping(now)
        self._start_reconciling(now)
        ready: list[tuple[str, _Organisation]] = []
        for key in list(self._order):
            organisation = self._organisations.get(key)
            if organisation is None:
                continue
            if organisation.queued:
                # Its unit runs or waits for a place: it is never queued twice.
                continue
            if organisation.retry_at is not None and organisation.retry_at > now:
                continue
            self._order.remove(key)
            self._order.append(key)
            ready.append((key, organisation))
        if ready:
            bound = self._places
            tasks = []
            for key, organisation in ready:
                organisation.task = asyncio.create_task(
                    self._guarded(key, organisation, now, bound),
                )
                tasks.append(organisation.task)
            try:
                done = sum(await asyncio.gather(*tasks))
            except asyncio.CancelledError:
                # Stop covers every unit: cancel them all and wait until each
                # has given its claim back.
                for task in tasks:
                    # Once each. The gather cancelled them already, and a second
                    # cancel would interrupt the unit giving its claim back.
                    if not task.cancelling():
                        task.cancel()
                while not all(task.done() for task in tasks):
                    await asyncio.gather(
                        *(task for task in tasks if not task.done()), return_exceptions=True,
                    )
                raise
        else:
            done = 0
        # Storage is walked once, by the pass that finishes last: not by every
        # pass while units are still queued, and not while stopping.
        if not self._stopping and not any(
            organisation.queued for organisation in self._organisations.values()
        ):
            self._next_due = await self._earliest_due()
        return done

    async def _guarded(self, key: str, organisation: _Organisation, now: datetime,
                       bound: asyncio.Semaphore) -> int:
        """One organisation's unit, under the pass bound and its own lock."""
        async with bound, organisation.lock:
            # It may have waited long for its place: look again.
            retry_at = organisation.retry_at
            if self._stopping or (retry_at is not None and retry_at > self._clock()):
                return 0
            try:
                done = await self._serve(key, organisation, now)
                if done:
                    # A place is free again: the next ready organisation starts.
                    self._progress.set()
                return done
            except Exception as exc:  # one organisation never ends the pass
                organisation.failures += 1
                organisation.retry_at = self._clock() + timedelta(
                    seconds=self._failure_delay(organisation.failures),
                )
                logger.warning(
                    "The worker's organisation failed: %s", type(exc).__name__,
                )
                return 0

    async def _serve(self, key: str, organisation: _Organisation, now: datetime) -> int:
        """One organisation's unit. Every call to it is inside this method's guard."""
        # Every due account joins the back of the queue each time, so one that
        # is woken again and again cannot keep another's work waiting.
        queued = {str(unit) for unit in organisation.units}
        for account in await self._host.due_accounts(organisation.ctx):
            blocked_until = self._blocked.get((key, str(account)))
            if str(account) not in queued and (blocked_until is None or blocked_until <= now):
                organisation.units.append(account)
        unit = organisation.units.popleft() if organisation.units else None
        try:
            done, retry_at = await self._run_unit(organisation.ctx, unit)
        except KillSwitchEngaged as exc:
            # To the back: the switch may be for this account alone.
            self._requeue(organisation, unit)
            organisation.retry_at = now + timedelta(seconds=_STOPPED_RETRY_S)
            logger.warning(
                "The worker keeps its work while the switch is engaged: %s", exc.scope,
            )
            return 0
        except Exception as exc:
            self._requeue(organisation, unit)
            organisation.failures += 1
            organisation.retry_at = now + timedelta(
                seconds=self._failure_delay(organisation.failures),
            )
            logger.warning(
                "The worker's organisation failed: %s", type(exc).__name__,
            )
            return 0
        organisation.retry_at = retry_at
        if retry_at is None:
            organisation.failures = 0
        return done

    def _requeue(self, organisation: _Organisation, unit) -> None:
        """A unit that did not run goes to the back, once: a wake may have queued it."""
        if unit not in organisation.units:
            organisation.units.append(unit)

    def _failure_delay(self, failures: int) -> float:
        """An increasing wait for repeated failures: 5, 10, 20, ... up to five minutes."""
        return min(_FAILED_RETRY_S * 2.0 ** max(failures - 1, 0), _FAILED_RETRY_MAX_S)

    def _start_housekeeping(self, now: datetime) -> None:
        """Start each due organisation's housekeeping beside the units.

        It is separate from the organisation's unit: its failure is logged by
        type only, retried on its own increasing wait, and never changes the
        organisation's retry or failure count. It runs whatever the unit's
        state, the stop switch included. One run at a time for an
        organisation: while it runs, no second one starts, whatever the
        interval says.
        """
        if self._maintenance is None or self._stopping:
            return
        for key, organisation in list(self._organisations.items()):
            running = self._housekeeping_tasks.get(key)
            if running is not None and not running.done():
                continue
            state = self._housekeeping.get(key)
            if state is None:
                state = _Housekeeping()
                self._housekeeping[key] = state
            if state.at is not None and now < state.at:
                continue
            # Claim the slot before the call, so a second pass does not overlap it.
            state.at = now + timedelta(seconds=self._maintenance_s)
            task = asyncio.create_task(self._housekeep(organisation.ctx, state))
            self._housekeeping_tasks[key] = task
            task.add_done_callback(
                lambda finished, key=key: self._beside_done(
                    self._housekeeping_tasks, key, finished,
                ),
            )

    async def _housekeep(self, ctx, state: _Housekeeping) -> None:
        """One bounded housekeeping run: a place, a time limit, its own failure."""
        try:
            async with self._housekeeping_places:
                await asyncio.wait_for(
                    self._maintenance(ctx), self._maintenance_timeout_s,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # a timeout included: housekeeping fails on its own
            state.failures += 1
            state.at = self._clock() + timedelta(seconds=self._failure_delay(state.failures))
            logger.warning("The worker's housekeeping failed: %s", type(exc).__name__)
        else:
            state.failures = 0
        finally:
            # Its due time changed: let the loop look again instead of sleeping.
            self._wakeup.set()

    def _beside_done(self, tasks: dict, key: str, task: asyncio.Task) -> None:
        """Forget a finished run, and read its outcome so nothing is left unretrieved."""
        if tasks.get(key) is task:
            del tasks[key]
        if not task.cancelled():
            task.exception()

    def _start_reconciling(self, now: datetime) -> None:
        """Start asking about each organisation's unsettled sends, beside the units.

        One run at a time for an organisation. It only asks and records, never
        sends, so it runs whatever the unit's state. Its failure, a run past its
        time limit included, waits on its own increasing delay.
        """
        reconcile = getattr(self._host, "reconcile_due", None)
        if reconcile is None or self._stopping:
            return
        for key, organisation in list(self._organisations.items()):
            running = self._reconcile_tasks.get(key)
            if running is not None and not running.done():
                continue
            state = self._reconciling.setdefault(key, _Housekeeping())
            if state.at is not None and now < state.at:
                continue
            state.at = None
            task = asyncio.create_task(self._reconcile(reconcile, organisation.ctx, state))
            self._reconcile_tasks[key] = task
            task.add_done_callback(
                lambda finished, key=key: self._beside_done(self._reconcile_tasks, key, finished),
            )

    async def _reconcile(self, reconcile, ctx, state: _Housekeeping) -> None:
        """One bounded run of asking: a place, a time limit, its own failure."""
        try:
            async with self._reconcile_places:
                settled = await asyncio.wait_for(reconcile(ctx), self._reconcile_timeout_s)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # a timeout included
            state.failures += 1
            state.at = self._clock() + timedelta(seconds=self._failure_delay(state.failures))
            logger.warning("The worker's reconciliation failed: %s", type(exc).__name__)
        else:
            state.failures = 0
            if settled:
                # A run or a slot may be free now.
                self._wakeup.set()

    @tenantless
    async def reconciled(self) -> None:
        """Wait for the asking that runs now. A pass does not wait for it."""
        running = [task for task in self._reconcile_tasks.values() if not task.done()]
        if running:
            await asyncio.wait(running)

    async def _run_unit(self, ctx, account_id) -> tuple[int, datetime | None]:
        """One bounded unit. Returns what it ran and when it may run again."""
        done = 0
        active = getattr(self._host, "organisation_active", None)
        if active is not None and not await active(ctx):
            # Suspended: nothing is resumed or drained, and it waits. Cleaning
            # and asking about sends that left run beside the units.
            return done, self._clock() + timedelta(seconds=_CLOSED_RETRY_S)
        resume = getattr(self._flows, "_resume_completed", None)
        if resume is not None:
            # It sends too, so it has the deadline one intake item has.
            done += int(await asyncio.wait_for(
                resume(ctx), getattr(self._host, "item_deadline_s", None) or ITEM_DEADLINE_S,
            ) or 0)
        if account_id is None:
            return done, None
        if not await self._host.account_open(ctx, account_id):
            # Only this account waits: its organisation's other accounts still run.
            until = self._clock() + timedelta(seconds=_CLOSED_RETRY_S)
            self._blocked[(str(ctx.tenant_id), str(account_id))] = until
            return done, None
        self._blocked.pop((str(ctx.tenant_id), str(account_id)), None)
        done += int(await self._host.drain(ctx, account_id, lease_s=self._lease_s) or 0)
        return done, None

    async def _earliest_due(self) -> datetime | None:
        earliest = None
        now = self._clock()
        soon = now + timedelta(seconds=_MIN_RETRY_S)
        for key, organisation in self._organisations.items():
            candidates = [organisation.retry_at]
            housekeeping = self._housekeeping.get(key)
            if housekeeping is not None:
                # Housekeeping has its own interval, whatever the unit's state.
                candidates.append(housekeeping.at)
            asking = self._reconciling.get(key)
            if asking is not None:
                candidates.append(asking.at)
            if organisation.units:
                # Queued work is ready now: a closed account does not hold it.
                candidates.append(soon)
            if organisation.retry_at is None or organisation.retry_at <= now:
                try:
                    candidates.append(await self._host.next_work_at(organisation.ctx))
                except Exception as exc:  # one organisation's store never hides the rest
                    organisation.failures += 1
                    floor = now + timedelta(seconds=self._failure_delay(organisation.failures))
                    organisation.retry_at = floor
                    candidates.append(floor)
                    logger.warning(
                        "The worker could not read an organisation's due work: %s",
                        type(exc).__name__,
                    )
            # A blocked account is looked at again when its block ends.
            candidates.extend(
                moment for (tenant, _account), moment in self._blocked.items() if tenant == key
            )
            for moment in candidates:
                if moment is None:
                    continue
                # Due work that made no progress is retried shortly, not in a tight loop.
                if moment <= now:
                    moment = soon
                if earliest is None or moment < earliest:
                    earliest = moment
        if self._discovery_at is not None:
            moment = max(self._discovery_at, soon)
            if earliest is None or moment < earliest:
                earliest = moment
        return earliest

    @tenantless
    def next_due(self) -> datetime | None:
        """The earliest stored retry or claim lease, or None when only a wake starts work."""
        return self._next_due

    @tenantless
    def start(self) -> None:
        """Run passes in this loop's background until stop. One start is enough."""
        if self._task is not None:
            return
        self._stopping = False
        self._first_pass = True
        self._task = asyncio.get_running_loop().create_task(self._run())

    @tenantless
    async def stop(self) -> None:
        """Run no new unit. Wait a bounded time, then cancel and give back what holds."""
        self._stopping = True
        self._wakeup.set()
        task, self._task = self._task, None
        # The work beside the units first: what it holds goes back to them.
        await self._stop_beside(self._housekeeping_tasks, "housekeeping")
        await self._stop_beside(self._reconcile_tasks, "reconciliation")
        if task is None or task.done():
            return
        try:
            await asyncio.wait_for(asyncio.shield(task), self._stop_timeout_s)
        except TimeoutError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _stop_beside(self, running: dict, what: str) -> None:
        """Cancel every run beside the units and wait for it, within the stop bound."""
        tasks = [task for task in running.values() if not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*tasks, return_exceptions=True), self._stop_timeout_s,
                )
            except TimeoutError:
                logger.warning("The worker's %s did not stop in time", what)
        for key, task in list(running.items()):
            if task.done():
                del running[key]

    async def _run(self) -> None:
        while not self._stopping:
            if not self._first_pass:
                try:
                    await asyncio.wait_for(self._wakeup.wait(), self._wait_seconds())
                except TimeoutError:
                    pass
                self._wakeup.clear()
                if self._stopping:
                    return
            self._first_pass = False
            try:
                await self._run_passes()
            except Exception as exc:  # a pass never ends the loop
                logger.warning("The worker's pass failed: %s", type(exc).__name__)
                await asyncio.sleep(_FAILED_RETRY_S)

    async def _run_passes(self) -> None:
        """Run passes together, without a barrier between them.

        While any unit still runs, a unit that did work or a wake starts the
        next pass at once: a freed place serves the next ready organisation,
        and the slowest unit delays only itself. One organisation still runs
        one unit at a time, through its lock. Stop starts no new pass and
        waits for the running ones; a cancelled run stops every unit and
        waits until each has given its claim back.
        """
        running: set[asyncio.Task[int]] = set()
        # A wake or a progress from before this run is already in the queued work.
        self._wakeup.clear()
        self._progress.clear()
        try:
            running.add(asyncio.create_task(self.pass_once()))
            while True:
                for task in running:
                    if task.done() and not task.cancelled() and task.exception() is not None:
                        # Read it, say its type only, and wait before looking again.
                        logger.warning(
                            "The worker's pass failed: %s", type(task.exception()).__name__,
                        )
                        self._next_due = self._clock() + timedelta(seconds=_FAILED_RETRY_S)
                running = {task for task in running if not task.done()}
                if self._stopping:
                    if not running:
                        return
                    await asyncio.wait(running)
                    continue
                if self._wakeup.is_set() or self._progress.is_set():
                    self._wakeup.clear()
                    self._progress.clear()
                    running.add(asyncio.create_task(self.pass_once()))
                    continue
                if not running:
                    return
                waiters = {
                    asyncio.create_task(self._wakeup.wait()),
                    asyncio.create_task(self._progress.wait()),
                }
                try:
                    await asyncio.wait(
                        {*running, *waiters}, return_when=asyncio.FIRST_COMPLETED,
                    )
                finally:
                    for waiter in waiters:
                        waiter.cancel()
        finally:
            for task in running:
                task.cancel()
            if running:
                await asyncio.gather(*running, return_exceptions=True)

    def _wait_seconds(self) -> float:
        """How long to sleep: the next due time, but never past the idle check.

        ``next_due`` is None when only a wake would start work, and it is this
        process's view: work another process stores wakes nobody here. The
        idle check looks at storage again within the declared bound.
        """
        if self._next_due is None:
            return self._idle_s
        return max(0.0, min((self._next_due - self._clock()).total_seconds(), self._idle_s))
