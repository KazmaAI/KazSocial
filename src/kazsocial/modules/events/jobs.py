"""The events module's job: new events are offered to the notification rules.

An event's number is given when it is written, not when it is committed, so a
lower one may show up later. The bookmark therefore keeps a floor, below which
everything is settled, and the numbers already seen above it. The floor passes a
number only once the event is an hour old.
"""

from __future__ import annotations

import json
import logging
from uuid import UUID

from kazsocial.kernel.errors import KillSwitchEngaged
from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.storage.ports import CouldNotTell, StorageUnavailable

logger = logging.getLogger(__name__)

#: Tries before an event whose notice always fails is set aside.
_TRIES = 5
_BATCH = 100


async def _notify_events(ctx, run: JobRun) -> None:
    """A bounded batch of events not seen yet. The first run looks one hour back."""
    database, notifications = run.parts.get("database"), run.parts.get("notifications")
    if database is None or notifications is None:
        return
    state = json.loads(run.bookmark or "{}")
    low, seen = state.get("low", 0), set(state.get("seen", ()))
    tries: dict[str, int] = dict(state.get("tries", {}))

    async def read(session):
        settled = await session.fetch_value(
            "select coalesce(max(seq), 0) from domain_events where tenant_id = %s "
            "and created_at < now() - interval '1 hour'",
            (ctx.tenant_id,),
        )
        return settled, await session.fetch_all(
            "select id, seq, event_type, workspace_id, aggregate_type, aggregate_id, payload "
            "from domain_events where tenant_id = %s and seq > %s "
            "and not (seq = any(%s::bigint[])) "
            "and (%s or created_at > now() - interval '1 hour') order by seq limit %s",
            (ctx.tenant_id, low, sorted(seen), bool(run.bookmark), _BATCH),
        )

    settled, rows = await database.transaction(ctx, read)

    def keep() -> None:
        run.bookmark = json.dumps({"low": low, "seen": sorted(seen), "tries": tries})

    failed: list[int] = []
    for row in rows:
        seq, name = row["seq"], str(row["seq"])
        # Counted and kept before the call, so a step cut off while it hangs counts too.
        tries[name] = tries.get(name, 0) + 1
        keep()
        try:
            await notifications.on_event(ctx, str(row["event_type"]), _payload(row))
        except (CouldNotTell, StorageUnavailable, KillSwitchEngaged):
            # Not this event's fault: it is not counted.
            tries[name] -= 1
            keep()
            raise
        except Exception as exc:
            if tries[name] < _TRIES:
                failed.append(seq)
                continue
            logger.warning(
                "A notice was set aside after %s tries: event %s (%s), %s.",
                _TRIES, row["id"], row["event_type"], type(exc).__name__,
            )
        seen.add(seq)
        del tries[name]
        keep()

    # The floor never passes an event that still waits or was not read yet.
    limit = settled
    if failed:
        limit = min(limit, min(failed) - 1)
    if len(rows) == _BATCH:
        limit = min(limit, rows[-1]["seq"])
    low = max(low, limit)
    seen = {seq for seq in seen if seq > low}
    keep()


def _payload(row) -> dict:
    payload = row["payload"]
    payload = dict(json.loads(payload) if isinstance(payload, str) else payload or {})
    payload["event_id"] = str(row["id"])
    if row["workspace_id"] is not None:
        payload["workspace_id"] = str(row["workspace_id"])
    if row["aggregate_type"] == "approval_request":
        payload.setdefault("request_id", str(row["aggregate_id"]))
    for name in ("account_id", "request_id"):
        if payload.get(name) and not _is_id(payload[name]):
            del payload[name]
    return payload


def _is_id(value) -> bool:
    try:
        UUID(str(value))
    except ValueError:
        return False
    return True


JOBS: tuple[Job, ...] = (Job("notify.events", 30, _notify_events),)
