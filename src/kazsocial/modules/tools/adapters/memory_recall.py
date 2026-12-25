"""The audience memory tool.

It recalls what is remembered about the one person the run is about, and only
with that person's consent. It changes nothing. The account and the person come
from the run: the tool registry replaces whatever the model wrote.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.governor.ports import ToolTier
from kazsocial.modules.tools.ports import ToolCall, ToolEffect, ToolPort, ToolResult, ToolSpec

_QUESTION_CHARS = 500
_NOT_HERE = "Memory is not available. الذاكرة غير متاحة."
_NO_PERSON = "This run is about no person. لا يخص هذا التشغيل شخصًا."
_NO_CONSENT = "There is no consent to remember this person. لا توجد موافقة على تذكّر هذا الشخص."


def _id(value: object) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


class MemoryRecallTool(Adapter, ToolPort):
    """Audience memory recall, over ``recall`` and ``consent`` given by wiring. Tier: safe."""

    option_id = "tool.memory_recall"

    async def describe(self, ctx: Context) -> ToolSpec:
        return ToolSpec(
            name="recall_person",
            title=B("Audience memory recall", "استرجاع ذاكرة الجمهور"),
            description="Recall what is remembered about the person in this conversation.",
            parameters={
                "type": "object", "properties": {"question": {"type": "string"}},
                "required": ["question"], "additionalProperties": False,
            },
            tier=ToolTier.SAFE, effect=ToolEffect.READ_ONLY, option_id=self.option_id,
        )

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        recall, consent = self.config.get("recall"), self.config.get("consent")
        account = _id(call.arguments.get("account_id"))
        person = _id(call.arguments.get("person_id"))
        reason = ""
        if recall is None or consent is None:
            reason = _NOT_HERE
        elif account is None or person is None:
            reason = _NO_PERSON
        elif not await consent.granted(ctx, person):
            reason = _NO_CONSENT
        if reason:
            return ToolResult(call_id=call.id, ok=False, refused=True, refusal_reason=reason)
        question = str(call.arguments.get("question") or "").strip()[:_QUESTION_CHARS]
        found = await recall.recall(
            ctx, account, person, question, datetime.now(timezone.utc), "UTC")
        block = await recall.as_fenced(ctx, found, ctx.locale)
        return ToolResult(call_id=call.id, ok=True, content=block.text)
