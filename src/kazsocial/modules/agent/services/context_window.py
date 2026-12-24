"""Context-window management: what goes into a model's context, and what is cut first.

Sections are kept in the order of :class:`~kazsocial.modules.agent.ports.ContextSectionKind`
when space runs out. Outside text arrives already fenced; trimming never
cuts a fence in half.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import AgentRequest, ContextSectionKind
from kazsocial.modules.models.ports import ChatMessage, ChatModelPort


class ContextWindow:
    """Builds and trims the messages a model reads."""

    def __init__(self, models: ChatModelPort) -> None:
        self._models = models

    async def budget(self, ctx: Context, model: str, reserved_output: int) -> int:
        """Tokens left for the input on *model*, after the reserved output."""
        not_wired("agent.context.budget")

    async def build(
        self, ctx: Context, request: AgentRequest, sections: Mapping[ContextSectionKind, str], model: str
    ) -> tuple[ChatMessage, ...]:
        """The messages for one model call, within the budget."""
        not_wired("agent.context.build")

    async def trim(
        self, ctx: Context, messages: tuple[ChatMessage, ...], budget: int
    ) -> tuple[ChatMessage, ...]:
        """*messages* cut to *budget* tokens, the least important sections first."""
        not_wired("agent.context.trim")

    async def summarise_overflow(self, ctx: Context, messages: tuple[ChatMessage, ...]) -> ChatMessage:
        """A short summary of the conversation that no longer fits."""
        not_wired("agent.context.summarise")
