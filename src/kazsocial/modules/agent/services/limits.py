"""The limits of one turn: time, tokens, cost, steps and tool calls.

There is no per-tenant limits table. The defaults on ``TurnLimits`` are the
floor. A request may only tighten them.
"""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.modules.agent.ports import AgentRun, LimitKind, TurnLimits
from kazsocial.modules.behaviour.ports import DraftKind


def unregistered_trigger(trigger: str, registered: frozenset[str]) -> str | None:
    """The trigger id when it is not in the flow-trigger registry, else None."""
    if trigger not in registered:
        return trigger
    return None


def _narrow(floor: int | None, asked: int | None) -> int | None:
    if floor is None:
        return asked
    if asked is None:
        return floor
    return min(floor, asked)


def tighter(floor: TurnLimits, asked: TurnLimits) -> TurnLimits:
    """The stricter of the floor and what the request asked. A request cannot loosen a floor."""
    return TurnLimits(
        max_seconds=min(floor.max_seconds, asked.max_seconds),
        max_input_tokens=_narrow(floor.max_input_tokens, asked.max_input_tokens),
        max_output_tokens=_narrow(floor.max_output_tokens, asked.max_output_tokens),
        max_cost_micros=_narrow(floor.max_cost_micros, asked.max_cost_micros),
        max_steps=min(floor.max_steps, asked.max_steps),
        max_tool_calls=min(floor.max_tool_calls, asked.max_tool_calls),
    )


class TurnLimiter:
    """Says which limits a turn has, and whether it has reached one."""

    def __init__(self) -> None:
        self._defaults = TurnLimits()

    async def limits_for(self, ctx: Context, trigger: str, kind: DraftKind) -> TurnLimits:
        """The floor for this kind of turn. *trigger* is a registered flow-trigger id."""
        del ctx, trigger, kind
        return self._defaults

    async def reached(
        self, ctx: Context, run: AgentRun, limits: TurnLimits, tool_calls: int,
    ) -> LimitKind | None:
        """The first limit *run* has reached, or None. Steps are counted by the runtime."""
        del ctx
        started = run.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - started).total_seconds() >= limits.max_seconds:
            return LimitKind.TIME
        usage = run.usage
        if limits.max_input_tokens is not None and usage.input_tokens >= limits.max_input_tokens:
            return LimitKind.INPUT_TOKENS
        if limits.max_output_tokens is not None and usage.output_tokens >= limits.max_output_tokens:
            return LimitKind.OUTPUT_TOKENS
        if limits.max_cost_micros is not None and run.cost_micros >= limits.max_cost_micros:
            return LimitKind.COST
        if tool_calls >= limits.max_tool_calls:
            return LimitKind.TOOL_CALLS
        return None
