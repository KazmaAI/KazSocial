"""Outbound HTTP: pinned to checked addresses, optionally through an egress proxy."""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import (
    AddressVerdict,
    FetchedPage,
    HttpClientPort,
    OutboundRequest,
    OutboundResponse,
    UrlReaderPort,
)


class PinnedHttpClient(Adapter, HttpClientPort):
    """HTTP client pinned to checked addresses. Stub: every method raises NotWired.

    httpx with a transport that connects to the validated address while keeping Host and SNI; every A and
    AAAA record checked; redirects never followed blindly; no ambient proxy; bounded bodies.
    """

    option_id = "security.http.pinned"

    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def stream(self, ctx: Context, request: OutboundRequest) -> AsyncIterator[bytes]:
        self._not_wired()

    async def fetch_public(self, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def check_address(self, url: str, *, allow_private: bool = False) -> AddressVerdict:
        self._not_wired()


class EgressProxyHttpClient(Adapter, HttpClientPort):
    """HTTP through an egress proxy. Stub: every method raises NotWired.

    httpx through the organisation's forward proxy (CONNECT); addresses are checked before the proxy is
    asked, and the proxy's own policy applies after.
    """

    option_id = "security.http.egress_proxy"

    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def stream(self, ctx: Context, request: OutboundRequest) -> AsyncIterator[bytes]:
        self._not_wired()

    async def fetch_public(self, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def check_address(self, url: str, *, allow_private: bool = False) -> AddressVerdict:
        self._not_wired()


class PinnedPageReader(Adapter, UrlReaderPort):
    """One web page's main text, read through the pinned HTTP client. Stub: raises NotWired.

    What knowledge ingestion uses; the tools that read a page for the agent wrap a reader too.
    """

    option_id = "security.read_url.pinned"

    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        self._not_wired()
