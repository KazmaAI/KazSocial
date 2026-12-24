"""The limits of one turn: time, tokens, cost, steps and tool calls."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.behaviour.ports import DraftKind
from kazsocial.modules.agent.ports import AgentRun, LimitKind, TurnLimits


def unregistered_trigger(trigger: str, registered: frozenset[str]) -> str | None:
    """The trigger id when it is not in the flow-trigger registry, else None."""
    if trigger not in registered:
        return trigger
    return None


class TurnLimiter:
    """Says which limits a turn has, and whether it has reached one."""

    def __init__(self) -> None:
        self._defaults = TurnLimits()

    async def limits_for(self, ctx: Context, trigger: str, kind: DraftKind) -> TurnLimits:
        """The tenant's limits for this kind of turn. *trigger* is a registered flow-trigger id."""
        not_wired("agent.limits")

    async def reached(
        self, ctx: Context, run: AgentRun, limits: TurnLimits, tool_calls: int
    ) -> LimitKind | None:
        """The first limit *run* has reached, or None."""
        not_wired("agent.limits.check")
