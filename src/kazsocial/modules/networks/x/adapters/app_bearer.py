"""The app-only bearer token (OAuth 2.0 client credentials)."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from urllib.parse import quote, urlencode

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError, DeliveryUnknown, PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XAppRecord, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort,
    XSecretRef, XTokenGrant, XUser,
)
from kazsocial.modules.security.ports import SecretValue, parse_secret_uri

_TOKEN_URL = "https://api.x.com/oauth2/token"
_INVALIDATE_URL = "https://api.x.com/oauth2/invalidate_token"
#: The only addresses the app's token is given out for.
_API = "https://api.x.com/"
_TIMEOUT = 30.0
_UNKNOWN = "X's answer could not be read. تعذرت قراءة رد X."
_BAD_APP = (
    "X refused the developer app's keys, or the app is not ready. "
    "رفض X مفاتيح تطبيق المطوّر، أو أن التطبيق غير جاهز."
)


class AppBearerAuth(Adapter, XAuthPort):
    """App-only bearer token, for reads, streams and compliance that act as the app.

    POST https://api.x.com/oauth2/token with ``grant_type=client_credentials``,
    and https://api.x.com/oauth2/invalidate_token. There is no user here, so the
    sign-in methods are not wired.

    **The SDK has no method** for either address, so each is one POST over the
    session of the SDK client the injected factory gives.

    Config: ``database``, ``secrets``, ``records`` (``XAccountRecordsPort``) and
    ``xdk_client``, the same seam as ``x.auth.oauth2_pkce``:
    ``xdk_client(ctx, *, access_token="", delivers_nothing=False)`` gives a new
    ``xdk.Client`` with ``max_retries=0`` and KazSocial's transport mounted.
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
        records = self._part("records")
        app = await self._app(ctx, app_id)
        if app.bearer_ref is not None:
            return app.bearer_ref
        status, data = await self._post(ctx, app, _TOKEN_URL, "grant_type=client_credentials")
        token = data.get("access_token")
        if status != 200 or data.get("token_type") != "bearer" or not isinstance(token, str) or not token:
            self._refuse(status)
        held = await vault.put(
            ctx, f"x.app_bearer.{new_id()}", SecretValue(token), purpose="x.app_bearer")

        async def work(session):
            await self._locked(session, ctx, app_id)
            now = await self._app(ctx, app_id)
            if now.bearer_ref is not None:  # another call stored one first
                return now.bearer_ref
            await records.save_app(ctx, replace(now, bearer_ref=XSecretRef(held.uri())))
            return XSecretRef(held.uri())

        kept = await database.transaction(ctx, work)
        if kept != held.uri():
            await vault.delete(ctx, held)
        return kept

    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        database, vault = self._part("database"), self._part("secrets")
        records = self._part("records")
        app = await self._app(ctx, app_id)
        ref = app.bearer_ref
        if ref is None:
            return
        token = await vault.resolve(ctx, parse_secret_uri(ref))
        # X's tokens arrive percent-encoded; form encoding sends those characters unchanged.
        body = urlencode({"access_token": token.reveal()})
        status, _data = await self._post(ctx, app, _INVALIDATE_URL, body)
        if status != 200:
            self._refuse(status)

        async def work(session):
            await self._locked(session, ctx, app_id)
            now = await self._app(ctx, app_id)
            if now.bearer_ref == ref:
                await records.save_app(ctx, replace(now, bearer_ref=None))

        await database.transaction(ctx, work)
        await vault.delete(ctx, parse_secret_uri(ref))

    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        if kind is not XAuthKind.APP:
            self._not_wired()
        vault, records = self._part("secrets"), self._part("records")
        if not url.startswith(_API):
            raise PolicyRefused(
                "A token is only sent to X's API. لا يُرسل الرمز إلا إلى واجهة X البرمجية.",
                policy_id="x.auth.app_bearer",
            )
        details = await records.get_account(ctx, account_id)
        if details is None:
            raise ConfigError("The X account is not stored. حساب X غير مخزن.")
        ref = await self.app_bearer(ctx, details.x_app_id)
        return f"Bearer {(await vault.resolve(ctx, parse_secret_uri(ref))).reveal()}"

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        self._not_wired()

    # -- helpers -----------------------------------------------------------

    async def _app(self, ctx: Context, app_id: XAppId) -> XAppRecord:
        app = await self._part("records").get_app(ctx, app_id)
        if app is None:
            raise ConfigError(_BAD_APP)
        return app

    async def _locked(self, session, ctx: Context, app_id: XAppId) -> None:
        """One change of an app's token at a time, until commit."""
        await session.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"kazsocial-x-bearer:{ctx.tenant_id}:{app_id}",),
        )

    async def _post(
        self, ctx: Context, app: XAppRecord, url: str, body: str,
    ) -> tuple[int, dict]:
        """One POST with the app's keys as Basic credentials. Nothing is retried."""
        vault = self._part("secrets")
        if app.consumer_key_ref is None or app.consumer_secret_ref is None:
            raise ConfigError(_BAD_APP)
        key = await vault.resolve(ctx, parse_secret_uri(app.consumer_key_ref))
        secret = await vault.resolve(ctx, parse_secret_uri(app.consumer_secret_ref))
        client = self._part("xdk_client")(ctx, delivers_nothing=True)
        try:
            response = await asyncio.to_thread(
                client.session.post, url, data=body,
                auth=(quote(key.reveal(), safe=""), quote(secret.reveal(), safe="")),
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
                timeout=_TIMEOUT, allow_redirects=False)
        except (ConfigError, RefusedBeforeEffect):
            raise
        except Exception:
            raise DeliveryUnknown(_UNKNOWN) from None
        finally:
            client.session.close()
        try:
            data = response.json()
        except ValueError:
            data = None
        return response.status_code, data if isinstance(data, dict) else {}

    @staticmethod
    def _refuse(status: int) -> None:
        if 400 <= status < 500:
            raise RefusedBeforeEffect(_BAD_APP, reason="x_refused_app")
        raise DeliveryUnknown(_UNKNOWN)
