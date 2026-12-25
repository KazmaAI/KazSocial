"""Alert firings in Postgres."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, fields
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.observability.masking import mask_value
from kazsocial.modules.observability.ports import ALERT_CATALOGUE, AlertFiring, AlertPort

# The platform organisation the identity migrations make.
_PLATFORM = UUID("00000000-0000-7000-8000-000000000001")
_COLUMNS = "alert_id, fingerprint, fired_at, resolved_at, acknowledged_by, details"


def _firing(row) -> AlertFiring:
    details = row["details"]
    if isinstance(details, str):
        details = json.loads(details)
    return AlertFiring(row["alert_id"], row["fingerprint"], row["fired_at"], row["resolved_at"],
                       row["acknowledged_by"], details or {})


@dataclass(frozen=True, slots=True)
class TitledFiring(AlertFiring):
    """A firing with the catalogue's title, for a screen that has no words of its own."""

    title: object = None


def _titled(row) -> TitledFiring:
    found = _firing(row)
    definition = ALERT_CATALOGUE.get(found.alert_id)
    return TitledFiring(
        **{f.name: getattr(found, f.name) for f in fields(AlertFiring)},
        title=None if definition is None else definition.title,
    )


def _platform() -> Context:
    return Context(tenant_id=TenantId(_PLATFORM),
                   actor=Actor(ActorKind.SYSTEM, UUID(int=0)), trace_id="alerts")


class PostgresAlerts(Adapter, AlertPort):
    """``alert_firings``: one open row per alert and fingerprint.

    The install's own alerts are the platform organisation's rows.
    """

    option_id = "observability.alerts.postgres"

    async def _run(self, ctx: Context, permission: str, work):
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require(permission)
        return await self.config["database"].transaction(ctx, work)

    async def fire(
        self,
        ctx: Context,
        alert_id: str,
        *,
        fingerprint: str = "",
        details: Mapping[str, object] | None = None,
    ) -> AlertFiring:
        definition = ALERT_CATALOGUE.get(alert_id)
        if definition is None:
            raise RefusedBeforeEffect("There is no such alert. لا يوجد هذا التنبيه.", reason="alert_unknown")

        async def work(session):
            return await session.fetch_one(
                "insert into alert_firings (id, tenant_id, alert_id, severity, fingerprint, fired_at, "
                "last_seen_at, details) values (%s, %s, %s, %s, %s, now(), now(), %s::jsonb) "
                "on conflict (tenant_id, alert_id, fingerprint) where resolved_at is null "
                "do update set last_seen_at = now(), occurrences = alert_firings.occurrences + 1 "
                f"returning {_COLUMNS}",
                (new_id(), ctx.tenant_id, alert_id, definition.severity.value, fingerprint,
                 json.dumps(mask_value(dict(details or {})))),
            )

        return _firing(await self._run(ctx, "alert.manage", work))

    async def resolve(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        async def work(session):
            await session.execute(
                "update alert_firings set resolved_at = now() where tenant_id = %s and alert_id = %s "
                "and fingerprint = %s and resolved_at is null", (ctx.tenant_id, alert_id, fingerprint),
            )

        await self._run(ctx, "alert.manage", work)

    async def acknowledge(self, ctx: Context, alert_id: str, *, fingerprint: str = "") -> None:
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise RefusedBeforeEffect("A person acknowledges an alert. يُقرّ بالتنبيه شخص.",
                                      reason="alert_person")

        async def work(session):
            await session.execute(
                "update alert_firings set acknowledged_by = %s, acknowledged_at = now() "
                "where tenant_id = %s and alert_id = %s and fingerprint = %s and resolved_at is null "
                "and acknowledged_at is null", (ctx.actor.id, ctx.tenant_id, alert_id, fingerprint),
            )

        await self._run(ctx, "alert.manage", work)

    async def firing(self, ctx: Context) -> list[AlertFiring]:
        async def work(session):
            return await session.fetch_all(
                f"select {_COLUMNS} from alert_firings where tenant_id = %s and resolved_at is null "
                "order by fired_at, id", (ctx.tenant_id,),
            )

        return [_titled(row) for row in await self._run(ctx, "alert.view", work)]

    async def fire_platform(
        self, alert_id: str, *, fingerprint: str = "", details: Mapping[str, object] | None = None
    ) -> AlertFiring:
        return await self.fire(_platform(), alert_id, fingerprint=fingerprint, details=details)

    async def resolve_platform(self, alert_id: str, *, fingerprint: str = "") -> None:
        await self.resolve(_platform(), alert_id, fingerprint=fingerprint)
