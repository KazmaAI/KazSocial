"""The app-only bearer token (OAuth 2.0 client credentials)."""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from urllib.parse import quote, urlencode
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError, DeliveryUnknown, PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort, XSecretRef, XTokenGrant,
    XUser,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, SecretRef, SecretRefId, SecretValue,
)

_TOKEN_URL = "https://api.x.com/oauth2/token"
_INVALIDATE_URL = "https://api.x.com/oauth2/invalidate_token"
#: The only addresses the app's token is given out for.
_API = "https://api.x.com/"
_UNKNOWN = "X's answer could not be read. تعذرت قراءة رد X."
_BAD_APP = (
    "X refused the developer app's keys, or the app is not ready. "
    "رفض X مفاتيح تطبيق المطوّر، أو أن التطبيق غير جاهز."
)


def _ref(ref_id: object) -> SecretRef:
    return SecretRef(SecretRefId(ref_id if isinstance(ref_id, UUID) else UUID(str(ref_id))))


class AppBearerAuth(Adapter, XAuthPort):
    """App-only bearer token, for reads, streams and compliance that act as the app.

    POST https://api.x.com/oauth2/token with ``grant_type=client_credentials``,
    and https://api.x.com/oauth2/invalidate_token. There is no user here, so the
    sign-in methods are not wired.

    Config: ``database``, ``secrets`` and ``http`` (the pinned client, the one
    seam every call leaves through). XDK 0.19.0 has no call for either address.
    """

    option_id = "x.auth.app_bearer"

    def _part(self, name: str):
        found = self.config.get(name)
        if found is None:
            raise ConfigError(f"The app's access has no '{name}'. وصول التطبيق ينقصه '{name}'.")
        return found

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
        database, vault = self._part("database"), self._part("secrets")
        app = await self._app(ctx, app_id)
        if app["bearer_token_ref_id"] is not None:
            return XSecretRef(_ref(app["bearer_token_ref_id"]).uri())
        status, data = await self._post(ctx, app, _TOKEN_URL, b"grant_type=client_credentials")
        token = data.get("access_token")
        if status != 200 or data.get("token_type") != "bearer" or not isinstance(token, str) or not token:
            self._refuse(status)
        held = await vault.put(
            ctx, f"x.app_bearer.{new_id()}", SecretValue(token), purpose="x.app_bearer")

        async def work(session):
            stored = await session.execute(
                "update x_apps set bearer_token_ref_id = %s where tenant_id = %s and id = %s "
                "and bearer_token_ref_id is null",
                (held.id, ctx.tenant_id, app_id),
            )
            if stored:
                return held.id
            return await session.fetch_value(
                "select bearer_token_ref_id from x_apps where tenant_id = %s and id = %s",
                (ctx.tenant_id, app_id),
            )

        kept = await database.transaction(ctx, work)
        if kept != held.id:  # another call stored one first
            await vault.delete(ctx, held)
        return XSecretRef(_ref(kept).uri())

    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        database, vault = self._part("database"), self._part("secrets")
        app = await self._app(ctx, app_id)
        ref_id = app["bearer_token_ref_id"]
        if ref_id is None:
            return
        token = await vault.resolve(ctx, _ref(ref_id))
        # X's tokens arrive percent-encoded; form encoding sends those characters unchanged.
        from_vault = urlencode({"access_token": token.reveal()}).encode("ascii")
        status, _data = await self._post(ctx, app, _INVALIDATE_URL, from_vault)
        if status != 200:
            self._refuse(status)

        async def work(session):
            await session.execute(
                "update x_apps set bearer_token_ref_id = null where tenant_id = %s and id = %s "
                "and bearer_token_ref_id = %s",
                (ctx.tenant_id, app_id, ref_id),
            )

        await database.transaction(ctx, work)
        await vault.delete(ctx, _ref(ref_id))

    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        if kind is not XAuthKind.APP:
            self._not_wired()
        database, vault = self._part("database"), self._part("secrets")
        if not url.startswith(_API):
            raise PolicyRefused(
                "A token is only sent to X's API. لا يُرسل الرمز إلا إلى واجهة X البرمجية.",
                policy_id="x.auth.app_bearer",
            )

        async def work(session):
            return await session.fetch_value(
                "select x_app_id from x_account_details where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            )

        app_id = await database.transaction(ctx, work)
        if app_id is None:
            raise ConfigError("The X account is not stored. حساب X غير مخزن.")
        ref = await self.app_bearer(ctx, XAppId(app_id))
        return f"Bearer {(await vault.resolve(ctx, _ref(ref.removeprefix('secret://')))).reveal()}"

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        self._not_wired()

    # -- helpers -----------------------------------------------------------

    async def _app(self, ctx: Context, app_id: XAppId) -> Mapping:
        async def work(session):
            return await session.fetch_one(
                "select consumer_key_ref_id, consumer_secret_ref_id, bearer_token_ref_id, status "
                "from x_apps where tenant_id = %s and id = %s",
                (ctx.tenant_id, app_id),
            )

        app = await self._part("database").transaction(ctx, work)
        if app is None or app["status"] != "active":
            raise ConfigError(_BAD_APP)
        return app

    async def _post(
        self, ctx: Context, app: Mapping, url: str, body: bytes,
    ) -> tuple[int, dict]:
        """One POST with the app's keys as Basic credentials. Nothing is retried."""
        vault, http = self._part("secrets"), self._part("http")
        if app["consumer_key_ref_id"] is None or app["consumer_secret_ref_id"] is None:
            raise ConfigError(_BAD_APP)
        key = await vault.resolve(ctx, _ref(app["consumer_key_ref_id"]))
        secret = await vault.resolve(ctx, _ref(app["consumer_secret_ref_id"]))
        pair = f"{quote(key.reveal(), safe='')}:{quote(secret.reveal(), safe='')}"
        request = OutboundRequest(
            "POST", url, body=body, max_bytes=64 * 1024, delivers_nothing=True,
            headers={
                "authorization": "Basic " + base64.b64encode(pair.encode()).decode("ascii"),
                "content-type": "application/x-www-form-urlencoded;charset=UTF-8",
            },
        )
        try:
            response = await http.request(ctx, request)
        except (ConfigError, RefusedBeforeEffect):
            raise
        except Exception:
            raise DeliveryUnknown(_UNKNOWN) from None
        try:
            data = json.loads(response.body)
        except ValueError:
            data = None
        return response.status, data if isinstance(data, dict) else {}

    @staticmethod
    def _refuse(status: int) -> None:
        if 400 <= status < 500:
            raise RefusedBeforeEffect(_BAD_APP, reason="x_refused_app")
        raise DeliveryUnknown(_UNKNOWN)
