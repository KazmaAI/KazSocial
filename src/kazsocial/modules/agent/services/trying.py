"""The whole answer the agent would give to a typed message. Nothing is sent."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.context import Context
from kazsocial.kernel.fence import FencedText, FenceSource
from kazsocial.modules.agent.ports import AgentRequest
from kazsocial.modules.behaviour.ports import DraftKind

_MOST_CHARS = 4000


@dataclass(frozen=True, slots=True)
class TriedAnswer:
    text: str
    language: str
    sources: tuple = ()  # citations: what the answer rests on
    needs_person: str | None = None  # why a person would be asked, ``English | Arabic``
    failed: str = ""  # the run's error code when there is no answer


class TryAnswer:
    """Runs one agent turn on a typed message.

    The run is recorded as any run is. A draft is all it makes: the agent has
    no way to send, and nobody is asked to approve a tool.
    """

    def __init__(self, agent) -> None:
        self._agent = agent

    async def answer(
        self, ctx: Context, message: str, language: str | None = None, account_id=None,
    ) -> TriedAnswer:
        """The draft, its sources and the reason a person would see it first."""
        ctx.require("moderation.view")
        request = AgentRequest(
            trigger="flows.interaction", kind=DraftKind.REPLY, account_id=account_id,
            language=language,
            outside=(FencedText(FenceSource.NETWORK_MENTION, message[:_MOST_CHARS], origin="try"),),
        )
        result = await self._agent.run(ctx, request, may_wait=False)
        draft = result.draft
        if draft is None:
            return TriedAnswer("", "", failed=result.run.error_code or str(result.run.status.value))
        sources = list(draft.citations)
        if result.grounding is not None:
            sources += [item for claim in result.grounding.claims for item in claim.citations]
        return TriedAnswer(
            draft.text, draft.language, tuple(dict.fromkeys(sources)),
            draft.escalation_reason if draft.needs_human else None)
