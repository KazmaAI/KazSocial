"""Outbound HTTP: pinned to checked addresses, optionally through an egress proxy."""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import AddressVerdict, HttpClientPort, OutboundRequest, OutboundResponse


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
