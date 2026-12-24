"""The app-only bearer token (OAuth 2.0 client credentials)."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort, XSecretRef, XTokenGrant,
    XUser,
)


class AppBearerAuth(Adapter, XAuthPort):
    """App-only bearer token. Stub: every method raises NotWired.

    POST https://api.x.com/oauth2/token with ``grant_type=client_credentials``, and
    https://api.x.com/oauth2/invalidate_token. For reads, streams and compliance
    that act as the app, not as a user.
    """

    option_id = "x.auth.app_bearer"

    # -- XAuthPort ---------------------------------------------------------

    @tenantless
    async def parse_callback(self, query: Mapping[str, str]) -> XAuthCallback:
        self._not_wired()

    @tenantless
    async def attempt_tenant(self, state: str) -> TenantId | None:
        self._not_wired()

    async def oauth1_request_token(
        self, ctx: Context, app_id: XAppId, callback_url: str,
    ) -> XAuthorizationStart:
        self._not_wired()

    async def oauth1_access_token(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        self._not_wired()

    async def oauth1_sign(
        self, ctx: Context, account_id: XAccountId, method: str, url: str, params: Mapping[str, str],
    ) -> str:
        self._not_wired()

    async def oauth2_authorize(
        self, ctx: Context, app_id: XAppId, redirect_uri: str, scopes: frozenset[str],
    ) -> XAuthorizationStart:
        self._not_wired()

    async def oauth2_exchange(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        self._not_wired()

    async def oauth2_refresh(self, ctx: Context, account_id: XAccountId) -> XTokenGrant:
        self._not_wired()

    async def oauth2_revoke(self, ctx: Context, account_id: XAccountId) -> None:
        self._not_wired()

    async def app_bearer(self, ctx: Context, app_id: XAppId) -> XSecretRef:
        self._not_wired()

    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        self._not_wired()

    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        self._not_wired()

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        self._not_wired()
