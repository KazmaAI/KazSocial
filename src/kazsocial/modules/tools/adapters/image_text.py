"""Reading the text in a picture.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class ImageTextTool(Adapter, ToolPort):
    """Read the text in a picture. Stub: every method raises NotWired.

    The knowledge area's OcrPort (given by wiring), Arabic first. Tier: safe.
    """

    option_id = "tool.image_text"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
