"""Tools every network needs. Each one works on any network. Nothing is wired.

Text that a person wrote is ``FencedText``. It is never stored as something
the organisation said. The ids are conversations' own types.
"""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class ReadConversationTool(Adapter, ToolPort):
    """Read one conversation. Stub.

    ``thread_id`` is a ``ConversationId``. The messages come back as
    ``FencedText`` inside the ``ToolResult``.
    """

    option_id = "tool.read"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class LookupPersonTool(Adapter, ToolPort):
    """Look up a person this organisation already knows. Stub.

    ``person_id`` is a ``NetworkPersonId``. Profile text is ``FencedText``
    with source ``network_profile``. It does not call a network.
    """

    option_id = "tool.person"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class DraftReplyTool(Adapter, ToolPort):
    """Open a draft reply. Stub. It does not send.

    ``interaction_id`` is an ``InteractionId``. The result carries the
    ``DraftId``. Text the person wrote stays ``FencedText``.
    """

    option_id = "tool.draft_reply"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()


class SearchOwnPostsTool(Adapter, ToolPort):
    """Search posts this organisation published, on any network. Stub.

    ``query`` is the search text. Each hit is ``FencedText`` with source
    ``network_post``.
    """

    option_id = "tool.search_posts"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()
