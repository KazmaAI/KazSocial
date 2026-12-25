"""The tool registry: the one place that decides whether a tool may run.

A tool with no policy is denied. Arguments never change the decision.
A danger tool asks a person even when a policy would allow it. A tool that
acts outward runs only through the effect journal, after the governor's
permit, and an unknown outcome is not tried again. A person's approval counts
for exactly that call with exactly those arguments, once.

An MCP server's tool acts outward and is a danger until the organisation's
policy for it says otherwise: what the server says about itself is not
believed. A built-in tool is told which account, person and conversation the
run is about by the run, never by the model.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import KillSwitchEngaged, PolicyRefused
from kazsocial.kernel.fence import FenceSource, FencedText
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.agent.ports import AgentRecordPort, AgentRunId
from kazsocial.modules.agent.services.fence import DataFence
from kazsocial.modules.agent.services.injection import InjectionScreen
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

_log = logging.getLogger(__name__)
#: Arguments only the run may set on a built-in tool.
SCOPE_KEYS = ("account_id", "person_id", "conversation_id", "interaction_id")
#: Policies and the governor name one MCP server's tool ``tool.mcp.<name>``.
_MCP = "tool.mcp"
#: The most of one tool result a model reads.
_RESULT_CHARS = 4000
#: The most approvals and unknown outcomes kept in memory.
_KEPT = 512
_FAILED = "The tool failed. تعذّرت الأداة."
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


def _policy_for(
    policies, name: str, workspace_id, account_id, option_id: str = "",
) -> ToolPolicy | None:
    """The nearest policy. A built-in tool is also named by its option id; an MCP tool by tool.mcp.<name>."""
    names = {name, f"{_MCP}.{name}"} if option_id == _MCP else {name, option_id}
    ranked = [
        ( _rank(policy, workspace_id, account_id), policy)
        for policy in policies if policy.tool_name in names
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


def _effective(spec: ToolSpec, policy: ToolPolicy | None) -> ToolSpec:
    """An MCP tool as the organisation's policy has it; a danger that acts outward without one."""
    if spec.option_id != _MCP or policy is None:
        return spec
    effect = ToolEffect.READ_ONLY if policy.tier is ToolTier.SAFE else ToolEffect.ACTS_OUTSIDE
    return replace(spec, tier=policy.tier, effect=effect)


def _digest(run_id, call: ToolCall) -> tuple[str, str, str]:
    body = json.dumps([call.name, dict(call.arguments)], sort_keys=True, default=str)
    return str(run_id), str(call.id), hashlib.sha256(body.encode("utf-8")).hexdigest()


def _bound(kept: dict) -> None:
    while len(kept) > _KEPT:
        del kept[next(iter(kept))]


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
        #: MCP tools belong to the organisation that connected the server.
        self._mcp_tools: dict[object, dict[str, _McpTool]] = {}
        self._mcp = mcp
        self._effects = effects
        self._governor = governor
        self._approvals = approvals
        self._unknown: dict[tuple[str, str], ToolResult] = {}
        self._approved: dict[tuple[str, str, str], None] = {}

    def _lookup(self, ctx: Context, name: str):
        return self._tools.get(name) or self._mcp_tools.get(ctx.tenant_id, {}).get(name)

    async def _decided(
        self, ctx: Context, spec: ToolSpec, account_id,
    ) -> tuple[ToolSpec, ToolDecision]:
        policies = await self._policies.tool_policies(ctx, ctx.workspace_id)
        policy = _policy_for(
            policies, spec.name, ctx.workspace_id, account_id, spec.option_id)
        spec = _effective(spec, policy)
        return spec, _decision_for(spec, policy)

    async def available(self, ctx: Context, account_id: ConnectedAccountId | None) -> tuple[ToolSpec, ...]:
        """Tools a run may see: allowed or asked, never the denied ones."""
        policies = await self._policies.tool_policies(ctx, ctx.workspace_id)
        specs: list[ToolSpec] = []
        for tool in (*self._tools.values(), *self._mcp_tools.get(ctx.tenant_id, {}).values()):
            spec = await tool.describe(ctx)
            policy = _policy_for(
                policies, spec.name, ctx.workspace_id, account_id, spec.option_id)
            spec = _effective(spec, policy)
            if _decision_for(spec, policy) is not ToolDecision.DENY:
                specs.append(spec)
        return tuple(specs)

    async def decide(
        self, ctx: Context, spec: ToolSpec, call: ToolCall, *,
        account_id: ConnectedAccountId | None = None,
    ) -> ToolDecision:
        """Allow, ask or deny one call on one account. Arguments are not read."""
        del call
        return (await self._decided(ctx, spec, account_id))[1]

    async def approve(self, ctx: Context, run_id: AgentRunId, call: ToolCall) -> None:
        """A person approved exactly this call. The next :meth:`invoke` of it may run, once."""
        del ctx
        self._approved[_digest(run_id, call)] = None
        _bound(self._approved)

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

    async def invoke(
        self, ctx: Context, run_id: AgentRunId, call: ToolCall, *,
        scope: Mapping[str, str] | None = None,
    ) -> ToolResult:
        """Run an allowed or approved call, record it, and return its fenced result.

        *scope* says what the run is about. It replaces whatever the model put
        under those names in a built-in tool's arguments.
        """
        cached = self._unknown.get((str(run_id), str(call.id)))
        if cached is not None:
            return cached
        tool = self._lookup(ctx, call.name)
        if tool is None:
            return await self._refuse(ctx, run_id, call, ToolDecision.DENY, _DENIED)
        run = await self._records.get_run(ctx, run_id)
        spec, decision = await self._decided(ctx, await tool.describe(ctx), run.account_id)
        key = _digest(run_id, call)
        approved = key in self._approved
        self._approved.pop(key, None)
        if decision is ToolDecision.ASK and approved:
            decision = ToolDecision.ALLOW
        if decision is not ToolDecision.ALLOW:
            reason = "asked" if decision is ToolDecision.ASK else _DENIED
            return await self._refuse(ctx, run_id, call, decision, reason)
        sent = call
        if spec.option_id != _MCP:
            arguments = {k: v for k, v in call.arguments.items() if k not in SCOPE_KEYS}
            arguments.update(scope or {})
            if run.account_id is not None:
                arguments["account_id"] = str(run.account_id)
            sent = replace(call, arguments=arguments, run_id=run_id)
        if spec.effect is ToolEffect.ACTS_OUTSIDE:
            result = await self._outward(ctx, sent, tool, run.account_id)
        else:
            result = await self._inside(ctx, sent, tool, spec)
        await self._records.record_tool_call(ctx, run_id, call, decision, result)
        if result.effect is not None and result.effect.outcome is Outcome.UNKNOWN:
            self._unknown[(str(run_id), str(call.id))] = result
            _bound(self._unknown)
        return result

    async def set_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        """Set a tool's tier and decision for the tenant, a workspace or an account."""
        await self._policies.save_tool_policy(ctx, policy)

    async def register_mcp_server(self, ctx: Context, server: McpServerConfig) -> tuple[ToolSpec, ...]:
        """Connect an MCP server. Each tool stays denied until a policy allows it.

        A tool that takes a built-in tool's name is left out.
        """
        if self._mcp is None:
            raise PolicyRefused(_NO_ASK, policy_id=_MCP)
        listed = await self._mcp.list_mcp_tools(ctx, server)
        fence = DataFence()
        screen = InjectionScreen(())
        specs: list[ToolSpec] = []
        for item in listed:
            if item.name in self._tools:
                _log.warning("An MCP tool takes a built-in tool's name. It is left out.")
                continue
            # The description reaches a model, and it is the server's text.
            said = await screen.strip_hidden(ctx, item.description[:500])
            spec = ToolSpec(
                name=item.name, title=Bilingual(item.name, "أداة"),
                description=await fence.neutralise_markers(ctx, said),
                parameters=dict(item.input_schema), tier=ToolTier.DANGER,
                effect=ToolEffect.ACTS_OUTSIDE, option_id=_MCP,
            )
            self._mcp_tools.setdefault(ctx.tenant_id, {})[item.name] = _McpTool(spec, server, self._mcp)
            specs.append(spec)
        return tuple(specs)

    async def _inside(self, ctx, call, tool, spec) -> ToolResult:
        try:
            result = await asyncio.wait_for(tool.invoke(ctx, call), spec.timeout_s)
        except KillSwitchEngaged:
            raise
        except Exception as exc:  # noqa: BLE001 - the model is told, and a person looks
            _log.warning("A tool failed: %s", type(exc).__name__)
            return ToolResult(call_id=call.id, ok=False, content="", refusal_reason=_FAILED)
        if not result.content:
            return result
        source = FenceSource.MCP if spec.option_id == _MCP else FenceSource.TOOL_RESULT
        fenced = await DataFence().fence(ctx, FencedText(
            source, result.content[:_RESULT_CHARS], origin=spec.name,
        ))
        return replace(result, content=fenced)

    async def _outward(self, ctx, call, tool, account_id) -> ToolResult:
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
            return await tool.invoke(ctx, call)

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
