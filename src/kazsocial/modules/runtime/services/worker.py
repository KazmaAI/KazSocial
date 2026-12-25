"""The one worker for the work a request only stores.

Poll, webhook and the desk's receive store a row and wake this worker; they
never run completion processing, card delivery or pending intake work
themselves. One worker serves every organisation, one new unit per
organisation per pass, in rotation, so a busy or failing organisation does not
starve the others.

One organisation runs one unit at a time while its units move. A unit that has
run for ``_STALLED_AFTER_S`` (a platform that does not answer, a slow read) no
longer keeps the organisation's other accounts waiting: another unit starts
beside it, up to ``units - 1`` (at least two) for one organisation. An account
never runs in two units, and completed approvals are resumed by one task at a
time for an organisation.

Contract:

* ``wake(ctx, account_id=None)`` records a unit (an organisation, and the
  account whose work it is) and returns. It is synchronous. It also clears
  that organisation's backoff and that account's: a wake means something changed.
* ``pass_once()`` runs one fair pass and returns how many units ran. A unit is
  bounded: the Host hands on a fixed number of items, then yields.
* ``next_due()`` is the earliest stored retry, claim lease or blocked time, or
  None when the worker waits for a wake. Each organisation's due time is read at
  the end of its own unit, within a time limit; choosing the next pass reads no
  storage, so one organisation's stalled read delays no other.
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

Every organisation is served on its own, and so is every piece of it: a
failing account and a failing resume of approvals each wait their own
increasing delay, and the rest goes on. A store that could not be read holds
the organisation, so nothing is sent on a missing answer.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.base import tenantless
from kazsocial.kernel.context import Actor, ActorKind, Context, bind_log
from kazsocial.kernel.errors import KillSwitchEngaged
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.runtime.services.host import ITEM_DEADLINE_S
from kazsocial.modules.runtime.services.poller import Poller
from kazsocial.modules.runtime.services.streams import NetworkStreams, Streamer
from kazsocial.modules.storage.ports import could_not_tell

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
#: A stop switch with one of these scopes holds the whole organisation; any
#: other (an account, a workspace, a kind of action) holds the account alone.
_WHOLE_SCOPES = ("tenant", "suspended", "unknown")
#: A due time already in the past is retried after this, never in a tight loop.
_MIN_RETRY_S = 1.0
#: stop() waits this long for the running unit, then cancels it and gives it back.
_STOP_TIMEOUT_S = 30.0
#: A unit that has run this long no longer keeps its organisation's other work
#: waiting: another unit may start beside it.
_STALLED_AFTER_S = 1.0
#: Beside a stalled unit, storage is looked at again this often without a wake.
_COMPANY_EVERY_S = 5.0
#: The longest one read the worker makes itself may take.
_READ_TIMEOUT_S = 30.0
#: The longest one housekeeping run may take. It matches the database's statement
#: timeout, so a place is freed even when a locked table holds the run.
_HOUSEKEEPING_TIMEOUT_S = 30.0
#: The longest one organisation's asking about unsettled sends may take, all its
#: asks together. They run at once, each with its own shorter limit.
_RECONCILE_RUN_TIMEOUT_S = 60.0

#: The actor of the worker's own organisation walk. It is system work under a tenant.
_SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-0000000000ff")


@dataclass
class _Wait:
    """One account's failures, and when it may run again."""

    at: datetime | None = None
    failures: int = 0


@dataclass
class _Organisation:
    """One organisation's queued units, what of it runs now, and what waits."""

    ctx: object
    units: deque = field(default_factory=deque)
    #: The organisation's own wait: suspended, or its stores could not be read.
    retry_at: datetime | None = None
    failures: int = 0
    #: When its stored work is next due, as its last unit read it.
    due_at: datetime | None = None
    read_failures: int = 0
    #: A due read runs now; ``reread`` asks it to read once more.
    reading: bool = False
    reread: bool = False
    #: Its unit tasks, each with the loop time it took a place (None: waiting).
    tasks: dict = field(default_factory=dict)
    #: The accounts a unit holds now. An account is never in two units.
    busy: set = field(default_factory=set)
    #: An account that failed or was stopped, by its id.
    waits: dict = field(default_factory=dict)
    #: The one resume of completed approvals, and its own wait.
    resume: asyncio.Task | None = None
    resume_at: datetime | None = None
    resume_failures: int = 0
    #: The loop time a unit of it last started.
    looked: float = 0.0

    @property
    def queued(self) -> bool:
        return any(not task.done() for task in self.tasks)

    def waiting(self, account, now: datetime) -> bool:
        wait = self.waits.get(str(account))
        return wait is not None and wait.at is not None and wait.at > now

    def ready_unit(self, now: datetime) -> bool:
        """A queued unit no other unit holds and no wait keeps back."""
        return any(
            str(unit) not in self.busy and not self.waiting(unit, now) for unit in self.units
        )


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
        stalled_after_s: float | None = None, read_timeout_s: float | None = None,
        poll_s: float | None = None, poll_deadline_s: float | None = None,
        pool_limit: int | None = None, streams=(),
    ) -> None:
        from kazsocial.modules.runtime.settings import (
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
        #: One organisation never takes every place, unless there are only two.
        self._share = 1 if self._max_units == 1 else max(2, self._max_units - 1)
        self._stalled_after_s = stalled_after_s or _STALLED_AFTER_S
        self._read_timeout_s = read_timeout_s or _READ_TIMEOUT_S
        #: Due times are read after a unit gave its place back, on their own places.
        self._read_places = asyncio.Semaphore(max(2, self._max_units))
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
        #: New messages of polled networks are fetched beside everything else.
        self._poller = Poller(
            host, lambda: [organisation.ctx for organisation in self._organisations.values()],
            interval_s=poll_s, look_s=self._idle_s, deadline_s=poll_deadline_s,
            pool_limit=pool_limit,
        )
        #: Connections held open, for ``stream`` networks and the chat sources given.
        self._streamers = tuple(
            Streamer(
                source, lambda: [item.ctx for item in self._organisations.values()],
                pool_limit=pool_limit,
            )
            for source in (NetworkStreams(host), *streams)
        )

    def wake(self, ctx, account_id=None) -> None:
        """A request stored something, or a switch was released. Record it and return."""
        organisation = self._organisation(ctx)
        organisation.retry_at = None
        organisation.resume_at = None
        wait = organisation.waits.get(str(account_id))
        if wait is not None:
            wait.at = None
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
            named = {
                str(tenant_id) for tenant_id in await asyncio.wait_for(
                    self._tenants(), self._read_timeout_s,
                )
            }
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
        """One fair pass: at most one new bounded unit per organisation, in rotation.

        Units of different organisations run together, up to the bound
        (``runtime.worker.units``, never more than the database pool can
        serve). A unit runs completion processing (which drains cards too) and
        the pending intake work of one account. An organisation whose units
        have all stalled gets another beside them; one that is stopped or fails
        is set aside until its retry, and the pass goes on with the rest.
        """
        return await self._pass(full=True)

    async def _pass(self, *, full: bool) -> int:
        """A full pass serves every ready organisation; else only those with cause."""
        if full:
            await self._discover()
        now = self._clock()
        # Started beside the units, never awaited here: a slow clean-up holds
        # neither this pass, nor the next, nor a wake, nor another organisation.
        self._start_housekeeping(now)
        if full:
            # Asked with every pass that something caused, not with the clock's.
            self._start_reconciling(now)
        tick = asyncio.get_running_loop().time()
        ready: list[tuple[str, _Organisation]] = []
        for key in list(self._order):
            organisation = self._organisations.get(key)
            if organisation is None:
                continue
            if organisation.retry_at is not None and organisation.retry_at > now:
                continue
            if organisation.queued:
                if not self._needs_company(organisation, now, tick):
                    continue
            elif not full and not self._has_cause(key, organisation, now):
                continue
            self._order.remove(key)
            self._order.append(key)
            ready.append((key, organisation))
        done = 0
        if ready:
            tasks = []
            for key, organisation in ready:
                task = asyncio.create_task(
                    self._guarded(key, organisation, now, self._places),
                )
                organisation.tasks[task] = None
                task.add_done_callback(
                    lambda finished, organisation=organisation: organisation.tasks.pop(
                        finished, None,
                    ),
                )
                tasks.append(task)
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
        if not self._stopping:
            self._next_due = self._schedule()
        return done

    def _needs_company(self, organisation: _Organisation, now: datetime, tick: float) -> bool:
        """Every unit of it has stalled, its share allows one more, and there is cause."""
        running = [since for task, since in organisation.tasks.items() if not task.done()]
        if len(running) >= self._share:
            return False
        if any(since is None or tick - since < self._stalled_after_s for since in running):
            return False
        return organisation.ready_unit(now) or tick - organisation.looked >= _COMPANY_EVERY_S

    def _has_cause(self, key: str, organisation: _Organisation, now: datetime) -> bool:
        """Something this process already knows is due. No storage is read."""
        return organisation.ready_unit(now) or any(
            moment <= now for moment in self._moments(key, organisation)
        )

    async def _guarded(self, key: str, organisation: _Organisation, now: datetime,
                       bound: asyncio.Semaphore) -> int:
        """One organisation's unit, under the pass bound."""
        bind_log(organisation.ctx)
        async with bound:
            # It may have waited long for its place: look again.
            retry_at = organisation.retry_at
            if self._stopping or (retry_at is not None and retry_at > self._clock()):
                return 0
            organisation.looked = asyncio.get_running_loop().time()
            organisation.tasks[asyncio.current_task()] = organisation.looked
            try:
                done = await self._serve(key, organisation, now)
            except KillSwitchEngaged as exc:
                organisation.retry_at = now + timedelta(seconds=_STOPPED_RETRY_S)
                logger.warning(
                    "The worker keeps its work while the switch is engaged: %s", exc.scope,
                )
                return 0
            except Exception as exc:  # one organisation never ends the pass
                organisation.failures += 1
                organisation.retry_at = self._clock() + timedelta(
                    seconds=self._failure_delay(organisation.failures),
                )
                logger.warning(
                    "The worker's organisation failed: %s", type(exc).__name__,
                )
                return 0
        if done:
            # A place is free again: the next ready organisation starts.
            self._progress.set()
        if not self._stopping:
            await self._read_due(organisation)
        return done

    async def _serve(self, key: str, organisation: _Organisation, now: datetime) -> int:
        """One organisation's unit. Returns what it ran."""
        ctx = organisation.ctx
        active = getattr(self._host, "organisation_active", None)
        if active is not None and not await asyncio.wait_for(active(ctx), self._read_timeout_s):
            # Suspended: nothing is resumed or drained, and it waits. Cleaning
            # and asking about sends that left run beside the units.
            organisation.retry_at = self._clock() + timedelta(seconds=_CLOSED_RETRY_S)
            return 0
        resume = self._start_resume(organisation, now)
        done = taken = 0
        try:
            if resume is not None:
                # Completions go first, but intake does not wait for a slow one.
                await asyncio.wait({resume}, timeout=self._stalled_after_s)
                if resume.done():
                    # The organisation could not be read, or is stopped: this
                    # raises, and nothing is taken in.
                    done = resume.result()
                    resume = None
            unit = await self._pick(key, organisation, now)
            if unit is not None:
                taken = await self._drain_unit(key, organisation, unit, now)
                if taken:
                    self._progress.set()
            if resume is not None:
                done = await resume
        except asyncio.CancelledError:
            if resume is not None:
                resume.cancel()
            raise
        finally:
            if resume is not None:
                # A failure here does not cut off a send that is under way: the
                # resume has its own deadline. Whatever it ended with is read,
                # so nothing is left unretrieved.
                await asyncio.gather(resume, return_exceptions=True)
        organisation.failures = 0
        if organisation.retry_at is not None and organisation.retry_at <= now:
            organisation.retry_at = None
        return done + taken

    def _start_resume(self, organisation: _Organisation, now: datetime) -> asyncio.Task | None:
        """The organisation's completed approvals, unless they are being resumed or wait."""
        resume = getattr(self._flows, "_resume_completed", None)
        if resume is None or (organisation.resume is not None and not organisation.resume.done()):
            return None
        if organisation.resume_at is not None and organisation.resume_at > now:
            return None
        organisation.resume = asyncio.create_task(self._resume(resume, organisation, now))
        return organisation.resume

    async def _resume(self, resume, organisation: _Organisation, now: datetime) -> int:
        """One bounded resume.

        A platform that hangs or fails here fails on its own: intake goes on.
        A store that could not be read, or a switch over the whole
        organisation, is raised: its unit then takes nothing in.
        """
        try:
            # It sends too, so it has the deadline one intake item has, unless
            # each of its sends has its own: ending it would end them all.
            deadline = (
                None if hasattr(self._flows, "item_deadline_s")
                else getattr(self._host, "item_deadline_s", None) or ITEM_DEADLINE_S
            )
            done = int(await asyncio.wait_for(resume(organisation.ctx), deadline) or 0)
        except KillSwitchEngaged as exc:
            if exc.scope in _WHOLE_SCOPES:
                raise
            organisation.resume_at = now + timedelta(seconds=_STOPPED_RETRY_S)
            logger.warning(
                "The worker keeps its work while the switch is engaged: %s", exc.scope,
            )
            return 0
        except Exception as exc:  # a timeout included
            if could_not_tell(exc):
                raise
            organisation.resume_failures += 1
            organisation.resume_at = now + timedelta(
                seconds=self._failure_delay(organisation.resume_failures),
            )
            logger.warning("The worker's approval resume failed: %s", type(exc).__name__)
            return 0
        organisation.resume_at, organisation.resume_failures = None, 0
        return done

    async def _pick(self, key: str, organisation: _Organisation, now: datetime):
        """The next account this unit runs, or None."""
        # Every due account joins the back of the queue each time, so one that
        # is woken again and again cannot keep another's work waiting.
        due = await asyncio.wait_for(
            self._host.due_accounts(organisation.ctx), self._read_timeout_s,
        )
        queued = {str(unit) for unit in organisation.units}
        # A block that has ended is forgotten: left, it would read as due for ever.
        for pair in [
            pair for pair, until in self._blocked.items() if pair[0] == key and until <= now
        ]:
            del self._blocked[pair]
        for account in due:
            if str(account) not in queued and (key, str(account)) not in self._blocked:
                organisation.units.append(account)
        for position, unit in enumerate(organisation.units):
            if str(unit) not in organisation.busy and not organisation.waiting(unit, now):
                del organisation.units[position]
                return unit
        return None

    async def _drain_unit(self, key: str, organisation: _Organisation, unit,
                          now: datetime) -> int:
        """One account's bounded intake. Its failure and its wait are its own."""
        ctx, account = organisation.ctx, str(unit)
        organisation.busy.add(account)
        try:
            if not await asyncio.wait_for(
                self._host.account_open(ctx, unit), self._read_timeout_s,
            ):
                # Only this account waits: its organisation's other accounts still run.
                self._blocked[(key, account)] = self._clock() + timedelta(seconds=_CLOSED_RETRY_S)
                organisation.waits.pop(account, None)
                return 0
            self._blocked.pop((key, account), None)
            done = int(await self._host.drain(ctx, unit, lease_s=self._lease_s) or 0)
        except KillSwitchEngaged as exc:
            self._requeue(organisation, unit)
            if exc.scope not in _WHOLE_SCOPES:
                # The switch is narrower than the organisation: the others go on.
                organisation.waits.setdefault(account, _Wait()).at = (
                    now + timedelta(seconds=_STOPPED_RETRY_S)
                )
            else:
                organisation.retry_at = now + timedelta(seconds=_STOPPED_RETRY_S)
            logger.warning(
                "The worker keeps its work while the switch is engaged: %s", exc.scope,
            )
            return 0
        except Exception as exc:
            self._requeue(organisation, unit)
            wait = organisation.waits.setdefault(account, _Wait())
            wait.failures += 1
            wait.at = now + timedelta(seconds=self._failure_delay(wait.failures))
            logger.warning("The worker's account failed: %s", type(exc).__name__)
            return 0
        finally:
            organisation.busy.discard(account)
        organisation.waits.pop(account, None)
        return done

    async def _read_due(self, organisation: _Organisation) -> None:
        """Read when this organisation's work is next due. One read at a time for it."""
        if organisation.reading:
            organisation.reread = True
            return
        organisation.reading = True
        try:
            organisation.reread = True
            while organisation.reread and not self._stopping:
                organisation.reread = False
                if organisation.retry_at is not None and organisation.retry_at > self._clock():
                    # It waits: what was due before is not a reason to look sooner.
                    organisation.due_at = None
                    return
                try:
                    async with self._read_places:
                        organisation.due_at = await asyncio.wait_for(
                            self._host.next_work_at(organisation.ctx), self._read_timeout_s,
                        )
                except Exception as exc:  # one organisation's store never hides the rest
                    organisation.read_failures += 1
                    organisation.due_at = None
                    organisation.retry_at = self._clock() + timedelta(
                        seconds=self._failure_delay(organisation.read_failures),
                    )
                    logger.warning(
                        "The worker could not read an organisation's due work: %s",
                        type(exc).__name__,
                    )
                else:
                    organisation.read_failures = 0
        finally:
            organisation.reading = False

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

    def _moments(self, key: str, organisation: _Organisation):
        """Every time this process knows this organisation has something to do."""
        waits = [wait.at for wait in organisation.waits.values()]
        # A blocked account is looked at again when its block ends.
        blocked = [moment for (tenant, _account), moment in self._blocked.items() if tenant == key]
        for moment in (
            organisation.retry_at, organisation.due_at, organisation.resume_at, *waits, *blocked,
        ):
            if moment is not None:
                yield moment

    def _schedule(self) -> datetime | None:
        """The earliest known time to pass again. It awaits nothing."""
        earliest = None
        now = self._clock()
        soon = now + timedelta(seconds=_MIN_RETRY_S)
        for key, organisation in self._organisations.items():
            running = organisation.queued
            candidates = list(self._moments(key, organisation))
            for state in (self._housekeeping.get(key), self._reconciling.get(key)):
                # They have their own intervals, whatever the unit's state.
                if state is not None and state.at is not None:
                    candidates.append(state.at)
            if not running and organisation.ready_unit(now):
                # Queued work is ready now: a closed account does not hold it.
                candidates.append(soon)
            for moment in candidates:
                # Due work that made no progress is retried shortly, not in a
                # tight loop; a unit that runs now looks again when it ends.
                if moment <= now:
                    if running:
                        continue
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
        self._poller.start()
        for streamer in self._streamers:
            streamer.start()

    @tenantless
    async def stop(self) -> None:
        """Run no new unit. Wait a bounded time, then cancel and give back what holds."""
        self._stopping = True
        self._wakeup.set()
        task, self._task = self._task, None
        await self._poller.stop()
        for streamer in self._streamers:
            await streamer.stop()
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
        and the slowest unit delays only itself. A clock of its own serves what
        falls due meanwhile and gives a stalled organisation a second unit, and
        storage is looked at in full every idle check. Stop starts no new pass
        and waits for the running ones; a cancelled run stops every unit and
        waits until each has given its claim back.
        """
        running: set[asyncio.Task[int]] = set()
        loop = asyncio.get_running_loop()
        full_at = loop.time()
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
                    full_at = loop.time()
                    running.add(asyncio.create_task(self.pass_once()))
                    continue
                if not running:
                    return
                waiters = {
                    asyncio.create_task(self._wakeup.wait()),
                    asyncio.create_task(self._progress.wait()),
                }
                wait_s = self._stalled_after_s
                if self._next_due is not None:
                    until = (self._next_due - self._clock()).total_seconds()
                    wait_s = min(wait_s, max(until, self._stalled_after_s / 10))
                try:
                    finished, _ = await asyncio.wait(
                        {*running, *waiters}, timeout=wait_s,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                finally:
                    for waiter in waiters:
                        waiter.cancel()
                if not finished and not self._stopping:
                    full = loop.time() - full_at >= self._idle_s
                    if full:
                        full_at = loop.time()
                    running.add(asyncio.create_task(self._pass(full=full)))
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
