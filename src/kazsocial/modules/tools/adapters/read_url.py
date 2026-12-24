"""Reading one web page.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import FetchedPage, UrlReaderPort
from kazsocial.modules.tools.ports import ToolCall, ToolPort, ToolResult, ToolSpec


class PinnedUrlReader(Adapter, ToolPort, UrlReaderPort):
    """Read a web page. Stub: every method raises NotWired.

    An HTTP fetch pinned to a checked address (no SSRF), through the security area's pinned fetch;
    port from Kazma's security/ssrf.py, ssrf_pin.py and pinned_request.py; main text with
    trafilatura. Tier: safe.
    """

    option_id = "tool.read_url.pinned"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        self._not_wired()


class BrowserUrlReader(Adapter, ToolPort, UrlReaderPort):
    """Read a web page in a browser. Stub: every method raises NotWired.

    Headless Chromium (Playwright) in the sandbox, for pages built by scripts, behind the same
    egress pin. Tier: gated.
    """

    option_id = "tool.read_url.browser"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        self._not_wired()


class FirecrawlUrlReader(Adapter, ToolPort, UrlReaderPort):
    """Read a web page with Firecrawl. Stub: every method raises NotWired.

    The Firecrawl scrape API (cloud or self-hosted); the page goes to a third party. Tier: gated.
    """

    option_id = "tool.read_url.firecrawl"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        self._not_wired()
