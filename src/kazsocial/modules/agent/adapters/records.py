"""Agent runs, steps and tool calls in Postgres.

Arguments are masked before they are written. A step summary is stored as the
caller wrote it: the caller must not put a person's words there. A tool's
result text is not stored; the erasure triggers clear arguments when the
source message is gone.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.agent.ports import (
    AgentRecordPort,
    AgentRun,
    AgentRunId,
    AgentStep,
    AgentStepId,
    LimitKind,
    PromptVersionId,
    RunQuery,
    RunStatus,
    StepKind,
)
from kazsocial.modules.behaviour.ports import DraftKind
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.ports import ToolDecision
from kazsocial.modules.models.ports import TokenUsage
from kazsocial.modules.tools.ports import ToolCall, ToolResult

_SECRET_KEY = re.compile(
    r"secret|token|password|passwd|authorization|api_key|credential|private_key",
    re.IGNORECASE,
)
_STORED = "The agent record was not stored. لم يُحفظ سجل الوكيل."
_MISSING = "The run is not stored. التشغيل غير محفوظ."
#: Far past the longest a turn may take (``TurnLimits.max_seconds``): nobody runs it now.
_CUT_OFF_S = 600

_STATUS_IN = {
    "succeeded": RunStatus.DONE,
    "refused": RunStatus.FAILED,
    "timed_out": RunStatus.LIMIT_REACHED,
}
_STEP_IN = {
    "retrieval": StepKind.KNOWLEDGE_READ,
    "approval": StepKind.ESCALATION,
    "decision": StepKind.REVIEW,
    "note": StepKind.LANGUAGE,
}


def _database(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _mask(value: object, depth: int = 0) -> object:
    """A copy with secret keys and token-shaped values removed."""
    if depth > 8:
        return "[redacted]"
    if isinstance(value, dict):
        return {
            str(key): "[redacted]" if _SECRET_KEY.search(str(key)) else _mask(item, depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_mask(item, depth + 1) for item in value]
    if isinstance(value, str):
        if value.startswith("sk-") or (len(value) > 80 and " " not in value):
            return "[redacted]"
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return "[redacted]"


def _limit(value: object) -> LimitKind | None:
    if not value:
        return None
    return LimitKind(str(value))


def _status(value: object, limit_kind: object) -> tuple[RunStatus, LimitKind | None]:
    raw = str(value)
    limit = _limit(limit_kind)
    if raw == "timed_out":
        return RunStatus.LIMIT_REACHED, limit or LimitKind.TIME
    mapped = _STATUS_IN.get(raw)
    if mapped is not None:
        return mapped, limit
    return RunStatus(raw), limit


def _run(row: dict) -> AgentRun:
    status, limit = _status(row.get("status"), row.get("limit_kind"))
    kind = DraftKind(str(row["draft_kind"])) if row.get("draft_kind") else DraftKind.REPLY
    account = row.get("account_id")
    version = row.get("prompt_version_id")
    return AgentRun(
        id=AgentRunId(row["id"]),
        trigger=str(row.get("trigger") or ""),
        kind=kind,
        status=status,
        started_at=row["started_at"],
        finished_at=row.get("finished_at"),
        usage=TokenUsage(
            input_tokens=int(row.get("input_tokens") or 0),
            output_tokens=int(row.get("output_tokens") or 0),
            cached_input_tokens=int(row.get("cached_input_tokens") or 0),
            cache_write_tokens=int(row.get("cache_write_tokens") or 0),
            reasoning_tokens=int(row.get("reasoning_tokens") or 0),
        ),
        cost_micros=int(row.get("cost_micros") or 0),
        limit_reached=limit,
        prompt_version_id=PromptVersionId(version) if version else None,
        account_id=ConnectedAccountId(account) if account else None,
        error_code=row.get("error_code"),
    )


def _step(row: dict) -> AgentStep:
    raw = str(row.get("kind") or "")
    kind = _STEP_IN.get(raw) or StepKind(raw)
    usage = None
    if row.get("input_tokens") or row.get("output_tokens"):
        usage = TokenUsage(
            input_tokens=int(row.get("input_tokens") or 0),
            output_tokens=int(row.get("output_tokens") or 0),
        )
    return AgentStep(
        id=AgentStepId(row["id"]),
        run_id=AgentRunId(row["run_id"]),
        kind=kind,
        started_at=row["started_at"],
        finished_at=row.get("finished_at"),
        summary=str(row.get("summary") or ""),
        usage=usage,
        model=row.get("model"),
        error_code=row.get("error_code"),
    )


def _outcome(decision: ToolDecision, result: ToolResult | None) -> str | None:
    if decision is ToolDecision.DENY:
        return "denied"
    if result is None:
        return None
    if result.effect is not None and result.effect.outcome is Outcome.UNKNOWN:
        return "unknown"
    if result.refused:
        return "refused"
    if not result.ok:
        return "error"
    return "done"


class PostgresAgentRecords(Adapter, AgentRecordPort):
    """Agent runs in Postgres.

    ``agent_runs``, ``agent_steps`` and ``tool_calls``, through the platform's database.
    """

    option_id = "agent.records.postgres"

    async def start_run(self, ctx: Context, run: AgentRun) -> AgentRunId:
        database = _database(self)

        async def work(session) -> None:
            await session.execute(
                "insert into agent_runs (id, tenant_id, workspace_id, account_id, trigger, "
                "draft_kind, status, started_at, finished_at, input_tokens, output_tokens, "
                "cached_input_tokens, cache_write_tokens, reasoning_tokens, cost_micros, "
                "error_code, limit_kind, prompt_version_id, trace_id) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    run.id, ctx.tenant_id, ctx.workspace_id, run.account_id, run.trigger,
                    run.kind.value, run.status.value, run.started_at, run.finished_at,
                    run.usage.input_tokens, run.usage.output_tokens, run.usage.cached_input_tokens,
                    run.usage.cache_write_tokens, run.usage.reasoning_tokens, run.cost_micros,
                    run.error_code,
                    run.limit_reached.value if run.limit_reached else None,
                    run.prompt_version_id, ctx.trace_id,
                ),
            )

        try:
            await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_STORED) from exc
        return run.id

    async def record_step(self, ctx: Context, step: AgentStep) -> AgentStepId:
        database = _database(self)
        status = "error" if step.error_code else "ok"

        async def work(session) -> None:
            current = await session.fetch_value(
                "select coalesce(max(seq), 0) from agent_steps "
                "where tenant_id = %s and run_id = %s",
                (ctx.tenant_id, step.run_id),
            )
            usage = step.usage or TokenUsage()
            await session.execute(
                "insert into agent_steps (id, tenant_id, run_id, seq, kind, summary, status, "
                "started_at, finished_at, model, input_tokens, output_tokens, error_code) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    step.id, ctx.tenant_id, step.run_id, int(current or 0) + 1, step.kind.value,
                    step.summary, status, step.started_at, step.finished_at, step.model,
                    usage.input_tokens, usage.output_tokens, step.error_code,
                ),
            )

        try:
            await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_STORED) from exc
        return step.id

    async def record_tool_call(
        self, ctx: Context, run_id: AgentRunId, call: ToolCall, decision: ToolDecision,
        result: ToolResult | None,
    ) -> None:
        database = _database(self)
        masked = _mask(dict(call.arguments))
        outcome = _outcome(decision, result)
        summary = outcome or ("asked" if decision is ToolDecision.ASK else "denied")
        effect_id = result.effect.effect_id if result is not None and result.effect is not None else None
        now = datetime.now(timezone.utc)

        async def work(session) -> None:
            await session.execute(
                "insert into tool_calls (id, tenant_id, run_id, tool, arguments, decision, "
                "outcome, result_summary, effect_id, started_at, finished_at) "
                "values (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)",
                (
                    new_id(), ctx.tenant_id, run_id, call.name,
                    json.dumps(masked, ensure_ascii=False), decision.value, outcome, summary,
                    effect_id, now, now,
                ),
            )

        try:
            await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_STORED) from exc

    async def finish_run(self, ctx: Context, run: AgentRun) -> None:
        database = _database(self)

        async def work(session) -> None:
            await session.execute(
                "update agent_runs set status = %s, finished_at = %s, input_tokens = %s, "
                "output_tokens = %s, cached_input_tokens = %s, cache_write_tokens = %s, "
                "reasoning_tokens = %s, cost_micros = %s, error_code = %s, limit_kind = %s, "
                "prompt_version_id = %s, draft_kind = %s "
                "where tenant_id = %s and id = %s",
                (
                    run.status.value, run.finished_at, run.usage.input_tokens, run.usage.output_tokens,
                    run.usage.cached_input_tokens, run.usage.cache_write_tokens,
                    run.usage.reasoning_tokens, run.cost_micros, run.error_code,
                    run.limit_reached.value if run.limit_reached else None,
                    run.prompt_version_id, run.kind.value, ctx.tenant_id, run.id,
                ),
            )

        try:
            await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_STORED) from exc

    async def close_cut_off_runs(self, ctx: Context) -> None:
        """Close the runs a stopped process left open, with the reason "interrupted"."""
        async def work(session) -> None:
            await session.execute(
                "update agent_runs set status = 'failed', error_code = 'interrupted', "
                "finished_at = clock_timestamp() where tenant_id = %s "
                "and status in ('running', 'queued') "
                "and started_at < clock_timestamp() - make_interval(secs => %s)",
                (ctx.tenant_id, _CUT_OFF_S),
            )

        await _database(self).transaction(ctx, work)

    async def get_run(self, ctx: Context, run_id: AgentRunId) -> AgentRun:
        database = _database(self)

        async def work(session):
            return await session.fetch_one(
                "select id, trigger, draft_kind, status, started_at, finished_at, input_tokens, "
                "output_tokens, cached_input_tokens, cache_write_tokens, reasoning_tokens, "
                "cost_micros, limit_kind, prompt_version_id, account_id, error_code "
                "from agent_runs where tenant_id = %s and id = %s",
                (ctx.tenant_id, run_id),
            )

        try:
            row = await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_MISSING) from exc
        if row is None:
            raise ConfigError(_MISSING)
        return _run(row)

    async def run_steps(self, ctx: Context, run_id: AgentRunId) -> tuple[AgentStep, ...]:
        database = _database(self)

        async def work(session):
            return await session.fetch_all(
                "select id, run_id, kind, summary, started_at, finished_at, model, "
                "input_tokens, output_tokens, error_code from agent_steps "
                "where tenant_id = %s and run_id = %s order by seq",
                (ctx.tenant_id, run_id),
            )

        try:
            rows = await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_MISSING) from exc
        return tuple(_step(row) for row in rows)

    async def tool_calls(self, ctx: Context, run_id: AgentRunId) -> tuple[dict, ...]:
        database = _database(self)

        async def work(session):
            return await session.fetch_all(
                "select tool, decision, outcome, result_summary, arguments, started_at "
                "from tool_calls where tenant_id = %s and run_id = %s order by started_at, id",
                (ctx.tenant_id, run_id),
            )

        try:
            rows = await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_MISSING) from exc
        return tuple(dict(row) for row in rows)

    async def find_runs(self, ctx: Context, query: RunQuery) -> tuple[AgentRun, ...]:
        database = _database(self)
        limit = min(max(int(query.limit), 1), 200)
        status = query.status.value if query.status else None

        async def work(session):
            return await session.fetch_all(
                "select id, trigger, draft_kind, status, started_at, finished_at, input_tokens, "
                "output_tokens, cached_input_tokens, cache_write_tokens, reasoning_tokens, "
                "cost_micros, limit_kind, prompt_version_id, account_id, error_code "
                "from agent_runs where tenant_id = %s "
                "and (%s::text is null or status = %s) "
                "and (%s::text is null or trigger = %s) "
                "and (%s::uuid is null or account_id = %s) "
                "and (%s::timestamptz is null or started_at >= %s) "
                "order by started_at desc, id desc limit %s",
                (
                    ctx.tenant_id, status, status, query.trigger, query.trigger,
                    query.account_id, query.account_id, query.since, query.since, limit,
                ),
            )

        try:
            rows = await database.transaction(ctx, work)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(_MISSING) from exc
        return tuple(_run(row) for row in rows)
