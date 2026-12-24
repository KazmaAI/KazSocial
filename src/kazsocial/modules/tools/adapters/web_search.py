"""Web search engines.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import (
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
    WebHit,
    WebSearchPort,
    WebSearchQuery,
)


class SearxngSearch(Adapter, ToolPort, WebSearchPort):
    """Web search: SearXNG. Stub: every method raises NotWired.

    A self-hosted SearXNG instance's JSON API, reached through the pinned fetch. Tier: safe.
    """

    option_id = "tool.web_search.searxng"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()


class BraveSearch(Adapter, ToolPort, WebSearchPort):
    """Web search: Brave. Stub: every method raises NotWired.

    The Brave Search API (web search endpoint). Tier: safe.
    """

    option_id = "tool.web_search.brave"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()


class BingSearch(Adapter, ToolPort, WebSearchPort):
    """Web search: Bing. Stub: every method raises NotWired.

    The Bing Web Search API. Microsoft retired it in August 2025 for new keys; Grounding with Bing
    Search through Azure AI Agent Service is its successor. Tier: safe.
    """

    option_id = "tool.web_search.bing"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()


class GooglePseSearch(Adapter, ToolPort, WebSearchPort):
    """Web search: Google Programmable Search. Stub: every method raises NotWired.

    The Custom Search JSON API with a Programmable Search Engine id. Tier: safe.
    """

    option_id = "tool.web_search.google_pse"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()


class TavilySearch(Adapter, ToolPort, WebSearchPort):
    """Web search: Tavily. Stub: every method raises NotWired.

    The Tavily Search API. Tier: safe.
    """

    option_id = "tool.web_search.tavily"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()


class ExaSearch(Adapter, ToolPort, WebSearchPort):
    """Web search: Exa. Stub: every method raises NotWired.

    The Exa search API. Tier: safe.
    """

    option_id = "tool.web_search.exa"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        self._not_wired()
