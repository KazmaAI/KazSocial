"""Drafting: replies, posts, threads, quotes and DMs, always in a fixed shape.

A draft is never published from here. It goes to moderation and then to the
approval policy (the People part), and only the X part publishes.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/x_api/reply.py`` and ``x_api/conversation_pack.py``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import PolicyRefused, not_wired
from kazsocial.modules.behaviour.ports import DraftKind, ReviewFinding
from kazsocial.modules.agent.ports import AgentRequest, DraftOutput
from kazsocial.modules.agent.services.fence import DataFence
from kazsocial.modules.models.ports import (
    ChatMessage, ChatModelPort, ChatRequest, ChatResponse, ContentPart, MessageRole, PartKind,
    ModelRole,
)
from kazsocial.modules.agent.services.runtime import AgentRuntime


class DraftingService:
    """Asks the agent for a draft of each kind, and shapes the answer."""

    def __init__(self, runtime: AgentRuntime, models: ChatModelPort) -> None:
        self._runtime = runtime
        self._models = models

    async def draft_reply(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A reply to a mention or a reply, under the account's persona and policies."""
        fence = DataFence()
        blocks = [await fence.fence(ctx, item) for item in request.outside]
        prompt = request.instructions
        if blocks:
            prompt = (prompt + "\n" if prompt else "") + "\n".join(blocks)
        if await fence.holds_unfenced_outside_text(ctx, prompt, request.outside):
            raise PolicyRefused(
                "Outside text was not inside the data fence. النص الخارجي ليس داخل حاجز البيانات.",
                policy_id="agent.fence.audit",
            )
        response = await self._models.complete(ctx, ChatRequest(
            messages=(ChatMessage(
                role=MessageRole.USER, parts=(ContentPart(kind=PartKind.TEXT, text=prompt),),
            ),),
            model=str(getattr(self._models, "config", {}).get("model", "")),
            role=ModelRole.REPLYING,
        ))
        return DraftOutput(
            kind=request.kind, text=response.text, language=request.language or "en",
        )

    async def draft_post(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A post of the account's own."""
        not_wired("agent.draft.post")

    async def draft_thread(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A thread, split by X's weighted character count."""
        not_wired("agent.draft.thread")

    async def draft_quote(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A quote of another post."""
        not_wired("agent.draft.quote")

    async def draft_dm(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A direct message."""
        not_wired("agent.draft.dm")

    async def answer_member(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """An answer to a member who asked in a chat app; never published on X."""
        not_wired("agent.draft.staff_answer")

    async def parse_structured(self, ctx: Context, response: ChatResponse, kind: DraftKind) -> DraftOutput:
        """The model's structured answer as a :class:`DraftOutput`; a malformed one is refused."""
        not_wired("agent.draft.structured")

    async def alternatives(self, ctx: Context, draft: DraftOutput, count: int) -> tuple[str, ...]:
        """Other ways to say the same draft, for the reviewer to pick."""
        not_wired("agent.draft.alternatives")

    async def rewrite(
        self, ctx: Context, draft: DraftOutput, findings: tuple[ReviewFinding, ...]
    ) -> DraftOutput:
        """A new draft that answers the reviewer's or moderation's findings."""
        not_wired("agent.draft.rewrite")
