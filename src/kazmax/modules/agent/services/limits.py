"""The limits of one turn: time, tokens, cost, steps and tool calls."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.behaviour.ports import DraftKind
from kazmax.modules.agent.ports import AgentRun, LimitKind, RunTrigger, TurnLimits


class TurnLimiter:
    """Says which limits a turn has, and whether it has reached one."""

    def __init__(self) -> None:
        self._defaults = TurnLimits()

    async def limits_for(self, ctx: Context, trigger: RunTrigger, kind: DraftKind) -> TurnLimits:
        """The tenant's limits for this kind of turn."""
        not_wired("agent.limits")

    async def reached(
        self, ctx: Context, run: AgentRun, limits: TurnLimits, tool_calls: int
    ) -> LimitKind | None:
        """The first limit *run* has reached, or None."""
        not_wired("agent.limits.check")
