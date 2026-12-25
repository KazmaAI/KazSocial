"""The events module's job: new events are offered to the notification rules."""

from __future__ import annotations

import json
from uuid import UUID

from kazsocial.kernel.jobs import Job, JobRun


async def _notify_events(ctx, run: JobRun) -> None:
    """A bounded batch of settled events, after the last one seen.

    An event younger than a minute waits, so one committed late is not passed
    over. The first run looks one hour back.
    """
    database, notifications = run.parts.get("database"), run.parts.get("notifications")
    if database is None or notifications is None:
        return

    async def read(session):
        return await session.fetch_all(
            "select id, seq, event_type, workspace_id, aggregate_type, aggregate_id, payload "
            "from domain_events where tenant_id = %s and seq > %s "
            "and occurred_at < now() - interval '1 minute' "
            "and (%s or occurred_at > now() - interval '1 hour') order by seq limit 100",
            (ctx.tenant_id, int(run.bookmark or 0), bool(run.bookmark)),
        )

    for row in await database.transaction(ctx, read):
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
        # A failure stops here, and this event is read again.
        await notifications.on_event(ctx, str(row["event_type"]), payload)
        run.bookmark = str(row["seq"])


def _is_id(value) -> bool:
    try:
        UUID(str(value))
    except ValueError:
        return False
    return True


JOBS: tuple[Job, ...] = (Job("notify.events", 30, _notify_events),)
