"""The tool registry: the one place that decides whether a tool may run.

A tool with no policy is denied. Arguments never change the decision.
A danger tool asks a person even when a policy would allow it. A tool that
acts outward runs only through the effect journal, after the governor's
permit, and an unknown outcome is not tried again.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.fence import FenceSource, FencedText
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.agent.ports import AgentRecordPort, AgentRunId
from kazsocial.modules.agent.services.fence import DataFence
from kazsocial.modules.conversations.ports import ConnectedAccountId, ProposedAction
from kazsocial.modules.governor.ports import (
    ApprovalRequest,
    ApprovalRequestId,
    Outcome as GovernorOutcome,
    RequestStatus,
    RiskLevel,
    ToolDecision,
    ToolPolicy,
    ToolPolicyStorePort,
    ToolTier,
)
from kazsocial.modules.tools.ports import (
    McpClientPort,
    McpServerConfig,
    ToolCall,
    ToolEffect,
    ToolPort,
    ToolResult,
    ToolSpec,
)

_DENIED = "The tool is not allowed. الأداة غير مسموحة."
_NO_JOURNAL = "An outward tool has no effect journal. الأداة الخارجية بلا سجل إجراءات."
_NO_ASK = "A person cannot be asked for this tool yet. لا يمكن سؤال شخص عن هذه الأداة بعد."


@dataclass(frozen=True, slots=True)
class _Intent:
    """What the effect journal reads. This module does not import the effects package."""

    kind: str
    target: str
    idempotency_key: str
    request_digest: str
    summary: str = ""
    workspace_id: object = None
    deferred: bool = False
    network: str = ""
    interaction_id: object = None
    draft_id: object = None
    draft_version: int = 0


def _rank(policy: ToolPolicy, workspace_id, account_id) -> int:
    if account_id is not None and policy.account_id == account_id:
        return 0
    if policy.account_id is not None:
        return 9
    if workspace_id is not None and policy.workspace_id == workspace_id:
        return 1
    if policy.workspace_id is not None:
        return 9
    return 2


def _policy_for(policies, name: str, workspace_id, account_id) -> ToolPolicy | None:
    ranked = [
        ( _rank(policy, workspace_id, account_id), policy)
        for policy in policies if policy.tool_name == name
    ]
    visible = [policy for rank, policy in ranked if rank < 9]
    if not visible:
        return None
    return sorted(visible, key=lambda policy: _rank(policy, workspace_id, account_id))[0]


def _decision_for(spec: ToolSpec, policy: ToolPolicy | None) -> ToolDecision:
    if policy is None or policy.decision is ToolDecision.DENY:
        return ToolDecision.DENY
    if spec.tier is ToolTier.DANGER:
        return ToolDecision.ASK
    if policy.decision is ToolDecision.ASK:
        return ToolDecision.ASK
    if spec.tier is ToolTier.GATED and policy.decision is not ToolDecision.ALLOW:
        return ToolDecision.ASK
    return ToolDecision.ALLOW


class _McpTool:
    def __init__(self, spec: ToolSpec, server: McpServerConfig, client: McpClientPort) -> None:
        self._spec = spec
        self._server = server
        self._client = client

    async def describe(self, ctx: Context) -> ToolSpec:
        del ctx
        return self._spec

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        return await self._client.call_mcp_tool(ctx, self._server, call.name, dict(call.arguments))


class ToolRegistry:
    """Lists, decides, approves and runs tools."""

    def __init__(
        self, policies: ToolPolicyStorePort, records: AgentRecordPort,
        tools: Mapping[str, ToolPort], mcp: McpClientPort | None, *,
        effects=None, governor=None, approvals=None,
    ) -> None:
        self._policies = policies
        self._records = records
        self._tools = dict(tools)
        self._mcp = mcp
        self._effects = effects
        self._governor = governor
        self._approvals = approvals
        self._unknown: dict[tuple[str, str], ToolResult] = {}

    async def available(self, ctx: Context, account_id: ConnectedAccountId | None) -> tuple[ToolSpec, ...]:
        """Tools a run may see: allowed or asked, never the denied ones."""
        policies = await self._policies.tool_policies(ctx, ctx.workspace_id)
        specs: list[ToolSpec] = []
        for tool in self._tools.values():
            spec = await tool.describe(ctx)
            decision = _decision_for(spec, _policy_for(policies, spec.name, ctx.workspace_id, account_id))
            if decision is not ToolDecision.DENY:
                specs.append(spec)
        return tuple(specs)

    async def decide(self, ctx: Context, spec: ToolSpec, call: ToolCall) -> ToolDecision:
        """Allow, ask or deny one call. Arguments are not read."""
        del call
        policies = await self._policies.tool_policies(ctx, ctx.workspace_id)
        return _decision_for(spec, _policy_for(policies, spec.name, ctx.workspace_id, None))

    async def request_approval(self, ctx: Context, run_id: AgentRunId, call: ToolCall) -> UUID:
        """Ask the approver for one call. Without an approvals store the call is refused."""
        del run_id
        if self._approvals is None:
            raise PolicyRefused(_NO_ASK, policy_id="agent.tools.approval")
        member = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None
        request = ApprovalRequest(
            id=ApprovalRequestId(new_id()), action=f"tool.{call.name}", subject_kind="tool_call",
            subject_id=call.id, summary=call.name, risk=RiskLevel.HIGH, status=RequestStatus.PENDING,
            created_at=datetime.now(timezone.utc), workspace_id=ctx.workspace_id, requested_by=member,
        )
        stored = await self._approvals.create_request(ctx, request)
        return stored.id

    async def invoke(self, ctx: Context, run_id: AgentRunId, call: ToolCall) -> ToolResult:
        """Run an allowed call, record it, and return its fenced result."""
        cached = self._unknown.get((str(run_id), str(call.id)))
        if cached is not None:
            return cached
        tool = self._tools.get(call.name)
        if tool is None:
            return await self._refuse(ctx, run_id, call, ToolDecision.DENY, _DENIED)
        spec = await tool.describe(ctx)
        run = await self._records.get_run(ctx, run_id)
        policies = await self._policies.tool_policies(ctx, ctx.workspace_id)
        decision = _decision_for(spec, _policy_for(policies, spec.name, ctx.workspace_id, run.account_id))
        if decision is not ToolDecision.ALLOW:
            reason = "asked" if decision is ToolDecision.ASK else _DENIED
            return await self._refuse(ctx, run_id, call, decision, reason)
        if spec.effect is ToolEffect.ACTS_OUTSIDE:
            result = await self._outward(ctx, run_id, call, spec, run.account_id)
        else:
            result = await self._inside(ctx, call, tool, spec)
        await self._records.record_tool_call(ctx, run_id, call, decision, result)
        if result.effect is not None and result.effect.outcome is Outcome.UNKNOWN:
            self._unknown[(str(run_id), str(call.id))] = result
        return result

    async def set_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        """Set a tool's tier and decision for the tenant, a workspace or an account."""
        await self._policies.save_tool_policy(ctx, policy)

    async def register_mcp_server(self, ctx: Context, server: McpServerConfig) -> tuple[ToolSpec, ...]:
        """Connect an MCP server. Each tool stays denied until a policy allows it."""
        if self._mcp is None:
            raise PolicyRefused(_NO_ASK, policy_id="agent.tools.mcp")
        listed = await self._mcp.list_mcp_tools(ctx, server)
        specs: list[ToolSpec] = []
        for item in listed:
            tier = ToolTier.DANGER if item.destructive_hint else ToolTier.GATED
            effect = ToolEffect.ACTS_OUTSIDE if item.destructive_hint else ToolEffect.READ_ONLY
            spec = ToolSpec(
                name=item.name, title=Bilingual(item.name, "أداة"), description=item.description,
                parameters=dict(item.input_schema), tier=tier, effect=effect, option_id="agent.tools.mcp",
            )
            self._tools[item.name] = _McpTool(spec, server, self._mcp)
            specs.append(spec)
        return tuple(specs)

    async def _inside(self, ctx, call, tool, spec) -> ToolResult:
        result = await tool.invoke(ctx, call)
        if not result.content:
            return result
        fenced = await DataFence().fence(ctx, FencedText(
            FenceSource.TOOL_RESULT, result.content, origin=spec.name,
        ))
        return ToolResult(
            call_id=result.call_id, ok=result.ok, content=fenced, data=result.data,
            refused=result.refused, refusal_reason=result.refusal_reason, effect=result.effect,
            source_urls=result.source_urls,
        )

    async def _outward(self, ctx, run_id, call, spec, account_id) -> ToolResult:
        del spec
        if self._effects is None or self._governor is None or account_id is None:
            return await self._refused_result(call, _NO_JOURNAL)
        proposed = ProposedAction(action=f"tool.{call.name}", account_id=account_id, text="")
        verdict = await self._governor.decide(ctx, proposed)
        if getattr(verdict, "outcome", None) is not GovernorOutcome.ALLOW:
            return await self._refused_result(call, _DENIED)
        permit = await self._governor.permit(ctx, verdict.id)
        digest = hashlib.sha256(str(call.id).encode("utf-8")).hexdigest()
        intent = _Intent(
            kind=f"tool.{call.name}", target=str(account_id), idempotency_key=str(call.id),
            request_digest=digest, summary=call.name, workspace_id=ctx.workspace_id,
        )

        async def action(record):
            del record
            return await self._tools[call.name].invoke(ctx, call)

        performed = await self._effects.perform(
            ctx, intent, action, autonomous=True, permit=permit,
        )
        outcome = getattr(performed, "outcome", None)
        effect = performed if isinstance(performed, EffectResult) else None
        return ToolResult(
            call_id=call.id, ok=outcome is Outcome.DONE, content="",
            refused=outcome is Outcome.REFUSED, effect=effect,
        )

    async def _refuse(self, ctx, run_id, call, decision, reason) -> ToolResult:
        result = await self._refused_result(call, reason)
        await self._records.record_tool_call(ctx, run_id, call, decision, result)
        return result

    async def _refused_result(self, call, reason: str) -> ToolResult:
        return ToolResult(call_id=call.id, ok=False, refused=True, refusal_reason=reason)
