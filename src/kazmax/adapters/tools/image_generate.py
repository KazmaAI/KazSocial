"""Making pictures for posts.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazmax.core.context import Context
from kazmax.ports.base import Adapter
from kazmax.ports.tools import ToolCall, ToolPort, ToolResult, ToolSpec


class ImageGenerateTool(Adapter, ToolPort):
    """Make a picture. Stub: every method raises NotWired.

    The tenant's image generation route (an ImageGenerationPort given by wiring); every picture goes
    to a person before it is posted. Tier: gated.
    """

    option_id = "tool.image_generate"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
