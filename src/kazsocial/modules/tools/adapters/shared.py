"""Tools every network needs. Each one works on any network. Only reading a conversation is wired.

Text that a person wrote is ``FencedText``. It is never stored as something
the organisation said. The ids are conversations' own types.
"""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.governor.ports import ToolTier
from kazsocial.modules.tools.ports import ToolCall, ToolEffect, ToolPort, ToolResult, ToolSpec

_LOOKED_AT = 50
_LINE_CHARS = 500
_ALL_CHARS = 3500
_NO_THREAD = "There is no conversation to read. لا توجد محادثة للقراءة."


def _id(value: object) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


class ReadConversationTool(Adapter, ToolPort):
    """Read the conversation the run is about, over the store given as ``store``.

    It reads the account's latest interactions and keeps those of that one
    conversation, oldest first. It changes nothing and calls no network. The
    account and the conversation come from the run, not from the model. Tier: safe.
    """

    option_id = "tool.read"

    async def describe(self, ctx: Context) -> ToolSpec:
        return ToolSpec(
            name="read_conversation",
            title=B("Read the conversation", "قراءة المحادثة"),
            description="Read what was said so far in this conversation.",
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            tier=ToolTier.SAFE, effect=ToolEffect.READ_ONLY, option_id=self.option_id,
        )

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        store = self.config.get("store")
        account = _id(call.arguments.get("account_id"))
        conversation = _id(call.arguments.get("conversation_id"))
        if store is None or account is None or conversation is None:
            return ToolResult(call_id=call.id, ok=False, refused=True, refusal_reason=_NO_THREAD)
        thread = await store.get_conversation(ctx, conversation)
        if thread.account_id != account:
            return ToolResult(call_id=call.id, ok=False, refused=True, refusal_reason=_NO_THREAD)
        page = await store.interactions(ctx, account, PageRequest(limit=_LOOKED_AT), frozenset())
        lines: list[str] = []
        length = 0
        for item in page.items:  # newest first: the newest are kept
            if item.conversation_id != conversation or item.unreadable:
                continue
            line = " ".join(item.text.split())[:_LINE_CHARS]
            if not line or length + len(line) > _ALL_CHARS:
                continue
            lines.append(line)
            length += len(line)
        content = "\n".join(f"- {line}" for line in reversed(lines))
        return ToolResult(call_id=call.id, ok=True, content=content or "Nothing yet. لا شيء بعد.")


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
