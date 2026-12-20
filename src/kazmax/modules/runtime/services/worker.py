"""The one worker for the work a request only stores.

Poll, webhook and the desk's receive store a row and wake this worker; they
never run completion processing, card delivery or pending intake work
themselves. One worker serves every organisation, one unit per organisation
per pass, in rotation, so a busy or failing organisation does not starve the
others.

Contract:

* ``wake(ctx, account_id=None)`` records a unit (an organisation, and the
  account whose work it is) and returns. It is synchronous.
* ``pass_once()`` runs one fair pass and returns how many units ran.
* ``next_due()`` is the time of the earliest stored retry or claim lease, or
  None when the worker waits for a wake.
* ``start()`` runs passes in a background task of this loop.
* ``stop()`` runs no new unit; the current unit finishes or gives back what
  it holds.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from kazmax.kernel.base import tenantless
from kazmax.kernel.errors import KillSwitchEngaged

logger = logging.getLogger(__name__)

#: A unit whose account is closed (module off, disconnected) is not claimed again
#: for this long; its work stays stored.
_CLOSED_RETRY_S = 60.0
#: An organisation that failed outside a claim waits this long before a new pass.
_FAILED_RETRY_S = 5.0


@dataclass
class _Organisation:
    """One organisation's queued units, and when it may run again."""

    ctx: object
    units: deque = field(default_factory=deque)
    retry_at: datetime | None = None


class RuntimeWorker:
    """The only place stored work is handed on: completions, cards and intake."""

    def __init__(
        self, host, flows, *, organisations=(), clock=None, lease_s: float = 60.0,
    ) -> None:
        self._host = host
        self._flows = flows
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lease_s = lease_s
        self._organisations: dict[str, _Organisation] = {}
        self._order: deque[str] = deque()
        self._blocked: dict[tuple[str, str], datetime] = {}
        self._wakeup = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._next_due: datetime | None = None
        for ctx in organisations:
            self._organisation(ctx)

    def wake(self, ctx, account_id=None) -> None:
        """A request stored something. Record the unit and return."""
        organisation = self._organisation(ctx)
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

    @tenantless
    async def pass_once(self) -> int:
        """One fair pass: at most one unit per organisation, in rotation.

        A unit runs completion processing (which drains cards too) and then the
        pending intake work of its account. An organisation that is stopped or
        fails is set aside until its retry; the pass goes on with the rest.
        """
        done = 0
        now = self._clock()
        for key in list(self._order):
            organisation = self._organisations.get(key)
            if organisation is None:
                continue
            if organisation.retry_at is not None and organisation.retry_at > now:
                continue
            self._order.remove(key)
            self._order.append(key)
            if not organisation.units:
                for account in await self._host.due_accounts(organisation.ctx):
                    blocked_until = self._blocked.get((key, str(account)))
                    if blocked_until is None or blocked_until <= now:
                        organisation.units.append(account)
            if not organisation.units:
                organisation.units.append(None)
            unit = organisation.units.popleft()
            try:
                done += await self._run_unit(organisation.ctx, unit)
                organisation.retry_at = None
            except KillSwitchEngaged as exc:
                organisation.units.appendleft(unit)
                organisation.retry_at = None
                logger.warning(
                    "The worker keeps its work while the switch is engaged: %s", exc.scope,
                )
            except Exception as exc:
                organisation.units.appendleft(unit)
                organisation.retry_at = now + timedelta(seconds=_FAILED_RETRY_S)
                logger.warning(
                    "The worker's organisation failed: %s", type(exc).__name__,
                )
        self._next_due = await self._earliest_due()
        return done

    async def _run_unit(self, ctx, account_id) -> int:
        done = 0
        resume = getattr(self._flows, "_resume_completed", None)
        if resume is not None:
            done += int(await resume(ctx) or 0)
        if account_id is None:
            return done
        if not await self._host.account_open(ctx, account_id):
            self._blocked[(str(ctx.tenant_id), str(account_id))] = (
                self._clock() + timedelta(seconds=_CLOSED_RETRY_S)
            )
            return done
        self._blocked.pop((str(ctx.tenant_id), str(account_id)), None)
        done += int(await self._host.drain(ctx, account_id) or 0)
        return done

    async def _earliest_due(self) -> datetime | None:
        earliest = None
        for organisation in self._organisations.values():
            candidates = [organisation.retry_at, await self._host.next_work_at(organisation.ctx)]
            for moment in candidates:
                if moment is not None and (earliest is None or moment < earliest):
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
        self._task = asyncio.get_running_loop().create_task(self._run())

    @tenantless
    async def stop(self) -> None:
        """Run no new unit. The current one finishes or gives back what it holds."""
        self._stopping = True
        self._wakeup.set()
        task, self._task = self._task, None
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)

    async def _run(self) -> None:
        while not self._stopping:
            try:
                await asyncio.wait_for(self._wakeup.wait(), self._wait_seconds())
            except TimeoutError:
                pass
            self._wakeup.clear()
            if self._stopping:
                return
            try:
                await self.pass_once()
            except Exception as exc:  # a pass never ends the loop
                logger.warning("The worker's pass failed: %s", type(exc).__name__)
                await asyncio.sleep(_FAILED_RETRY_S)

    def _wait_seconds(self) -> float | None:
        if self._next_due is None:
            return None
        return max(0.0, (self._next_due - self._clock()).total_seconds())
