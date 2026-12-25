"""Fetches new messages for every connected account of a polled network.

One poller serves every organisation the worker knows. Each account is claimed
in the database with the database's clock, so two workers never poll it at
once and its next time survives a restart. The claim already sets the next
time, a whole interval away, so a worker that dies or cannot write never makes
a platform be asked too soon. Each poll is its own task with a deadline: one
that fails or hangs delays no other account or organisation, and none of the
worker's other work, which never waits for this. Never more than
:data:`MAX_POLLS` run, and the organisations take turns at the free places.

Only a few connections are used by polls at once, so most stay free: the
poller's own reads and writes, and every transaction a poll starts, the
adapter's included, share one limit. Waiting for a platform holds none. A poll
whose time ends while it queues for the database is not a failure of its
account: it runs again soon, without the longer waits that follow a failure.

Receiving is not an outward action, so the stop switch does not hold it, and a
disabled module or a disconnected account is treated as ``Host.poll`` treats
them.
"""

from __future__ import annotations

import asyncio
import logging
from contextvars import ContextVar
from datetime import datetime, timezone

from kazsocial.kernel.context import bind_log
from kazsocial.kernel.base import tenantless
from kazsocial.kernel.effects import MAX_DEFER_S
from kazsocial.modules.storage.ports import connections_limited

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
#: No more than this many polls run.
MAX_POLLS = 64
#: With more than one organisation, none runs more than this many of them.
_ORGANISATION_POLLS = MAX_POLLS - MAX_POLLS // 4
#: The most accounts one claim takes.
_CLAIM_BATCH = 20
#: Polls use at most one in this many of the database's connections.
_POOL_SHARE = 3
#: A poll that never got its turn at the database runs again after this long.
_BUSY_S = 5.0
#: The loop looks at what it knows this often. It reads storage only when due.
_TICK_S = 1.0
_MIN_TICK_S = 0.05


class _Turn:
    """One place taken at the shared limit, until it is given back."""

    def __init__(self) -> None:
        self.held = True


#: The turns this context is inside. A child task starts with its parent's.
_INSIDE: ContextVar[tuple[tuple[object, _Turn | None], ...]] = ContextVar(
    "kazsocial_poll_turns", default=(),
)


class _Turns:
    """One poll's use of the shared limit, and whether it is queuing for it now.

    Entering it inside itself takes no second place, so a transaction started
    where a turn is already held does not wait for that turn.
    """

    def __init__(self, database: asyncio.Semaphore) -> None:
        self._database = database
        self._queued = 0
        #: How many turns it was given. The platform is asked after the first.
        self.taken = 0

    @property
    def waiting(self) -> bool:
        return self._queued > 0

    async def __aenter__(self) -> None:
        inside = _INSIDE.get()
        if any(owner is self and turn is not None and turn.held for owner, turn in inside):
            _INSIDE.set((*inside, (self, None)))
            return
        self._queued += 1
        try:
            await self._database.acquire()
        finally:
            self._queued -= 1
        self.taken += 1
        _INSIDE.set((*inside, (self, _Turn())))

    async def __aexit__(self, *exc: object) -> None:
        *outer, (_owner, turn) = _INSIDE.get()
        _INSIDE.set(tuple(outer))
        if turn is not None:
            turn.held = False
            self._database.release()


class Poller:
    """The loop that calls ``Host.poll`` for every account that is due."""

    #: How many run at once, and how many of them one organisation may have.
    MAX = MAX_POLLS
    ORGANISATION_MAX = _ORGANISATION_POLLS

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
        #: The places each organisation's claim holds before it knows what is due.
        self._reserved: dict[str, int] = {}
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
        self._reserved.clear()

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
                    organisations = list(self._organisations())
                    # One that is gone is forgotten: its time would stay in the
                    # past for ever, and the loop would never rest.
                    served = {str(ctx.tenant_id) for ctx in organisations}
                    for key in [key for key in self._look_at if key not in served]:
                        del self._look_at[key]
                    # The one that has waited longest takes its turn first.
                    for ctx in sorted(
                        organisations,
                        key=lambda ctx: self._look_at.get(str(ctx.tenant_id), 0.0),
                    ):
                        self._look(ctx, intervals, loop.time())
                soonest = min(
                    (at for key, at in self._look_at.items() if key not in self._claims),
                    default=loop.time() + _TICK_S,
                )
                if self._free() <= 0:
                    soonest = loop.time() + _TICK_S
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

    def _free(self) -> int:
        """The places no poll runs in and no claim has reserved."""
        return self.MAX - len(self._polls) - sum(self._reserved.values())

    def _room(self, key: str, now: float) -> int:
        """How many accounts this organisation may claim now."""
        organisations = [str(ctx.tenant_id) for ctx in self._organisations()]
        limit = self.MAX if len(organisations) <= 1 else self.ORGANISATION_MAX
        mine = sum(1 for organisation, _account in self._polls if organisation == key)
        # The free places are split between those waiting for one.
        waiting = sum(
            1 for other in organisations
            if other not in self._reserved and self._look_at.get(other, 0.0) <= now
        )
        free = self._free()
        share = max(1, free // max(1, waiting))
        return max(0, min(_CLAIM_BATCH, free, limit - mine, share))

    async def _claim(self, key: str, ctx, intervals) -> None:
        """Claim an organisation's due accounts and start a poll of each."""
        loop = asyncio.get_running_loop()
        room = self._room(key, loop.time())
        if not room:
            # With no place free it keeps its turn. At its own limit it waits.
            if self._free() > 0:
                self._look_at[key] = loop.time() + _TICK_S
            return
        # Reserved before anything is awaited: claims made at once share no place.
        self._reserved[key] = room
        # Taken out, so that a poll that ends meanwhile can leave an earlier time.
        self._look_at.pop(key, None)
        wait = self._look_s
        try:
            async with self._database, asyncio.timeout(_STORE_TIMEOUT_S):
                if not await self._host.organisation_active(ctx):
                    wait = _SUSPENDED_S
                    return
                claimed, due_in = await self._host.claim_polls(
                    ctx, intervals, self._deadline_s + _CLAIM_MARGIN_S, room,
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
            self._reserved.pop(key, None)
            self._look_sooner(key, loop.time() + wait)

    def _look_sooner(self, key: str, at: float) -> None:
        """Read this organisation at *at*, unless it is already to be read before."""
        self._look_at[key] = min(at, self._look_at.get(key, at))

    async def _poll(self, ctx, account_id, token, interval: float, failures: int) -> None:
        """One account's poll, its deadline, and when it runs next."""
        bind_log(ctx)
        turns = _Turns(self._database)

        async def asked() -> None:
            # Every transaction of this poll takes a turn, the adapter's too.
            with connections_limited(turns):
                await self._host.poll(ctx, account_id, database=turns)

        poll = asyncio.create_task(asked())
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
            if not turns.taken:  # never asked: the claim's later time is undone
                delay = min(interval, _BUSY_S)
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
                # The claim's end was all the last look knew of: this is sooner.
                self._look_sooner(
                    str(ctx.tenant_id), asyncio.get_running_loop().time() + delay,
                )
            except Exception as exc:  # the claim ends by itself
                logger.warning("A poll could not be recorded: %s", type(exc).__name__)
