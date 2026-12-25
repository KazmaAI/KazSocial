"""Asks the platforms that tell what was deleted only when asked.

What one says goes the way a deletion by webhook goes: an event, written in one
transaction with the mark. A read that fails is never a deletion and moves no
mark. A network whose ``deletions`` is not wired is not asked, and neither is an
account that is closed or cannot be used.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import CredentialsRefused, NotWired
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    DeletionKind, EventEffect, IntakeCursor, IntakeReceive, NetworkDeletion, PlatformEvent,
)

logger = logging.getLogger(__name__)

STREAM = "deletions"
#: One account's read, and one organisation's turn: inside the job step's time.
_READ_S = 15.0
_TURN_S = 40.0
#: Events in one transaction. The mark moves with the last.
_AT_ONCE = 200
#: Read again this far back: a platform may list a deletion a little late.
_OVERLAP = timedelta(minutes=5)


def _event(item: NetworkDeletion) -> PlatformEvent:
    if item.kind is DeletionKind.PERSON:
        return PlatformEvent(
            effect=EventEffect.DELETES_PERSON, external_id="", occurred_at=item.deleted_at,
            external_user_id=item.external_id)
    return PlatformEvent(
        effect=EventEffect.DELETES, external_id=item.external_id, occurred_at=item.deleted_at)


async def ask_deletions(
    ctx: Context, store, adapter_of: Callable[[str], object | None], *,
    usable: Callable[[object], Awaitable[bool]],
    refused: Callable[[object, CredentialsRefused], Awaitable[None]],
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    after: str = "",
) -> str:
    """Ask each account after *after*, for as long as the turn lasts.

    The id of the last one asked when the turn ran out, or "" when all were.
    """
    accounts = sorted(await store.accounts(ctx, None, None), key=lambda item: str(item.id))
    ends = time.monotonic() + _TURN_S
    done = ""
    for account in accounts:
        if str(account.id) <= after:
            continue
        if time.monotonic() >= ends:
            return done
        done = str(account.id)
        try:
            await _ask_one(ctx, store, adapter_of, account, usable, refused, clock)
        except Exception as exc:  # one account never costs the others
            logger.warning("Deletions were not read for an account: %s", type(exc).__name__)
    return ""


async def _ask_one(ctx, store, adapter_of, account, usable, refused, clock) -> None:
    if account.closed or not await usable(account):
        return
    adapter = adapter_of(str(account.network))
    if adapter is None:
        return
    mark = await store.intake_cursor(ctx, account.id, STREAM)
    since = account.connected_at
    if mark is not None and mark.cursor:
        since = datetime.fromisoformat(mark.cursor)
    started = clock()
    try:
        told = await asyncio.wait_for(adapter.deletions(ctx, account.id, since), _READ_S)
    except NotWired:
        return
    except CredentialsRefused as exc:
        await refused(account, exc)
        return
    # An answer that is not what the port says was not read whole.
    events = tuple(_event(item) for item in told if item.external_id)
    identity = new_id() if mark is None else mark.id

    async def keep(part: tuple, until: datetime) -> None:
        await store.advance_intake(ctx, IntakeCursor(
            id=identity, account_id=account.id, stream=STREAM, receive_via=IntakeReceive.POLLING,
            cursor=until.isoformat(), last_polled_at=started,
        ), (), events=part)

    while len(events) > _AT_ONCE:
        await keep(events[:_AT_ONCE], since)
        events = events[_AT_ONCE:]
    await keep(events, max(since, started - _OVERLAP))
