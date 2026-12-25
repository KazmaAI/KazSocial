"""Drafting: replies, posts, threads, quotes and DMs, always in a fixed shape.

A draft is never published from here. The plain path, used when no runtime is
attached, fences outside text and asks the model with an empty model name so
the route chooses the model. A thread is split on a weighted length of 280,
where a character above ASCII counts as two.
"""

from __future__ import annotations

import json
from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.agent.ports import AgentRequest, DraftOutput
from kazsocial.modules.agent.services.fence import DataFence
from kazsocial.modules.agent.services.runtime import AgentRuntime
from kazsocial.modules.behaviour.ports import DraftKind, ReviewFinding
from kazsocial.modules.models.ports import (
    ChatMessage,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    ContentPart,
    MessageRole,
    ModelRole,
    PartKind,
)

_WEIGHT = 280
_AUDIT = "Outside text was not inside the data fence. النص الخارجي ليس داخل حاجز البيانات."
_EMPTY = "The model returned no draft. النموذج لم يُرجع مسودة."
_BAD = "The structured draft was not in shape. المسودة المنظَّمة ليست بالشكل المطلوب."
_NONE = "The agent did not produce a draft. الوكيل لم ينتج مسودة."


def _units(text: str) -> int:
    return sum(1 if ord(char) <= 0x7F else 2 for char in text)


def _split(text: str, limit: int = _WEIGHT) -> tuple[str, ...]:
    if not text:
        return ()
    if _units(text) <= limit:
        return (text,)
    parts: list[str] = []
    buf: list[str] = []
    weight = 0
    for char in text:
        unit = 1 if ord(char) <= 0x7F else 2
        if buf and weight + unit > limit:
            parts.append("".join(buf).strip())
            buf = []
            weight = 0
        buf.append(char)
        weight += unit
    if buf:
        parts.append("".join(buf).strip())
    return tuple(part for part in parts if part)


class DraftingService:
    """Asks the agent for a draft of each kind, and shapes the answer."""

    def __init__(self, runtime: AgentRuntime, models: ChatModelPort) -> None:
        self._runtime = runtime
        self._models = models

    async def draft_reply(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A reply to a mention or a reply, under the account's persona and policies."""
        return await self._draft(ctx, replace(request, kind=DraftKind.REPLY), "agent.draft.reply")

    async def draft_post(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A post of the account's own."""
        return await self._draft(ctx, replace(request, kind=DraftKind.POST), "agent.draft.post")

    async def draft_thread(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A thread, split by weighted character count."""
        draft = await self._draft(ctx, replace(request, kind=DraftKind.THREAD), "agent.draft.thread")
        return replace(draft, thread_parts=_split(draft.text))

    async def draft_quote(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A quote of another post."""
        return await self._draft(ctx, replace(request, kind=DraftKind.QUOTE), "agent.draft.quote")

    async def draft_dm(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A direct message."""
        return await self._draft(ctx, replace(request, kind=DraftKind.DM), "agent.draft.dm")

    async def answer_member(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """An answer to a member who asked in a chat app; never published."""
        return await self._draft(
            ctx, replace(request, kind=DraftKind.STAFF_ANSWER), "agent.draft.staff_answer",
        )

    async def parse_structured(self, ctx: Context, response: ChatResponse, kind: DraftKind) -> DraftOutput:
        """The model's structured answer as a draft. A malformed one is refused."""
        del ctx
        data = response.structured if isinstance(response.structured, dict) else None
        if data is None:
            try:
                data = json.loads(response.text)
            except json.JSONDecodeError:
                raise PolicyRefused(_BAD, policy_id="agent.draft.structured") from None
        if not isinstance(data, dict):
            raise PolicyRefused(_BAD, policy_id="agent.draft.structured")
        text = str(data.get("text", "")).strip()
        if not text:
            raise PolicyRefused(_BAD, policy_id="agent.draft.structured")
        parts = data.get("thread_parts") or ()
        alternatives = data.get("alternatives") or ()
        return DraftOutput(
            kind=kind, text=text, language=str(data.get("language") or "en"),
            confidence=float(data.get("confidence") or 0.0),
            needs_human=bool(data.get("needs_human")),
            rationale=str(data.get("rationale") or ""),
            thread_parts=tuple(str(item) for item in parts) if isinstance(parts, list) else (),
            alternatives=tuple(str(item) for item in alternatives) if isinstance(alternatives, list) else (),
        )

    async def alternatives(self, ctx: Context, draft: DraftOutput, count: int) -> tuple[str, ...]:
        """Other ways to say the same draft."""
        if count <= 0:
            return ()
        response = await self._models.complete(ctx, ChatRequest(
            messages=(ChatMessage(
                role=MessageRole.USER,
                parts=(ContentPart(
                    kind=PartKind.TEXT,
                    text=f"Give {count} other wordings, one per line.\n{draft.text}",
                ),),
            ),),
            model="",
            role=ModelRole.DRAFTING,
        ))
        lines = [line.strip() for line in response.text.splitlines() if line.strip()]
        return tuple(lines[:count])

    async def rewrite(
        self, ctx: Context, draft: DraftOutput, findings: tuple[ReviewFinding, ...],
    ) -> DraftOutput:
        """A new draft that answers the findings, asked once."""
        notes = "\n".join(f"{item.kind.value}: {item.message}" for item in findings)
        response = await self._models.complete(ctx, ChatRequest(
            messages=(ChatMessage(
                role=MessageRole.USER,
                parts=(ContentPart(kind=PartKind.TEXT, text=f"{draft.text}\n\n{notes}"),),
            ),),
            model="",
            role=ModelRole.DRAFTING,
        ))
        text = response.text.strip() or draft.text
        return replace(draft, text=text)

    async def _draft(self, ctx: Context, request: AgentRequest, option_id: str) -> DraftOutput:
        if self._runtime is not None:
            result = await self._runtime.run(ctx, request)
            if result.draft is None:
                raise PolicyRefused(_NONE, policy_id=option_id)
            return result.draft
        return await self._plain(ctx, request)

    async def _plain(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        fence = DataFence()
        blocks = [await fence.fence(ctx, item) for item in request.outside]
        prompt = request.instructions
        if blocks:
            prompt = (prompt + "\n" if prompt else "") + "\n".join(blocks)
        if await fence.holds_unfenced_outside_text(ctx, prompt, request.outside):
            raise PolicyRefused(_AUDIT, policy_id="agent.fence.audit")
        role = ModelRole.REPLYING if request.kind in {
            DraftKind.REPLY, DraftKind.QUOTE, DraftKind.DM,
        } else ModelRole.DRAFTING
        response = await self._models.complete(ctx, ChatRequest(
            messages=(ChatMessage(
                role=MessageRole.USER, parts=(ContentPart(kind=PartKind.TEXT, text=prompt),),
            ),),
            model="",
            role=role,
        ))
        if not response.text.strip():
            raise PolicyRefused(_EMPTY, policy_id="agent.draft.reply")
        return DraftOutput(
            kind=request.kind, text=response.text, language=request.language or "en",
        )
