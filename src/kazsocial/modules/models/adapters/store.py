"""The tenant's model providers, routes, usage and budgets, in Postgres.

model_providers, model_routes, model_usage, model_budgets and
model_spend_reservations, through ``config["database"]``, under row security.
Every statement also names the tenant.

A route's fallbacks are rows of model_routes too: ``priority`` 0 is a route,
1 is a fallback that only its route's ``fallback_route_ids`` reaches.

A budget's spent money is the settled reservations of its period (UTC, the week
from Monday), and a held reservation counts until it is settled, expired or not.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, QuotaExceeded, RefusedBeforeEffect
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.ports import (
    BudgetAction,
    BudgetPeriod,
    BudgetStatus,
    ModelBudget,
    ModelBudgetId,
    ModelProviderConfig,
    ModelProviderId,
    ModelRole,
    ModelRoute,
    ModelRouteId,
    ModelStorePort,
    ModelTarget,
    ModelUsageRecord,
    ProviderKind,
    ReasoningLevel,
    Residency,
    RetryPolicy,
    SpendReservationId,
    TokenUsage,
    UsageGrouping,
    UsageTotal,
)
from kazsocial.modules.security.ports import SecretProvider, SecretRef, SecretRefId

#: A held reservation is marked to lapse after this; it still counts until settled.
_HELD_FOR = timedelta(hours=1)
_GROUPS = {
    UsageGrouping.ROLE: "coalesce(role, '')",
    UsageGrouping.MODEL: "model",
    UsageGrouping.PROVIDER: "coalesce(provider_id::text, '')",
    UsageGrouping.WORKSPACE: "coalesce(workspace_id::text, '')",
    UsageGrouping.DAY: "to_char(occurred_at at time zone 'UTC', 'YYYY-MM-DD')",
}
_PROVIDER_COLUMNS = (
    "id, option_id, name, kind, base_url, api_key_ref_id, region, residency, enabled, retry, "
    "requests_per_minute, extra"
)
_BUDGET_COLUMNS = (
    "id, workspace_id, role, period, limit_micros, warn_at_percent, currency, on_exhaust"
)


def _refuse(english: str, arabic: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{english} {arabic}", reason=reason)


def _period_start(period: BudgetPeriod, now: datetime) -> datetime:
    day = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if period is BudgetPeriod.WEEK:
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if period is BudgetPeriod.MONTH else day


def _provider(row) -> ModelProviderConfig:
    ref = row["api_key_ref_id"]
    return ModelProviderConfig(
        id=ModelProviderId(row["id"]), option_id=row["option_id"], name=row["name"],
        kind=ProviderKind(row["kind"]), base_url=row["base_url"],
        secret_ref=SecretRef(SecretRefId(ref)) if ref else None, region=row["region"],
        residency=Residency(row["residency"]), enabled=bool(row["enabled"]),
        retry=RetryPolicy(**(row["retry"] or {})),
        requests_per_minute=row["requests_per_minute"], extra=dict(row["extra"] or {}),
    )


def _budget(row) -> ModelBudget:
    workspace = row["workspace_id"]
    return ModelBudget(
        id=ModelBudgetId(row["id"]), period=BudgetPeriod(row["period"]),
        limit_micros=int(row["limit_micros"]), currency=row["currency"],
        action=BudgetAction(row["on_exhaust"]), warn_at_percent=int(row["warn_at_percent"]),
        workspace_id=WorkspaceId(workspace) if workspace else None,
        role=ModelRole(row["role"]) if row["role"] else None,
    )


def _covers(budget: ModelBudget, workspace_id: object, role: ModelRole | None) -> bool:
    return (budget.workspace_id in (None, workspace_id)) and (budget.role in (None, role))


async def _spent(session, ctx: Context, budget: ModelBudget, since: datetime) -> tuple[int, int]:
    """Spent and held in this period, over what the budget covers."""
    role = budget.role.value if budget.role else None
    row = await session.fetch_one(
        "select coalesce(sum(case when status = 'settled' then settled_micros else 0 end), 0) as spent, "
        "coalesce(sum(case when status = 'held' then micros else 0 end), 0) as reserved "
        "from model_spend_reservations where tenant_id = %s and created_at >= %s "
        "and (%s::uuid is null or workspace_id = %s::uuid) "
        "and (%s::text is null or role = %s::text)",
        (ctx.tenant_id, since, budget.workspace_id, budget.workspace_id, role, role),
    )
    return (int(row["spent"]), int(row["reserved"])) if row else (0, 0)


async def _event(session, ctx: Context, event_type: str, aggregate: str, key: str,
                 payload: dict) -> None:
    await session.execute(
        "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb)",
        (ctx.tenant_id, new_id(), event_type, aggregate, key, json.dumps(payload)),
    )


async def _expect(session, ctx: Context, table: str, row_id, version: datetime | None) -> None:
    """Refuse a change made from an older copy. No version: the command line's own write."""
    if version is None:
        return
    found = await session.fetch_value(
        f"select updated_at from {table} where tenant_id = %s and id = %s for update",
        (ctx.tenant_id, row_id),
    )
    if found != version:
        raise _refuse("It changed since you read it. Read it again.",
                      "تغيّر بعد أن قرأته. أعد قراءته.", "version")


async def _audit(session, ctx: Context, action: str, target: str, row_id) -> None:
    """One line of the audit log in the change's own transaction: what and which, no words."""
    await session.execute(
        "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, '{}'::jsonb, %s)",
        (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, ctx.workspace_id, action, target,
         str(row_id), ctx.trace_id),
    )


async def _lock_routes(session, ctx: Context) -> None:
    await session.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"model_routes:{ctx.tenant_id}",),
    )


class PostgresModelStore(Adapter, ModelStorePort):
    """Model settings and usage in Postgres, through ``config["database"]``."""

    option_id = "model.store.postgres"

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The model store needs a database. متجر النماذج يحتاج قاعدة بيانات.")
        return database

    async def _run(self, ctx: Context, work):
        return await self._database().transaction(ctx, work)

    async def versions(self, ctx: Context) -> dict[UUID, datetime]:
        """``id -> updated_at`` of every provider, route and budget, to name in a change."""
        async def work(session):
            return await session.fetch_all(
                "select id, updated_at from model_providers where tenant_id = %s union all "
                "select id, updated_at from model_routes where tenant_id = %s and priority = 0 "
                "union all select id, updated_at from model_budgets where tenant_id = %s",
                (ctx.tenant_id,) * 3,
            )

        return {row["id"]: row["updated_at"] for row in await self._run(ctx, work)}

    # -- providers -----------------------------------------------------------

    async def providers(self, ctx: Context) -> tuple[ModelProviderConfig, ...]:
        async def work(session):
            return await session.fetch_all(
                f"select {_PROVIDER_COLUMNS} from model_providers where tenant_id = %s "
                "order by created_at, id", (ctx.tenant_id,),
            )

        return tuple(_provider(row) for row in await self._run(ctx, work))

    async def save_provider(
        self, ctx: Context, provider: ModelProviderConfig, version: datetime | None = None,
    ) -> ModelProviderId:
        if not provider.option_id.startswith("model.provider."):
            raise _refuse("That is not a model provider.", "هذا ليس مزوّد نماذج.", "provider_option")
        if provider.base_url:
            # A key in the address would be a secret outside the vault.
            try:
                parts = urlsplit(provider.base_url)
                _ = parts.port
            except ValueError:
                parts = None
            if (parts is None or parts.scheme not in {"http", "https"} or not parts.hostname
                    or parts.username or parts.password or parts.query or parts.fragment):
                raise _refuse("The model's address is not valid.", "عنوان النموذج غير صحيح.",
                              "provider_address")
        ref = provider.secret_ref
        if ref is not None and (ref.provider is not SecretProvider.BUILTIN or ref.version is not None):
            raise _refuse("Only a built-in vault reference can be stored.",
                          "لا يُحفظ إلا مرجع الخزنة المدمجة.", "secret_ref")

        async def work(session):
            await _expect(session, ctx, "model_providers", provider.id, version)
            await _audit(session, ctx, "model.provider.saved", "model_provider", provider.id)
            await session.execute(
                "insert into model_providers (id, tenant_id, option_id, name, kind, base_url, "
                "api_key_ref_id, region, residency, enabled, retry, requests_per_minute, extra) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::jsonb) "
                "on conflict (id) do update set option_id = excluded.option_id, "
                "name = excluded.name, kind = excluded.kind, base_url = excluded.base_url, "
                "api_key_ref_id = excluded.api_key_ref_id, region = excluded.region, "
                "residency = excluded.residency, enabled = excluded.enabled, "
                "retry = excluded.retry, requests_per_minute = excluded.requests_per_minute, "
                "extra = excluded.extra where model_providers.tenant_id = excluded.tenant_id",
                (provider.id, ctx.tenant_id, provider.option_id, provider.name, provider.kind.value,
                 provider.base_url, ref.id if ref else None, provider.region,
                 provider.residency.value, provider.enabled, json.dumps(asdict(provider.retry)),
                 provider.requests_per_minute, json.dumps(dict(provider.extra))),
            )

        await self._run(ctx, work)
        return provider.id

    async def remove_provider(
        self, ctx: Context, provider_id: ModelProviderId, version: datetime | None = None, *,
        confirm: bool = False,
    ) -> tuple[str, ...]:
        """Take a provider out of every route, then remove it; the jobs left with no model.

        A job it alone answers is named and refused unless *confirm*, then its route goes too.
        """
        async def work(session):
            await _lock_routes(session, ctx)
            await _expect(session, ctx, "model_providers", provider_id, version)
            used = await session.fetch_value(
                "select count(*) as count from model_routes where tenant_id = %s and provider_id = %s",
                (ctx.tenant_id, provider_id),
            )
            changed, stops = [], []
            if used:
                rows = await session.fetch_all(
                    "select id, role, provider_id, model, fallback_route_ids, priority from model_routes "
                    "where tenant_id = %s", (ctx.tenant_id,),
                )
                backups = {row["id"]: row for row in rows if row["priority"] == 1}
                for row in (r for r in rows if r["priority"] == 0):
                    spare = [backups[i] for i in row["fallback_route_ids"] or () if i in backups]
                    left = [b for b in spare if b["provider_id"] != provider_id]
                    if row["provider_id"] != provider_id and len(left) == len(spare):
                        continue
                    if row["provider_id"] == provider_id and not left:
                        stops.append(str(row["role"]))
                        changed.append((row, None, spare))
                        continue
                    head = row if row["provider_id"] != provider_id else left.pop(0)
                    changed.append((row, (head["provider_id"], head["model"], [b["id"] for b in left]),
                                    [b for b in spare if b not in left]))
                if not confirm:
                    named = ", ".join(sorted(stops)) or "-"
                    raise _refuse(f"It is in use. Removing it stops these jobs: {named}.",
                                  f"المزوّد مستخدم. حذفه يوقف هذه المهام: {named}.", "provider_in_use")
                gone: list = []
                for row, kept, dropped in changed:
                    gone += [b["id"] for b in dropped]
                    if kept is None:
                        gone.append(row["id"])
                        continue
                    await session.execute(
                        "update model_routes set provider_id = %s, model = %s, "
                        "fallback_route_ids = %s::uuid[] where tenant_id = %s and id = %s",
                        (kept[0], kept[1], kept[2], ctx.tenant_id, row["id"]),
                    )
                if gone:
                    await session.execute(
                        "delete from model_routes where tenant_id = %s and id = any(%s::uuid[])",
                        (ctx.tenant_id, gone),
                    )
            await session.execute(
                "delete from model_providers where tenant_id = %s and id = %s",
                (ctx.tenant_id, provider_id),
            )
            await _audit(session, ctx, "model.provider.removed", "model_provider", provider_id)
            return tuple(sorted(stops))

        return await self._run(ctx, work)

    # -- routes ----------------------------------------------------------------

    async def routes(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ModelRoute, ...]:
        async def work(session):
            found = await session.fetch_all(
                "select id, workspace_id, role, provider_id, model, fallback_route_ids, max_tokens, "
                "temperature, reasoning from model_routes where tenant_id = %s and priority = 0 "
                "and enabled and workspace_id is not distinct from %s::uuid order by created_at, id",
                (ctx.tenant_id, workspace_id),
            )
            wanted = [item for row in found for item in row["fallback_route_ids"] or ()]
            others = await session.fetch_all(
                "select id, provider_id, model from model_routes where tenant_id = %s "
                "and priority = 1 and enabled and id = any(%s::uuid[])", (ctx.tenant_id, wanted),
            ) if wanted else []
            return found, {row["id"]: row for row in others}

        found, others = await self._run(ctx, work)
        return tuple(
            ModelRoute(
                id=ModelRouteId(row["id"]), role=ModelRole(row["role"]),
                primary=ModelTarget(ModelProviderId(row["provider_id"]), row["model"]),
                fallbacks=tuple(
                    ModelTarget(ModelProviderId(others[i]["provider_id"]), others[i]["model"])
                    for i in row["fallback_route_ids"] or () if i in others
                ),
                workspace_id=WorkspaceId(row["workspace_id"]) if row["workspace_id"] else None,
                reasoning=ReasoningLevel(row["reasoning"] or "off"),
                temperature=None if row["temperature"] is None else float(row["temperature"]),
                max_output_tokens=row["max_tokens"],
            )
            for row in found
        )

    async def save_route(
        self, ctx: Context, route: ModelRoute, version: datetime | None = None,
    ) -> ModelRouteId:
        if not route.notify_on_fallback:
            raise _refuse("Switching the fallback notice off cannot be stored yet.",
                          "لا يمكن بعد حفظ إيقاف التنبيه عند استخدام البديل.", "route_notice")
        if not all(target.model for target in (route.primary, *route.fallbacks)):
            raise _refuse("Every target needs a model.", "كل هدف يحتاج إلى نموذج.", "route_model")

        async def work(session):
            await _lock_routes(session, ctx)
            await _expect(session, ctx, "model_routes", route.id, version)
            await _audit(session, ctx, "model.route.saved", "model_route", route.id)
            other = await session.fetch_one(
                "select id from model_routes where tenant_id = %s and priority = 0 and role = %s "
                "and workspace_id is not distinct from %s::uuid and id <> %s limit 1",
                (ctx.tenant_id, route.role.value, route.workspace_id, route.id),
            )
            if other is not None:
                raise _refuse("This role already has a route.", "لهذا الدور مسار بالفعل.",
                              "route_exists")
            old = await session.fetch_one(
                "select fallback_route_ids from model_routes where tenant_id = %s and id = %s "
                "and priority = 0 for update", (ctx.tenant_id, route.id),
            )
            ids: list[UUID] = []
            for target in route.fallbacks:
                ids.append(new_id())
                await session.execute(
                    "insert into model_routes (id, tenant_id, workspace_id, role, provider_id, "
                    "model, priority) values (%s, %s, %s, %s, %s, %s, 1)",
                    (ids[-1], ctx.tenant_id, route.workspace_id, route.role.value,
                     target.provider_id, target.model),
                )
            await session.execute(
                "insert into model_routes (id, tenant_id, workspace_id, role, provider_id, model, "
                "fallback_route_ids, priority, max_tokens, temperature, reasoning) "
                "values (%s, %s, %s, %s, %s, %s, %s::uuid[], 0, %s, %s, %s) "
                "on conflict (id) do update set workspace_id = excluded.workspace_id, "
                "role = excluded.role, provider_id = excluded.provider_id, model = excluded.model, "
                "fallback_route_ids = excluded.fallback_route_ids, max_tokens = excluded.max_tokens, "
                "temperature = excluded.temperature, reasoning = excluded.reasoning, enabled = true "
                "where model_routes.tenant_id = excluded.tenant_id and model_routes.priority = 0",
                (route.id, ctx.tenant_id, route.workspace_id, route.role.value,
                 route.primary.provider_id, route.primary.model, ids, route.max_output_tokens,
                 route.temperature, route.reasoning.value),
            )
            if old and old["fallback_route_ids"]:
                await session.execute(
                    "delete from model_routes where tenant_id = %s and priority = 1 "
                    "and id = any(%s::uuid[])", (ctx.tenant_id, list(old["fallback_route_ids"])),
                )

        await self._run(ctx, work)
        return route.id

    async def remove_route(
        self, ctx: Context, route_id: ModelRouteId, version: datetime | None = None,
    ) -> None:
        async def work(session):
            await _lock_routes(session, ctx)
            await _expect(session, ctx, "model_routes", route_id, version)
            old = await session.fetch_one(
                "select fallback_route_ids from model_routes where tenant_id = %s and id = %s "
                "and priority = 0 for update", (ctx.tenant_id, route_id),
            )
            if old is None:
                return
            await _audit(session, ctx, "model.route.removed", "model_route", route_id)
            await session.execute(
                "delete from model_routes where tenant_id = %s and (id = %s or (priority = 1 "
                "and id = any(%s::uuid[])))",
                (ctx.tenant_id, route_id, list(old["fallback_route_ids"] or ())),
            )

        await self._run(ctx, work)

    # -- usage -----------------------------------------------------------------

    async def record_usage(self, ctx: Context, record: ModelUsageRecord) -> None:
        used = record.usage
        # The record names no outcome. Money with no token counted is a lost answer.
        outcome = "fallback" if record.fallback_from else "ok"
        if record.cost_micros != 0 and not (used.input_tokens or used.output_tokens):
            outcome = "error"
        fallback = None if record.fallback_from is None else json.dumps({
            "provider_id": str(record.fallback_from.provider_id), "model": record.fallback_from.model,
        })

        async def work(session):
            await session.execute(
                "insert into model_usage (id, tenant_id, workspace_id, provider_id, agent_run_id, "
                "model, role, fallback_from, input_tokens, output_tokens, cached_tokens, "
                "reasoning_tokens, cost_micros, currency, latency_ms, outcome, occurred_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, ctx.workspace_id, record.provider_id, record.run_id,
                 record.model, record.role.value if record.role else None, fallback,
                 used.input_tokens, used.output_tokens, used.cached_input_tokens,
                 used.reasoning_tokens, record.cost_micros, record.currency, record.latency_ms,
                 outcome, record.at),
            )

        await self._run(ctx, work)

    async def usage_totals(
        self, ctx: Context, start: datetime, end: datetime, group_by: UsageGrouping
    ) -> tuple[UsageTotal, ...]:
        key = _GROUPS[group_by]

        async def work(session):
            return await session.fetch_all(
                f"select {key} as key, currency, count(*) as calls, "
                "sum(input_tokens) as input_tokens, sum(output_tokens) as output_tokens, "
                "sum(cached_tokens) as cached_tokens, sum(reasoning_tokens) as reasoning_tokens, "
                "coalesce(sum(cost_micros), 0) as cost_micros, "
                "count(*) filter (where cost_micros is null) as unknown_calls from model_usage "
                "where tenant_id = %s and occurred_at >= %s and occurred_at < %s "
                "group by 1, 2 order by 1, 2", (ctx.tenant_id, start, end),
            )

        return tuple(
            UsageTotal(
                key=str(row["key"]), calls=int(row["calls"]), currency=row["currency"],
                cost_micros=int(row["cost_micros"]), unknown_calls=int(row["unknown_calls"]),
                usage=TokenUsage(
                    input_tokens=int(row["input_tokens"]), output_tokens=int(row["output_tokens"]),
                    cached_input_tokens=int(row["cached_tokens"]),
                    reasoning_tokens=int(row["reasoning_tokens"]),
                ),
            )
            for row in await self._run(ctx, work)
        )

    # -- budgets ---------------------------------------------------------------

    async def budgets(self, ctx: Context) -> tuple[ModelBudget, ...]:
        async def work(session):
            return await session.fetch_all(
                f"select {_BUDGET_COLUMNS} from model_budgets where tenant_id = %s "
                "order by created_at, id", (ctx.tenant_id,),
            )

        return tuple(_budget(row) for row in await self._run(ctx, work))

    async def save_budget(
        self, ctx: Context, budget: ModelBudget, version: datetime | None = None,
    ) -> ModelBudgetId:
        if budget.limit_micros < 0 or not 0 <= budget.warn_at_percent <= 100:
            raise _refuse("The budget's limit is not valid.", "حد الميزانية غير صحيح.", "budget_limit")
        scope = "role" if budget.role else "workspace" if budget.workspace_id else "tenant"

        async def work(session):
            await _expect(session, ctx, "model_budgets", budget.id, version)
            await _audit(session, ctx, "model.budget.saved", "model_budget", budget.id)
            await session.execute(
                "insert into model_budgets (id, tenant_id, workspace_id, scope, period, "
                "limit_micros, warn_at_percent, currency, on_exhaust, role) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set workspace_id = excluded.workspace_id, "
                "scope = excluded.scope, period = excluded.period, "
                "limit_micros = excluded.limit_micros, warn_at_percent = excluded.warn_at_percent, "
                "currency = excluded.currency, on_exhaust = excluded.on_exhaust, "
                "role = excluded.role where model_budgets.tenant_id = excluded.tenant_id",
                (budget.id, ctx.tenant_id, budget.workspace_id, scope, budget.period.value,
                 budget.limit_micros, budget.warn_at_percent, budget.currency, budget.action.value,
                 budget.role.value if budget.role else None),
            )

        await self._run(ctx, work)
        return budget.id

    async def remove_budget(
        self, ctx: Context, budget_id: ModelBudgetId, version: datetime | None = None,
    ) -> None:
        async def work(session):
            await _expect(session, ctx, "model_budgets", budget_id, version)
            await session.execute(
                "delete from model_budgets where tenant_id = %s and id = %s", (ctx.tenant_id, budget_id),
            )
            await _audit(session, ctx, "model.budget.removed", "model_budget", budget_id)

        await self._run(ctx, work)

    async def budget_status(self, ctx: Context, budget_id: ModelBudgetId) -> BudgetStatus:
        async def work(session):
            row = await session.fetch_one(
                f"select {_BUDGET_COLUMNS} from model_budgets where tenant_id = %s and id = %s",
                (ctx.tenant_id, budget_id),
            )
            if row is None:
                raise _refuse("There is no such budget.", "لا توجد هذه الميزانية.", "budget_unknown")
            budget = _budget(row)
            since = _period_start(budget.period, datetime.now(timezone.utc))
            spent, reserved = await _spent(session, ctx, budget, since)
            return BudgetStatus(budget, spent, reserved, since)

        return await self._run(ctx, work)

    async def reserve_spend(self, ctx: Context, role: ModelRole | None, micros: int) -> SpendReservationId:
        if micros < 0:
            raise _refuse("The amount is not valid.", "المبلغ غير صحيح.", "budget_amount")
        reservation = SpendReservationId(new_id())
        now = datetime.now(timezone.utc)

        async def work(session):
            # One lock per organisation: two calls cannot both take the last of a budget.
            await session.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"model_budgets:{ctx.tenant_id}",),
            )
            rows = await session.fetch_all(
                f"select {_BUDGET_COLUMNS} from model_budgets where tenant_id = %s",
                (ctx.tenant_id,),
            )
            over: list[BudgetAction] = []
            warned: list[tuple[ModelBudget, datetime]] = []
            held_against = []
            for budget in (_budget(row) for row in rows):
                if not _covers(budget, ctx.workspace_id, role):
                    continue
                held_against.append(budget.id)
                since = _period_start(budget.period, now)
                before = sum(await _spent(session, ctx, budget, since))
                line = budget.limit_micros * budget.warn_at_percent
                if before * 100 < line <= (before + micros) * 100:
                    warned.append((budget, since))
                if before + micros > budget.limit_micros and budget.action is not BudgetAction.WARN:
                    over.append(budget.action)
            if over:
                kind = "stop" if BudgetAction.STOP in over else "fallback_cheaper"
                raise QuotaExceeded(
                    "The model budget is used up. استُنفدت ميزانية النموذج.",
                    quota=f"model_budget.{kind}",
                )
            for budget, since in warned:
                await _event(session, ctx, "model.budget_near_limit", "model_budget", str(budget.id),
                             {"period_start": since.isoformat(), "limit_micros": budget.limit_micros,
                              "currency": budget.currency})
            await session.execute(
                "insert into model_spend_reservations (id, tenant_id, workspace_id, role, micros, "
                "budget_ids, expires_at) values (%s, %s, %s, %s, %s, %s::uuid[], %s)",
                (reservation, ctx.tenant_id, ctx.workspace_id, role.value if role else None, micros,
                 held_against, now + _HELD_FOR),
            )

        await self._run(ctx, work)
        return reservation

    async def settle_spend(self, ctx: Context, reservation_id: SpendReservationId, micros: int) -> None:
        async def work(session):
            await session.execute(
                "update model_spend_reservations set status = 'settled', settled_micros = %s, "
                "settled_at = now() where tenant_id = %s and id = %s and status = 'held'",
                (max(micros, 0), ctx.tenant_id, reservation_id),
            )

        await self._run(ctx, work)

    # -- events ----------------------------------------------------------------

    async def write_event(self, ctx: Context, event_type: str, aggregate_type: str,
                          aggregate_id: str, payload: dict) -> None:
        """One event of the organisation, in the outbox."""
        async def work(session):
            await _event(session, ctx, event_type, aggregate_type, aggregate_id, payload)

        await self._run(ctx, work)
