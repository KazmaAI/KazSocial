"""Fetches new messages for every connected account of a polled network.

One poller serves every organisation the worker knows. Each account is claimed
in the database with the database's clock, so two workers never poll it at
once and its next time survives a restart. Each poll is its own task with a
deadline: one that fails or hangs delays no other account or organisation, and
none of the worker's other work, which never waits for this. Only a few polls
use the database at once, so most of its connections stay free. Waiting for a
platform holds none. A poll whose time ends while it queues for the database is
not a failure of its account: it runs again soon, without the longer waits that
follow a failure.

Receiving is not an outward action, so the stop switch does not hold it, and a
disabled module or a disconnected account is treated as ``Host.poll`` treats
them.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from kazsocial.kernel.base import tenantless
from kazsocial.kernel.effects import MAX_DEFER_S

logger = logging.getLogger(__name__)

#: The longest one poll may take, unless the composition says otherwise.
POLL_DEADLINE_S = 60.0
#: A claim outlives its poll's deadline by this much, for the last write.
_CLAIM_MARGIN_S = 30.0
#: The longest wait after repeated failures.
_BACKOFF_MAX_S = 3600.0
#: A suspended organisation is looked at again after this long.
_SUSPENDED_S = 60.0
#: The longest one of the poller's own reads or writes may take.
_STORE_TIMEOUT_S = 30.0
#: No more accounts are claimed while this many polls run.
MAX_POLLS = 64
#: Polls use at most one in this many of the database's connections.
_POOL_SHARE = 3
#: A poll that never got its turn at the database runs again after this long.
_BUSY_S = 5.0
#: The loop looks at what it knows this often. It reads storage only when due.
_TICK_S = 1.0
_MIN_TICK_S = 0.05


class _Turns:
    """One poll's use of the shared limit, and whether it is queuing for it now."""

    def __init__(self, database: asyncio.Semaphore) -> None:
        self._database = database
        self.waiting = False
        #: How many turns it was given. The platform is asked after the first.
        self.taken = 0

    async def __aenter__(self) -> None:
        self.waiting = True
        await self._database.acquire()
        self.waiting = False
        self.taken += 1

    async def __aexit__(self, *exc: object) -> None:
        self._database.release()


class Poller:
    """The loop that calls ``Host.poll`` for every account that is due."""

    def __init__(
        self, host, organisations, *, interval_s: float | None = None,
        look_s: float = 30.0, deadline_s: float | None = None,
        pool_limit: int | None = None,
    ) -> None:
        from kazsocial.modules.runtime.settings import poll_seconds

        self._host = host
        #: The contexts of the organisations to serve, read on every tick.
        self._organisations = organisations
        self._interval_s = poll_seconds(interval_s)
        #: The longest an organisation goes unread, so a new account is found.
        self._look_s = look_s
        self._deadline_s = (
            POLL_DEADLINE_S if deadline_s is None or not deadline_s > 0 else float(deadline_s)
        )
        #: Held by every use of the database, and by nothing that waits for a platform.
        self._database = asyncio.Semaphore(max(1, (pool_limit or 1) // _POOL_SHARE))
        self._task: asyncio.Task | None = None
        self._claims: dict[str, asyncio.Task] = {}
        self._polls: dict[tuple[str, str], asyncio.Task] = {}
        #: The loop time each organisation is next read.
        self._look_at: dict[str, float] = {}

    @tenantless
    def start(self) -> None:
        if self._task is None:
            self._look_at.clear()
            self._task = asyncio.get_running_loop().create_task(self._run())

    @tenantless
    async def stop(self) -> None:
        """Start no new poll, cancel the running ones and give their claims back."""
        task, self._task = self._task, None
        if task is None:
            return
        running = [task, *self._claims.values(), *self._polls.values()]
        for one in running:
            one.cancel()
        _done, left = await asyncio.wait(running, timeout=_STORE_TIMEOUT_S)
        if left:
            logger.warning("Polling did not stop in time")
        self._claims.clear()
        self._polls.clear()

    def _intervals(self) -> dict[str, float]:
        """The seconds between polls of each polled network: never under its own."""
        polled = getattr(getattr(self._host, "_registry", None), "polled", None)
        if polled is None:
            return {}
        return {
            network: max(self._interval_s, declared) for network, declared in polled().items()
        }

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            try:
                intervals = self._intervals()
                if intervals:
                    for ctx in tuple(self._organisations()):
                        self._look(ctx, intervals, loop.time())
                soonest = min(self._look_at.values(), default=loop.time() + _TICK_S)
                await asyncio.sleep(max(_MIN_TICK_S, min(_TICK_S, soonest - loop.time())))
            except Exception as exc:  # the loop never ends on a fault
                logger.warning("The poller failed: %s", type(exc).__name__)
                await asyncio.sleep(_TICK_S)

    def _look(self, ctx, intervals, now: float) -> None:
        key = str(ctx.tenant_id)
        if key in self._claims or self._look_at.get(key, 0.0) > now:
            return
        self._claims[key] = asyncio.create_task(self._claim(key, ctx, intervals))
        self._claims[key].add_done_callback(lambda _done, key=key: self._claims.pop(key, None))

    async def _claim(self, key: str, ctx, intervals) -> None:
        """Claim an organisation's due accounts and start a poll of each."""
        loop = asyncio.get_running_loop()
        wait = self._look_s
        try:
            async with self._database, asyncio.timeout(_STORE_TIMEOUT_S):
                if len(self._polls) >= MAX_POLLS:
                    wait = _TICK_S
                    return
                if not await self._host.organisation_active(ctx):
                    wait = _SUSPENDED_S
                    return
                claimed, due_in = await self._host.claim_polls(
                    ctx, tuple(intervals), self._deadline_s + _CLAIM_MARGIN_S,
                )
            for account_id, network, token, failures in claimed:
                pair = (key, str(account_id))
                if pair in self._polls:
                    continue  # a poll of it that ignored its deadline still runs
                task = asyncio.create_task(
                    self._poll(ctx, account_id, token, intervals[network], failures),
                )
                self._polls[pair] = task
                task.add_done_callback(lambda _done, pair=pair: self._polls.pop(pair, None))
            if due_in is not None:
                wait = min(wait, max(due_in, _MIN_TICK_S))
        except Exception as exc:  # one organisation's store never stops the rest
            logger.warning("An organisation's polls could not be claimed: %s", type(exc).__name__)
        finally:
            self._look_at[key] = loop.time() + wait

    async def _poll(self, ctx, account_id, token, interval: float, failures: int) -> None:
        """One account's poll, its deadline, and when it runs next."""
        turns = _Turns(self._database)
        poll = asyncio.create_task(self._host.poll(ctx, account_id, database=turns))
        delay, failed = interval, False
        try:
            done, _ = await asyncio.wait({poll}, timeout=self._deadline_s)
            if not done:
                queued = turns.waiting
                poll.cancel()
                await asyncio.wait({poll})
                if not queued:
                    raise TimeoutError
                # This worker was busy, and the account did nothing wrong. One
                # that was already asked keeps the pace its network allows.
                if not turns.taken:
                    delay = min(interval, _BUSY_S)
                logger.warning("A poll of account %s got no turn at the database", account_id)
            else:
                poll.result()
        except asyncio.CancelledError:
            poll.cancel()
            await asyncio.wait({poll})
            raise
        except Exception as exc:
            failed = True
            delay = min(interval * 2.0 ** min(failures + 1, 20), max(_BACKOFF_MAX_S, interval))
            not_before = getattr(exc, "not_before", None)
            if isinstance(not_before, datetime):
                wait = (not_before - datetime.now(timezone.utc)).total_seconds()
                delay = max(delay, min(wait, MAX_DEFER_S))
            logger.warning("A poll of account %s failed: %s", account_id, type(exc).__name__)
        finally:
            try:
                async with asyncio.timeout(_STORE_TIMEOUT_S), self._database:
                    await self._host.finish_poll(ctx, account_id, token, delay, failed)
            except Exception as exc:  # the claim ends by itself
                logger.warning("A poll could not be recorded: %s", type(exc).__name__)
