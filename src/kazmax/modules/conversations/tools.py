"""Tools every network needs. Each one works on any network. Nothing is wired."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired


class ReadConversationTool:
    """Read one conversation on whatever network it belongs to."""

    option_id = "conversations.tool.read"

    async def read(self, ctx: Context, thread_id: str) -> None:
        """The messages of one thread. The network is the thread's own."""
        not_wired("conversations.tool.read")


class LookupPersonTool:
    """Look up a person this organisation already knows, on any network."""

    option_id = "conversations.tool.person"

    async def lookup(self, ctx: Context, person_id: str) -> None:
        """The person row. It does not call a network."""
        not_wired("conversations.tool.person")


class DraftReplyTool:
    """Open a draft reply on any network. It does not send."""

    option_id = "conversations.tool.draft_reply"

    async def draft(self, ctx: Context, interaction_id: str) -> None:
        """A draft for one interaction."""
        not_wired("conversations.tool.draft_reply")


class SearchOwnPostsTool:
    """Search posts this organisation published, on any network."""

    option_id = "conversations.tool.search_posts"

    async def search(self, ctx: Context, query: str) -> None:
        """Publications, not a network's search."""
        not_wired("conversations.tool.search_posts")
