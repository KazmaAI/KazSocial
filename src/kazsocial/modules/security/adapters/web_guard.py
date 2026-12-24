"""The guard on inbound requests."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import ClientIdentity, Surface, WebGuardPort


class BuiltinWebGuard(Adapter, WebGuardPort):
    """Built-in request guard. Stub: every method raises NotWired.

    CSP with a nonce per response, HSTS, frame-ancestors none, strict referrer policy; double-submit CSRF
    tokens bound to the session; IP allowlists from ip_allowlists.
    """

    option_id = "security.web_guard.builtin"

    async def security_headers(self, page_kind: str, *, nonce: str) -> dict[str, str]:
        self._not_wired()

    async def issue_csrf_token(self, session_id: str) -> str:
        self._not_wired()

    async def verify_csrf(self, session_id: str, token: str, *, origin: str | None) -> bool:
        self._not_wired()

    async def client_ip(self, remote_addr: str, headers: Mapping[str, str]) -> str:
        self._not_wired()

    async def verify_client_certificate(self, headers: Mapping[str, str]) -> ClientIdentity | None:
        self._not_wired()

    async def check_ip(self, ctx: Context, ip: str, surface: Surface) -> bool:
        self._not_wired()


class ProxyAwareWebGuard(Adapter, WebGuardPort):
    """Request guard behind a reverse proxy. Stub: every method raises NotWired.

    Trusts Forwarded (RFC 7239), X-Forwarded-For and client-certificate headers only from configured proxy
    addresses (NGINX, Envoy, Traefik, Cloudflare).
    """

    option_id = "security.web_guard.behind_proxy"

    async def security_headers(self, page_kind: str, *, nonce: str) -> dict[str, str]:
        self._not_wired()

    async def issue_csrf_token(self, session_id: str) -> str:
        self._not_wired()

    async def verify_csrf(self, session_id: str, token: str, *, origin: str | None) -> bool:
        self._not_wired()

    async def client_ip(self, remote_addr: str, headers: Mapping[str, str]) -> str:
        self._not_wired()

    async def verify_client_certificate(self, headers: Mapping[str, str]) -> ClientIdentity | None:
        self._not_wired()

    async def check_ip(self, ctx: Context, ip: str, surface: Surface) -> bool:
        self._not_wired()
