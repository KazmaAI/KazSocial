"""Drafting: replies, posts, threads, quotes and DMs, always in a fixed shape.

A draft is never published from here. The plain path, used when no runtime is
attached, fences outside text and asks the model with an empty model name so
the route chooses the model. Nothing checks that draft, so it needs a person.

No draft is told two ways. ``CouldNotTell``: the model did not answer, so the
caller keeps the work and tries later. ``PolicyRefused``: it was refused.

A thread is split on a weighted length of 280. With no length function, a
character above ASCII counts as two. A length function, when one is given,
is the network's ``text_length`` and the limit is ``max_text_length``.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import KillSwitchEngaged, PolicyRefused
from kazsocial.modules.agent.ports import AgentRequest, AgentRun, DraftOutput, LimitKind
from kazsocial.modules.agent.services.fence import DataFence
from kazsocial.modules.agent.services.injection import InjectionScreen
from kazsocial.modules.agent.services.reasons import Reasons
from kazsocial.modules.agent.services.runtime import UNSEEN, AgentRuntime, model_failure, model_refused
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
from kazsocial.modules.storage.ports import CouldNotTell

_log = logging.getLogger(__name__)
_WEIGHT = 280
_AUDIT = "Outside text was not inside the data fence. النص الخارجي ليس داخل حاجز البيانات."
_EMPTY = "The model returned no draft. النموذج لم يُرجع مسودة."
_BAD = "The structured draft was not in shape. المسودة المنظَّمة ليست بالشكل المطلوب."
_NONE = "The agent did not produce a draft. الوكيل لم ينتج مسودة."
_REFUSED = "The model refused to write this. رفض النموذج كتابة هذا."
#: Ends after which the same request is worth trying later.
_LATER = frozenset({"model_no_answer", "internal_error", "interrupted", "expired"})


def _unchecked(code: str) -> str | None:
    reasons = Reasons()
    reasons.add(code)
    return reasons.text()


def _no_draft(run: AgentRun, option_id: str) -> Exception:
    if run.error_code in _LATER or run.limit_reached is LimitKind.TIME:
        return CouldNotTell("the model")
    return PolicyRefused(_NONE, policy_id=option_id)


def _units(text: str) -> int:
    return sum(1 if ord(char) <= 0x7F else 2 for char in text)


def _split(text: str, limit: int = _WEIGHT, units=None) -> tuple[str, ...]:
    """Split *text* so each part's length is within *limit*.

    *units* measures a whole string, as ``text_length`` does. Without it, a
    character above ASCII counts as two.
    """
    measure = _units if units is None else units
    if not text:
        return ()
    if measure(text) <= limit:
        return (text,)
    parts: list[str] = []
    buf: list[str] = []
    for char in text:
        if buf and measure("".join(buf) + char) > limit:
            parts.append("".join(buf).strip())
            buf = []
        buf.append(char)
    if buf:
        parts.append("".join(buf).strip())
    return tuple(part for part in parts if part)


class DraftingService:
    """Asks the agent for a draft of each kind, and shapes the answer."""

    def __init__(
        self, runtime: AgentRuntime, models: ChatModelPort, *,
        length=None, limit=None,
    ) -> None:
        self._runtime = runtime
        self._models = models
        #: ``(ctx, account_id, text) -> int``, the network's ``text_length``.
        self._length = length
        #: ``(ctx, account_id) -> int | None``, ``max_text_length``.
        self._limit = limit

    async def draft_reply(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A reply to a mention or a reply, under the account's persona and policies."""
        return await self._draft(ctx, replace(request, kind=DraftKind.REPLY), "agent.draft.reply")

    async def draft_post(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A post of the account's own."""
        return await self._draft(ctx, replace(request, kind=DraftKind.POST), "agent.draft.post")

    async def draft_thread(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        """A thread, split by the network's text length when one is given."""
        draft = await self._draft(ctx, replace(request, kind=DraftKind.THREAD), "agent.draft.thread")
        if self._length is None or request.account_id is None:
            return replace(draft, thread_parts=_split(draft.text))
        limit = _WEIGHT
        if self._limit is not None:
            found = await self._limit(ctx, request.account_id)
            if isinstance(found, int):
                limit = found
        parts: list[str] = []
        buf: list[str] = []
        for char in draft.text:
            trial = "".join(buf) + char
            weight = self._length(ctx, request.account_id, trial)
            if hasattr(weight, "__await__"):
                weight = await weight
            if buf and weight > limit:
                parts.append("".join(buf).strip())
                buf = [char]
            else:
                buf.append(char)
        if buf:
            parts.append("".join(buf).strip())
        kept = tuple(part for part in parts if part)
        return replace(draft, thread_parts=kept)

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
        text = (await InjectionScreen(()).strip_hidden(ctx, response.text)).strip() or draft.text
        return replace(draft, text=text, needs_human=True, escalation_reason=_unchecked("unchecked"))

    async def _draft(self, ctx: Context, request: AgentRequest, option_id: str) -> DraftOutput:
        if self._runtime is not None:
            # Nobody here resumes a run, so it does not wait for a tool's approval.
            result = await self._runtime.run(ctx, request, may_wait=False)
            if result.draft is None:
                raise _no_draft(result.run, option_id)
            return result.draft
        return await self._plain(ctx, request)

    async def _plain(self, ctx: Context, request: AgentRequest) -> DraftOutput:
        fence = DataFence()
        said = (*request.history, *request.outside)
        blocks = [await fence.fence(ctx, item) for item in said]
        prompt = request.instructions
        if request.unseen_attachment:
            prompt = (prompt + "\n" if prompt else "") + UNSEEN
        if blocks:
            prompt = (prompt + "\n" if prompt else "") + "\n".join(blocks)
        if await fence.holds_unfenced_outside_text(ctx, prompt, said):
            raise PolicyRefused(_AUDIT, policy_id="agent.fence.audit")
        role = ModelRole.REPLYING if request.kind in {
            DraftKind.REPLY, DraftKind.QUOTE, DraftKind.DM,
        } else ModelRole.DRAFTING
        try:
            response = await self._models.complete(ctx, ChatRequest(
                messages=(ChatMessage(
                    role=MessageRole.USER, parts=(ContentPart(kind=PartKind.TEXT, text=prompt),),
                ),),
                model="",
                role=role,
            ))
        except (KillSwitchEngaged, PolicyRefused):
            raise
        except Exception as exc:  # noqa: BLE001 - whatever it was, the model gave no answer
            _log.warning("The model gave no draft (%s): %s", model_failure(exc), type(exc).__name__)
            raise CouldNotTell("the model") from exc
        if model_refused(response):
            raise PolicyRefused(_REFUSED, policy_id="agent.draft.refused")
        text = (await InjectionScreen(()).strip_hidden(ctx, response.text)).strip()
        if not text:
            raise PolicyRefused(_EMPTY, policy_id="agent.draft.reply")
        return DraftOutput(
            kind=request.kind, text=text, language=request.language or "en",
            needs_human=True, escalation_reason=_unchecked("unchecked"),
        )
