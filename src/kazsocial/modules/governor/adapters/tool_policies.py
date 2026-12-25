"""Tool policies in Postgres."""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.modules.governor.adapters.rule_sql import (
    _NO_ACCOUNT,
    _NO_WORKSPACE,
    _db,
    _write,
    audit,
)
from kazsocial.modules.governor.ports import (
    ToolDecision,
    ToolPolicy,
    ToolPolicyStorePort,
    ToolTier,
)

_RIGHT = "tool_policy.manage"
_CHANGED = (
    "Someone else changed this tool policy. Read it again, then change it. "
    "غيّر شخص آخر سياسة هذه الأداة. اقرأها من جديد ثم عدّلها."
)
_DANGER = (
    "A dangerous tool cannot be allowed without a person. Choose ask or deny. "
    "لا يُسمح بأداة خطرة دون شخص. اختر السؤال أو المنع."
)
_HERE = "tenant_id = %s and tool = %s and workspace_id is not distinct from %s::uuid"


async def _may(session, ctx: Context, workspace_id) -> None:
    """The system, or a member who holds the right. Nobody else."""
    if ctx.actor.kind is ActorKind.SYSTEM:
        return
    if ctx.actor.kind is not ActorKind.MEMBER or not await session.fetch_value(
        "select kazsocial_member_may(%s, %s, %s, %s)",
        (ctx.tenant_id, ctx.actor.id, _RIGHT, workspace_id),
    ):
        raise NotPermitted(_RIGHT)


class PostgresToolPolicyStore(Adapter, ToolPolicyStorePort):
    """Tool policies in Postgres (``tool_policies``). No row means the tool is denied."""

    option_id = "governor.tool_policies.postgres"

    async def tool_policies(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ToolPolicy, ...]:
        async def work(session):
            return await session.fetch_all(
                "select id, tool, tier, decision, workspace_id, account_id, max_calls_per_run, "
                "approver_role, version from tool_policies where tenant_id = %s and "
                "(%s::uuid is null or workspace_id is null or workspace_id = %s) "
                "order by tool, workspace_id nulls last",
                (ctx.tenant_id, workspace_id, workspace_id),
            )

        return tuple(
            ToolPolicy(
                tool_name=str(row["tool"]), tier=ToolTier(row["tier"]),
                decision=ToolDecision(row["decision"]), workspace_id=row["workspace_id"],
                account_id=row["account_id"], max_calls_per_run=row["max_calls_per_run"],
                approver_role=row["approver_role"], version=row["version"], id=row.get("id"),
            )
            for row in await _db(self).transaction(ctx, work)
        )

    async def save_tool_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        if policy.tier is ToolTier.DANGER and policy.decision is ToolDecision.ALLOW:
            raise ConfigError(_DANGER)

        async def work(session):
            await _may(session, ctx, policy.workspace_id)
            found = await session.fetch_one(
                f"select id, version from tool_policies where {_HERE} for update",
                (ctx.tenant_id, policy.tool_name, policy.workspace_id),
            )
            if (found["version"] if found else 0) != policy.version:
                raise ConfigError(_CHANGED)
            values = (
                policy.tier.value, policy.decision.value, policy.account_id,
                policy.max_calls_per_run, policy.approver_role,
            )
            if found is None:
                row_id = new_id()
                await session.execute(
                    "insert into tool_policies (id, tenant_id, workspace_id, tool, tier, decision, "
                    "account_id, max_calls_per_run, approver_role) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (row_id, ctx.tenant_id, policy.workspace_id, policy.tool_name, *values),
                )
            else:
                row_id = found["id"]
                await session.execute(
                    "update tool_policies set tier = %s, decision = %s, account_id = %s, "
                    "max_calls_per_run = %s, approver_role = %s, version = version + 1 "
                    "where id = %s and tenant_id = %s",
                    (*values, row_id, ctx.tenant_id),
                )
            await audit(
                session, ctx, "agent.tool_policy_saved", "tool_policy", row_id,
                {"tool": policy.tool_name, "tier": policy.tier.value,
                 "decision": policy.decision.value}, policy.workspace_id,
            )

        await _write(self, ctx, work, {
            "tool_policies_tool_idx": _CHANGED,
            "tool_policies_tenant_id_account_id_fkey": _NO_ACCOUNT,
            "tool_policies_tenant_id_workspace_id_fkey": _NO_WORKSPACE,
        })

    async def remove_tool_policy(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None
    ) -> None:
        async def work(session):
            await _may(session, ctx, workspace_id)
            found = await session.fetch_one(
                f"delete from tool_policies where {_HERE} returning id",
                (ctx.tenant_id, tool_name, workspace_id),
            )
            if found is not None:
                await audit(
                    session, ctx, "agent.tool_policy_removed", "tool_policy", found["id"],
                    {"tool": tool_name}, workspace_id,
                )

        await _write(self, ctx, work)
