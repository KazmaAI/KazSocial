"""Drafting: replies, posts, threads, quotes and DMs, always in a fixed shape.

A draft is never published from here. It goes to moderation and then to the
approval policy (the People part), and only the X part publishes.

Port from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/x_api/reply.py`` and ``x_api/conversation_pack.py``.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.behaviour.ports import DraftKind, ReviewFinding
from kazmax.modules.agent.ports import AgentRequest, DraftOutput
from kazmax.modules.models.ports import ChatModelPort, ChatResponse
from kazmax.modules.agent.services.runtime import AgentRuntime


class DraftingService:
    """Asks the agent for a draft of each kind, and shapes the answer."""

    def __init__(self, runtime: AgentRuntime, models: ChatModelPort) -> None:
        self._runtime = runtime
        self._models = models

    async def draft_reply(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A reply to a mention or a reply, under the account's persona and policies."""
        not_wired("agent.draft.reply")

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
