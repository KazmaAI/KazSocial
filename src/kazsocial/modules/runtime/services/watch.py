"""What this installation asks itself: the health checks, the alert checks and who is told.

Other modules' data is asked of their SQL functions. ``parts`` is what the composition built.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Context
from kazsocial.modules.channels.ports import NotificationMessage, Urgency
from kazsocial.modules.observability.ports import HealthState, Severity
from kazsocial.modules.runtime.services.alerting import AlertWatch

_LOG = logging.getLogger("kazsocial.watch")
#: Older than this, a waiting message or a late job is worth saying.
_LATE = timedelta(minutes=15)
_CLOCK_S = 30.0


async def _value(database, ctx: Context, sql: str, *params):
    async def work(session):
        return await session.fetch_value(sql, params)

    return await database.transaction(ctx, work)


def _late() -> datetime:
    return datetime.now(timezone.utc) - _LATE


async def _waiting(database, ctx) -> int:
    return await _value(database, ctx, "select kazsocial_waiting_messages(%s, %s)", ctx.tenant_id, _late())


async def _signed_out(database, ctx) -> int:
    return await _value(database, ctx, "select count(*) from kazsocial_accounts_needing_sign_in(%s) as a",
                        ctx.tenant_id)


async def _outbox(database, ctx) -> int:
    return await _value(database, ctx, "select kazsocial_stuck_outbox(%s, %s)", ctx.tenant_id, _late())


async def _stalled(database, ctx) -> int:
    return await _value(database, ctx, "select count(*) from runtime_jobs where tenant_id = %s "
                        "and next_at < %s and (leased_until is null or leased_until < now())",
                        ctx.tenant_id, _late())


def health_checks(ctx: Context, parts: Mapping[str, object]) -> dict:
    """``name -> check`` for :class:`HealthService`; a check whose part is missing is left out.

    ``migrator`` has ``pending()``, ``vault`` has ``health()``.
    """
    database, migrator, vault = (parts.get(k) for k in ("database", "migrator", "vault"))
    checks: dict = {}

    def add(name: str, ask, wrong=HealthState.DEGRADED) -> None:
        async def check() -> HealthState:
            return wrong if await ask() else HealthState.OK

        checks[name] = check

    if database is not None:
        async def down():
            return not await _value(database, ctx, "select 1")

        async def adrift():
            there = await _value(database, ctx, "select extract(epoch from clock_timestamp())")
            return abs(float(there) - time.time()) > _CLOCK_S

        add("database", down, HealthState.FAILING)
        add("clock", adrift)
        add("worker", lambda: _stalled(database, ctx), HealthState.FAILING)
        add("jobs", lambda: _value(
            database, ctx, "select count(*) from runtime_jobs where tenant_id = %s and failures >= 3",
            ctx.tenant_id))
        add("connections", lambda: _signed_out(database, ctx))
        add("outbox", lambda: _outbox(database, ctx))
    if migrator is not None:
        add("migrations", migrator.pending, HealthState.FAILING)
    if vault is not None:
        async def shut():
            return not await vault.health()

        add("vault", shut, HealthState.FAILING)
    return checks


def alert_checks(parts: Mapping[str, object]) -> list[tuple]:
    """``(alert_ids, check)`` for :class:`AlertWatch`, for one organisation."""
    database = parts["database"]
    checks: list[tuple] = []

    def add(alert_id: str, ask) -> None:
        async def check(ctx):
            return [(alert_id, "")] if await ask(ctx) else []

        checks.append(((alert_id,), check))

    add("network.token_failed", lambda ctx: _signed_out(database, ctx))
    add("conversations.messages_waiting", lambda ctx: _waiting(database, ctx))
    add("effects.unknown_outcomes", lambda ctx: _value(
        database, ctx, "select kazsocial_unknown_effects(%s)", ctx.tenant_id))
    add("outbox.backlog", lambda ctx: _outbox(database, ctx))
    add("jobs.no_worker", lambda ctx: _stalled(database, ctx))
    audit, store = parts.get("audit"), parts.get("model_store")
    if audit is not None:
        async def broken(ctx):
            return (await audit.verify_chain(ctx)).broken_at is not None

        add("audit.chain_broken", broken)
    if store is not None:
        async def limits(ctx):
            found = []
            for budget in await store.budgets(ctx):
                status = await store.budget_status(ctx, budget.id)
                used = status.spent_micros + status.reserved_micros
                if used >= budget.limit_micros:
                    found.append(("model.budget_exhausted", str(budget.id)))
                elif used * 100 >= budget.limit_micros * budget.warn_at_percent:
                    found.append(("metering.quota_near_limit", str(budget.id)))
            return found

        checks.append((("model.budget_exhausted", "metering.quota_near_limit"), limits))
    return checks


def teller(parts: Mapping[str, object]):
    """Tells the members who manage alerts, in both languages, and the operator through the log."""
    database, notifications = parts["database"], parts.get("notifications")

    async def tell(ctx: Context, definition, firing, over: bool) -> None:
        _LOG.warning("Alert %s %s", definition.id, "is over" if over else "began")
        if notifications is None:
            return

        async def work(session):
            return await session.fetch_all(
                "select m as id from kazsocial_members_who_may(%s, %s) as m",
                (ctx.tenant_id, "alert.manage"),
            )

        title, body = definition.title, definition.advice
        if over:
            title_en, title_ar = f"Over: {title.en}", f"انتهى: {title.ar}"
        else:
            title_en, title_ar = title.en, title.ar
        message = NotificationMessage(
            title=f"{title_en} | {title_ar}", body=f"{body.en}\n{body.ar}",
            urgency=Urgency.CRITICAL if definition.severity is Severity.CRITICAL and not over
            else Urgency.NORMAL,
            event_type=f"alert.{definition.id}",
            data={"dedupe_key": f"alert:{definition.id}:{firing.fingerprint}:"
                                f"{firing.fired_at.isoformat()}:{int(over)}"},
        )
        for row in await database.transaction(ctx, work):
            await notifications.notify(ctx, row["id"], message)

    return tell


async def watch(ctx: Context, parts: Mapping[str, object]) -> None:
    """One round of alerts for one organisation."""
    await AlertWatch(parts["alerts"], alert_checks(parts), teller(parts)).round(ctx)
