"""KazSocial's own agent loop.

One run turns a request (a mention, a DM, a scheduled post, a member's ask)
into a structured draft, a question for a person, or a stop:

1. the outside text is screened for injection and fenced;
2. the language and dialect are read;
3. behaviour, memory and knowledge are read into the context window;
4. the model drafts, calling tools through the registry (default deny);
5. the reviewer critiques the draft and the grounding check verifies its claims;
6. moderation checks it, and the approval policy decides who sees it.

Every step is recorded (``agent_runs``, ``agent_steps``, ``tool_calls``), and
the turn stops at its first limit (time, tokens, cost, steps, tool calls).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import (
    AgentEnginePort,
    AgentEvent,
    AgentRecordPort,
    AgentRequest,
    AgentResult,
    AgentRunId,
    ResumeInput,
)
from kazsocial.modules.models.ports import ChatModelPort
from kazsocial.modules.agent.services.context_window import ContextWindow
from kazsocial.modules.agent.services.limits import TurnLimiter
from kazsocial.modules.agent.services.prompts import PromptService
from kazsocial.modules.agent.services.tools import ToolRegistry


class AgentRuntime:
    """Runs, resumes and cancels agent turns."""

    def __init__(
        self,
        records: AgentRecordPort,
        models: ChatModelPort,
        tools: ToolRegistry,
        prompts: PromptService,
        window: ContextWindow,
        limits: TurnLimiter,
    ) -> None:
        self._records = records
        self._models = models
        self._tools = tools
        self._prompts = prompts
        self._window = window
        self._limits = limits

    async def run(self, ctx: Context, request: AgentRequest) -> AgentResult:
        """Run one turn to a draft, a question for a person, or a stop."""
        not_wired("agent.runtime.run")

    async def resume(self, ctx: Context, run_id: AgentRunId, decision: ResumeInput) -> AgentResult:
        """Go on after a person approved, edited or denied a step."""
        not_wired("agent.runtime.resume")

    async def cancel(self, ctx: Context, run_id: AgentRunId) -> None:
        """Stop a run; a cancelled step is waited for with a time limit."""
        not_wired("agent.runtime.cancel")

    async def events(self, ctx: Context, run_id: AgentRunId) -> AsyncIterator[AgentEvent]:
        """A run's events as they happen, for the admin app and the chat apps."""
        not_wired("agent.runtime.events")

    async def replay(self, ctx: Context, run_id: AgentRunId) -> AgentResult:
        """Run a past request again with today's prompts and routes, posting nothing."""
        not_wired("agent.runtime.replay")

    async def run_on_engine(
        self, ctx: Context, request: AgentRequest, engine: AgentEnginePort
    ) -> AgentResult:
        """Hand the turn to another engine, with the same tools, approvals and records."""
        not_wired("agent.runtime.engines")
