"""Other agent engines that can run a turn instead of KazSocial's own loop.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.modules.agent.ports import (
    AgentEnginePort,
    AgentEvent,
    AgentRequest,
    AgentResult,
    AgentRunId,
    ResumeInput,
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolSpec


class LangGraphEngine(Adapter, AgentEnginePort):
    """LangGraph engine. Stub: every method raises NotWired.

    LangGraph (langgraph): a StateGraph whose tool node calls the KazSocial tool registry, with a
    checkpointer on Postgres.
    """

    option_id = "agent.engine.langgraph"

    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        self._not_wired()

    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        self._not_wired()

    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        self._not_wired()

    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        self._not_wired()


class OpenAIAgentsEngine(Adapter, AgentEnginePort):
    """OpenAI Agents SDK engine. Stub: every method raises NotWired.

    The OpenAI Agents SDK (openai-agents) with KazSocial tools as function tools and guardrails.
    """

    option_id = "agent.engine.openai_agents"

    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        self._not_wired()

    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        self._not_wired()

    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        self._not_wired()

    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        self._not_wired()


class PydanticAIEngine(Adapter, AgentEnginePort):
    """Pydantic AI engine. Stub: every method raises NotWired.

    Pydantic AI agents with typed outputs (DraftOutput) and KazSocial tools.
    """

    option_id = "agent.engine.pydantic_ai"

    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        self._not_wired()

    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        self._not_wired()

    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        self._not_wired()

    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        self._not_wired()


class SemanticKernelEngine(Adapter, AgentEnginePort):
    """Microsoft Semantic Kernel engine. Stub: every method raises NotWired.

    Microsoft Semantic Kernel / Agent Framework, for organisations standardised on it.
    """

    option_id = "agent.engine.semantic_kernel"

    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        self._not_wired()

    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        self._not_wired()

    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        self._not_wired()

    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        self._not_wired()


class GoogleAdkEngine(Adapter, AgentEnginePort):
    """Google Agent Development Kit engine. Stub: every method raises NotWired.

    Google's Agent Development Kit (google-adk) with KazSocial tools.
    """

    option_id = "agent.engine.google_adk"

    async def run_agent(
        self, ctx: Context, request: AgentRequest, tools: tuple[ToolSpec, ...]
    ) -> AgentResult:
        self._not_wired()

    async def resume_agent(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        self._not_wired()

    async def cancel_agent(self, ctx: Context, run_id: AgentRunId) -> None:
        self._not_wired()

    async def agent_events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        self._not_wired()
