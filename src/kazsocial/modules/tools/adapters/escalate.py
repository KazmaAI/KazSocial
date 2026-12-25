"""Handing a conversation to a person.

The call marks the run: its draft then needs a person. It raises no escalation
record and sends nothing.
"""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.governor.ports import ToolTier
from kazsocial.modules.tools.ports import ToolCall, ToolEffect, ToolPort, ToolResult, ToolSpec

_HANDED = "A person will look at this draft. سيراجع شخصٌ هذه المسودة."


class EscalateTool(Adapter, ToolPort):
    """Hand to a person. Tier: safe."""

    option_id = "tool.escalate"

    async def describe(self, ctx: Context) -> ToolSpec:
        return ToolSpec(
            name="hand_to_person",
            title=B("Hand to a person", "الإحالة إلى شخص"),
            description="Ask for a person to look, when the message needs one.",
            parameters={
                "type": "object", "properties": {"reason": {"type": "string"}},
                "additionalProperties": False,
            },
            tier=ToolTier.SAFE, effect=ToolEffect.READ_ONLY, option_id=self.option_id,
            returns_outside_text=False,
        )

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        return ToolResult(call_id=call.id, ok=True, content=_HANDED, data={"handoff": True})
