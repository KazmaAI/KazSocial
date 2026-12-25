"""Held-open connections: one for each account or chat connection of a ``stream`` adapter.

The poller's claims do the work: one worker holds a target while its claim is
renewed, a failed connection waits longer each time, and shutdown gives the
claims back. Receiving is not an outward action, so the stop switch does not
hold it, as it does not hold polling; a disabled module, a closed or withdrawn
account and a suspended organisation close it.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import nullcontext
from datetime import datetime, timezone

from kazsocial.kernel.context import bind_log
from kazsocial.kernel.effects import MAX_DEFER_S
from kazsocial.kernel.errors import CredentialsRefused
from kazsocial.modules.runtime.services.poller import Poller
from kazsocial.modules.storage.ports import connections_limited

logger = logging.getLogger(__name__)

_STREAM = "mentions"
#: The first wait before connecting again, and the longest.
_RETRY_S = 5.0
_BACKOFF_MAX_S = 300.0
#: A connection that lasted this long worked: the waits start over.
_WORKED_S = 60.0
#: Whether it may still be held is asked this often.
_CHECK_S = 15.0
_LEASE_S = 90.0
_STORE_TIMEOUT_S = 30.0
MAX_STREAMS = 256


async def pump(events, *, idle_s: float, take, still_open, check_s: float = _CHECK_S) -> None:
    """Give each event to *take* before the module's generator goes on.

    Returns when the platform ends it or *still_open* says no; raises
    ``TimeoutError`` after *idle_s* of silence. The generator is always closed,
    and one whose event was not stored is closed where it yielded.
    """
    loop = asyncio.get_running_loop()
    waiting = None
    asked = float("-inf")
    try:
        while True:
            waiting = asyncio.ensure_future(anext(events))
            heard = loop.time()
            while True:
                if loop.time() - asked >= check_s:
                    asked = loop.time()
                    if not await still_open():
                        return
                left = heard + idle_s - loop.time()
                if left <= 0:
                    raise TimeoutError("The connection went silent.")
                done, _ = await asyncio.wait({waiting}, timeout=min(check_s, left))
                if done:
                    break
            try:
                event = waiting.result()
            except StopAsyncIteration:
                return
            await take(event)
    finally:
        if waiting is not None and not waiting.done():
            waiting.cancel()
            await asyncio.wait({waiting})
        await events.aclose()


class Streamer(Poller):
    """The poller's loop, for claims that are held instead of finished at once.

    A *source* is ``NetworkStreams`` or ``ChannelStreams``: ``intervals``,
    ``organisation_active``, ``claim_polls``, ``renew_poll``, ``finish_poll``
    and ``run``.
    """

    MAX = MAX_STREAMS
    ORGANISATION_MAX = MAX_STREAMS - MAX_STREAMS // 4

    def __init__(self, source, organisations, *, pool_limit: int | None = None) -> None:
        super().__init__(
            source, organisations, look_s=_CHECK_S, deadline_s=_LEASE_S - 30.0,
            pool_limit=pool_limit,
        )

    def _intervals(self) -> dict[str, float]:
        return {name: _RETRY_S for name in self._host.intervals()}

    async def _poll(self, ctx, target, token, interval: float, failures: int) -> None:
        """Hold one connection and its claim, then say when to connect again."""
        bind_log(ctx)
        loop = asyncio.get_running_loop()
        started = loop.time()
        held = asyncio.create_task(self._host.run(ctx, target, self._database))
        delay, failed, lost = interval, False, False
        try:
            while not held.done():
                await asyncio.wait({held}, timeout=_LEASE_S / 4)
                if held.done():
                    break
                async with asyncio.timeout(_STORE_TIMEOUT_S), self._database:
                    lost = not await self._host.renew_poll(ctx, target, token, _LEASE_S)
                if lost:  # another worker has it: never two readers
                    break
            if held.done():
                held.result()
                # One that ends at once, without an error, waits longer too.
                failed = loop.time() - started < _WORKED_S
        except asyncio.CancelledError:
            delay = 1.0
            raise
        except Exception as exc:
            failed = loop.time() - started < _WORKED_S
            not_before = getattr(exc, "not_before", None)
            if isinstance(not_before, datetime):
                wait = (not_before - datetime.now(timezone.utc)).total_seconds()
                delay = max(delay, min(wait, MAX_DEFER_S))
            logger.warning("A held connection of %s ended: %s", target, type(exc).__name__)
        finally:
            if not held.done():
                held.cancel()
                await asyncio.wait({held})
            if failed:
                delay = max(delay, min(interval * 2.0 ** min(failures, 20), _BACKOFF_MAX_S))
            try:
                async with asyncio.timeout(_STORE_TIMEOUT_S), self._database:
                    await self._host.finish_poll(ctx, target, token, delay, failed)
                self._look_sooner(str(ctx.tenant_id), loop.time() + delay)
            except Exception as exc:  # the claim ends by itself
                logger.warning("A connection could not be recorded: %s", type(exc).__name__)


class NetworkStreams:
    """The accounts of ``stream`` networks, through the host's one intake path."""

    def __init__(self, host) -> None:
        self._host = host

    def intervals(self) -> tuple[str, ...]:
        streamed = getattr(getattr(self._host, "_registry", None), "streamed", None)
        return () if streamed is None else tuple(streamed())

    async def organisation_active(self, ctx) -> bool:
        return await self._host.organisation_active(ctx)

    async def claim_polls(self, ctx, intervals, lease_s: float, limit: int):
        return await self._host.claim_polls(ctx, intervals, lease_s, limit)

    async def renew_poll(self, ctx, account_id, token, lease_s: float) -> bool:
        return await self._host._conversations.renew_poll(ctx, account_id, token, lease_s)

    async def finish_poll(self, ctx, account_id, token, delay_s: float, failed: bool) -> None:
        await self._host.finish_poll(ctx, account_id, token, delay_s, failed)

    async def run(self, ctx, account_id, database=None) -> None:
        host = self._host
        store = host._conversations
        held = nullcontext() if database is None else database

        async def cursor_now():
            found = await store.intake_cursor(ctx, account_id, _STREAM)
            return found, None if found is None else found.cursor

        async with held:
            account = await store.get_account(ctx, account_id)
            if host._guard(str(account.network)) != "stream":
                return
            if not await host._operational(ctx, account):
                return
            adapter = host._registry.network(str(account.network))
            _, cursor = await cursor_now()

        async def still_open() -> bool:
            async with held:
                return await host.organisation_active(ctx) and await host._operational(
                    ctx, await store.get_account(ctx, account_id))

        async def take(event) -> None:
            async with held:
                previous, last = await cursor_now()
                if not event.items and (event.cursor is None or event.cursor == last):
                    return
                now = await store.get_account(ctx, account_id)
                operational = await host._operational(ctx, now, delivery=True)
                await host._take(
                    ctx, now, adapter, tuple(event.items), operational,
                    polled=(last if event.cursor is None else event.cursor, previous),
                )

        idle = float(getattr(adapter, "STREAM_IDLE_S", 120.0))
        try:
            with connections_limited(held) if database is not None else nullcontext():
                events = adapter.open_stream(ctx, account_id, cursor)
                await pump(events, idle_s=idle, take=take, still_open=still_open)
        except CredentialsRefused as exc:
            async with held:
                await host.sign_in_needed(ctx, account, exc)


class ChannelStreams:
    """The chat connections of adapters that stream, through each connection's desk."""

    def __init__(self, store, desks, adapters) -> None:
        self._store = store
        self._desks = desks
        #: ``() -> option ids`` of the installed chat adapters that stream.
        self._adapters = adapters

    def intervals(self) -> tuple[str, ...]:
        return tuple(self._adapters())

    async def organisation_active(self, ctx) -> bool:
        return True  # the desk's own answer covers it, and closes the connection

    async def claim_polls(self, ctx, intervals, lease_s: float, limit: int):
        return await self._store.claim_streams(ctx, tuple(intervals), lease_s, limit)

    async def renew_poll(self, ctx, connection_id, token, lease_s: float) -> bool:
        return await self._store.renew_stream(ctx, connection_id, token, lease_s)

    async def finish_poll(self, ctx, connection_id, token, delay_s: float, failed: bool) -> None:
        await self._store.finish_stream(ctx, connection_id, token, delay_s, failed)

    async def run(self, ctx, connection_id, database=None) -> None:
        held = nullcontext() if database is None else database
        async with held:
            connection = await self._store.get_connection(ctx, connection_id)
            desk = await self._desks.for_connection(ctx, connection)
            if not await desk.may_send(ctx):
                return
            cursor = await self._store.stream_cursor(ctx, connection_id)
        adapter = desk._adapter(connection)

        async def still_open() -> bool:
            async with held:
                return await desk.may_send(ctx)

        async def take(event) -> None:
            async with held:
                if event.items:
                    await desk.take(ctx, tuple(event.items))
                if event.cursor is not None:
                    await self._store.save_stream_cursor(ctx, connection_id, event.cursor)

        idle = float(getattr(adapter, "STREAM_IDLE_S", 120.0))
        events = adapter.open_stream(ctx, connection, cursor)
        await pump(events, idle_s=idle, take=take, still_open=still_open)
