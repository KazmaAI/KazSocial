"""The tool registry: the one place that decides whether a tool may run.

* A tool with no policy is denied (default deny).
* ``safe`` tools run; ``gated`` tools ask a person unless a policy allows them;
  ``danger`` tools ask a person every time, on every path.
* Only the approver's own chat channel can approve (the People part).
* A tool that acts outside KazSocial runs through the effect journal, after the
  stop-all switch is checked; an unknown outcome is never retried blindly.
* What a tool returns is fenced before a model reads it.
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.agent.ports import AgentRecordPort, AgentRunId
from kazsocial.modules.governor.ports import ToolDecision, ToolPolicy, ToolPolicyStorePort
from kazsocial.modules.tools.ports import (
    McpClientPort,
    McpServerConfig,
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
)


class ToolRegistry:
    """Lists, decides, approves and runs tools."""

    def __init__(
        self,
        policies: ToolPolicyStorePort,
        records: AgentRecordPort,
        tools: Mapping[str, ToolPort],
        mcp: McpClientPort | None,
    ) -> None:
        self._policies = policies
        self._records = records
        self._tools = tools
        self._mcp = mcp

    async def available(self, ctx: Context, account_id: ConnectedAccountId | None) -> tuple[ToolSpec, ...]:
        """The tools a run may see: those a policy allows or asks for, never the denied ones."""
        not_wired("agent.tools.registry")

    async def decide(self, ctx: Context, spec: ToolSpec, call: ToolCall) -> ToolDecision:
        """Allow, ask or deny one call. The only function that decides it."""
        not_wired("agent.tools.default_deny")

    async def request_approval(self, ctx: Context, run_id: AgentRunId, call: ToolCall) -> UUID:
        """Ask the approver for one call through the approvals part; the run waits."""
        not_wired("agent.tools.approval")

    async def invoke(self, ctx: Context, run_id: AgentRunId, call: ToolCall) -> ToolResult:
        """Run an allowed call, record it, and return its fenced result."""
        not_wired("agent.tools.invoke")

    async def set_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        """Set a tool's tier and decision for the tenant, a workspace or an account."""
        not_wired("agent.tools.policies")

    async def register_mcp_server(self, ctx: Context, server: McpServerConfig) -> tuple[ToolSpec, ...]:
        """Connect an MCP server and register its tools, each denied until a policy allows it."""
        not_wired("agent.tools.mcp")
