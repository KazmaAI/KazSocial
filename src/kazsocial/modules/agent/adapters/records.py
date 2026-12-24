"""Agent runs, steps and tool calls.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.agent.ports import (
    AgentRecordPort, AgentRun, AgentRunId, AgentStep, AgentStepId, RunQuery,
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.governor.ports import ToolDecision
from kazsocial.modules.tools.ports import ToolCall, ToolResult


class PostgresAgentRecords(Adapter, AgentRecordPort):
    """Agent runs in Postgres. Stub: every method raises NotWired.

    agent_runs, agent_steps and tool_calls, through the platform's DatabasePort.
    """

    option_id = "agent.records.postgres"

    async def start_run(self, ctx: Context, run: AgentRun) -> AgentRunId:
        self._not_wired()

    async def record_step(self, ctx: Context, step: AgentStep) -> AgentStepId:
        self._not_wired()

    async def record_tool_call(
        self,
        ctx: Context,
        run_id: AgentRunId,
        call: ToolCall,
        decision: ToolDecision,
        result: ToolResult | None,
    ) -> None:
        self._not_wired()

    async def finish_run(self, ctx: Context, run: AgentRun) -> None:
        self._not_wired()

    async def get_run(self, ctx: Context, run_id: AgentRunId) -> AgentRun:
        self._not_wired()

    async def run_steps(self, ctx: Context, run_id: AgentRunId) -> tuple[AgentStep, ...]:
        self._not_wired()

    async def find_runs(self, ctx: Context, query: RunQuery) -> tuple[AgentRun, ...]:
        self._not_wired()
