"""Sign in with X through OAuth 2.0 with PKCE."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
from collections.abc import Mapping
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, DeliveryUnknown, KazSocialError,
    PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, ReplyWindow,
)
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAppId, XAuthAttemptId, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort,
    XSecretRef, XTokenGrant, XUser, XUserRef,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, OutboundResponse, SecretRef, SecretRefId, SecretValue,
)
from kazsocial.modules.storage.ports import RouteKind

_AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
_TOKEN_URL = "https://api.x.com/2/oauth2/token"
_REVOKE_URL = "https://api.x.com/2/oauth2/revoke"
_ME_URL = "https://api.x.com/2/users/me?user.fields=protected,verified_type"
#: The only addresses the account's token is given out for.
_API = "https://api.x.com/"
#: Needed to read who signed in, and to stay signed in past two hours.
_REQUIRED_SCOPES = frozenset({"tweet.read", "users.read", "offline.access"})
_SCOPE = re.compile(r"[a-z]+(\.[a-z]+)+")
_ATTEMPT_LIFE = timedelta(minutes=10)
_STATE_MAX = 500  # X's own limit
_EARLY = timedelta(seconds=60)

_BAD_STATE = (
    "This sign-in link expired or was already used. Start again. "
    "انتهت صلاحية رابط تسجيل الدخول أو استُعمل من قبل. ابدأ من جديد."
)
_SIGN_IN_AGAIN = "Sign in with X again. سجّل الدخول عبر X من جديد."
_BUSY = (
    "This account's tokens are being changed. Try again shortly. "
    "رموز هذا الحساب قيد التغيير. حاول بعد قليل."
)
_UNKNOWN = "X's answer could not be read. تعذرت قراءة رد X."
_BAD_APP = (
    "X refused the developer app's credentials, or the app is not ready for sign-in. "
    "رفض X بيانات تطبيق المطوّر، أو أن التطبيق غير جاهز لتسجيل الدخول."
)


def _digest(state: str) -> bytes:
    return hashlib.sha256(state.encode("utf-8")).digest()


def _ref(ref_id: object) -> SecretRef:
    return SecretRef(SecretRefId(ref_id if isinstance(ref_id, UUID) else UUID(str(ref_id))))


def _member(ctx: Context) -> UUID | None:
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


def _json(response: OutboundResponse) -> dict:
    try:
        found = json.loads(response.body)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _tokens(response: OutboundResponse) -> tuple[str, str, frozenset[str], datetime] | None:
    """(access, refresh, scopes, expiry) from X's token answer, or None when it is not whole."""
    data = _json(response)
    access, refresh, life = data.get("access_token"), data.get("refresh_token"), data.get("expires_in")
    scope = data.get("scope", "")
    if not (isinstance(access, str) and access and isinstance(refresh, str) and refresh
            and type(life) is int and 0 < life < 10**8 and isinstance(scope, str)):
        return None
    expires = datetime.now(timezone.utc) + timedelta(seconds=life)
    return access, refresh, frozenset(scope.split()), expires


class OAuth2PkceAuth(Adapter, XAuthPort):
    """OAuth 2.0 authorization code with PKCE (RFC 6749, RFC 7636).

    Access tokens last two hours; with ``offline.access`` X issues a refresh
    token and replaces it at each use. The OAuth 1.0a and app-only methods are
    other options' and are not wired here.

    Config: ``database``, ``secrets``, ``http`` (the pinned client, the one
    seam every call leaves through), ``store`` (conversations' accounts) and
    ``routes`` (the organisation of a returning ``state``).

    XDK 0.19.0's ``oauth2_auth`` is not used: its exchange and refresh call
    ``requests.post`` with no session to pin and no timeout, and put X's answer
    body in the error.
    """

    option_id = "x.auth.oauth2_pkce"

    def _part(self, name: str):
        found = self.config.get(name)
        if found is None:
            raise ConfigError(
                f"Signing in with X has no '{name}'. تسجيل الدخول عبر X ينقصه '{name}'."
            )
        return found

    # -- XAuthPort ---------------------------------------------------------

    @tenantless
    async def parse_callback(self, query: Mapping[str, str]) -> XAuthCallback:
        def text(name: str, limit: int) -> str:
            value = query.get(name)
            return value if isinstance(value, str) and len(value) <= limit else ""

        return XAuthCallback(
            state=text("state", _STATE_MAX), code=text("code", 2048),
            error=text("error", 100), error_description=text("error_description", 500),
        )

    @tenantless
    async def attempt_tenant(self, state: str) -> TenantId | None:
        database, routes = self._part("database"), self._part("routes")
        if not state or len(state) > _STATE_MAX:
            return None
        tenant = await routes.resolve(RouteKind.NETWORK_AUTH_STATE, _digest(state).hex())
        if tenant is None:
            return None
        ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="x.sign_in")

        async def work(session):
            return await session.fetch_value(
                "select 1 from x_auth_attempts where tenant_id = %s and state_hash = %s "
                "and kind = 'oauth2_pkce' and status = 'pending' and expires_at > now()",
                (tenant, _digest(state)),
            )

        return None if await database.transaction(ctx, work) is None else tenant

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
        *, account_id: XAccountId | None = None,
    ) -> XAuthorizationStart:
        """*account_id*: signing in again to that account; another X account is then refused."""
        database, vault, routes = self._part("database"), self._part("secrets"), self._part("routes")
        workspace = ctx.require_workspace()
        app = await self._app(ctx, app_id)
        if redirect_uri not in (app["callback_urls"] or ()):
            raise PolicyRefused(
                "That callback address is not one the app lists. "
                "عنوان العودة هذا ليس من عناوين التطبيق.",
                policy_id="x.auth.oauth2_pkce",
            )
        asked = frozenset(scopes) | _REQUIRED_SCOPES
        if any(not _SCOPE.fullmatch(scope) for scope in asked):
            raise PolicyRefused(
                "A permission name is not valid. اسم إذن غير صحيح.", policy_id="x.auth.oauth2_pkce",
            )
        if account_id is not None:
            await self._account(ctx, account_id)
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        attempt_id, expires = XAuthAttemptId(new_id()), datetime.now(timezone.utc) + _ATTEMPT_LIFE
        held = await vault.put(
            ctx, f"x.pkce.{attempt_id}", SecretValue(verifier), purpose="x.oauth2.pkce_verifier")

        async def work(session):
            await session.execute(
                "insert into x_auth_attempts (id, tenant_id, x_app_id, workspace_id, kind, "
                "state_hash, pkce_verifier_ref_id, redirect_uri, requested_scopes, initiated_by, "
                "x_account_id, expires_at) "
                "values (%s, %s, %s, %s, 'oauth2_pkce', %s, %s, %s, %s, %s, %s, %s)",
                (attempt_id, ctx.tenant_id, app_id, workspace, _digest(state), held.id,
                 redirect_uri, sorted(asked), _member(ctx), account_id, expires),
            )

        await database.transaction(ctx, work)
        await routes.add(ctx, RouteKind.NETWORK_AUTH_STATE, _digest(state).hex())
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        query = urlencode({
            "response_type": "code", "client_id": app["client_id"], "redirect_uri": redirect_uri,
            "scope": " ".join(sorted(asked)), "state": state,
            "code_challenge": challenge.decode("ascii").rstrip("="), "code_challenge_method": "S256",
        }, quote_via=quote)
        return XAuthorizationStart(
            f"{_AUTHORIZE_URL}?{query}", state, attempt_id, XAuthKind.OAUTH2_USER, expires)

    async def oauth2_exchange(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        database, vault, routes = self._part("database"), self._part("secrets"), self._part("routes")
        self._part("store")
        self._part("http")
        digest = _digest(callback.state)

        async def claim(session):
            # One update: of two callbacks with one state, one gets the row.
            return await session.fetch_one(
                "update x_auth_attempts set status = 'completed', completed_at = now() "
                "where tenant_id = %s and state_hash = %s and kind = 'oauth2_pkce' "
                "and status = 'pending' and expires_at > now() "
                "returning id, x_app_id, workspace_id, pkce_verifier_ref_id, redirect_uri, "
                "initiated_by, x_account_id",
                (ctx.tenant_id, digest),
            )

        attempt = await database.transaction(ctx, claim) if callback.state else None
        if attempt is None:
            raise PolicyRefused(_BAD_STATE, policy_id="x.auth.oauth2_pkce")
        try:
            return await self._finish(ctx, callback, attempt)
        except BaseException as exc:
            code = exc.code if isinstance(exc, KazSocialError) else "failed"

            async def failed(session):
                await session.execute(
                    "update x_auth_attempts set status = 'failed', error_code = %s "
                    "where tenant_id = %s and id = %s",
                    (code, ctx.tenant_id, attempt["id"]),
                )

            await database.transaction(ctx, failed)
            raise
        finally:
            await routes.remove(ctx, RouteKind.NETWORK_AUTH_STATE, digest.hex())
            if attempt["pkce_verifier_ref_id"] is not None:
                await vault.delete(ctx, _ref(attempt["pkce_verifier_ref_id"]))

    async def _finish(self, ctx: Context, callback: XAuthCallback, attempt: Mapping) -> XTokenGrant:
        database, vault, accounts = self._part("database"), self._part("secrets"), self._part("store")
        if (callback.error or not callback.code or attempt["workspace_id"] is None
                or attempt["pkce_verifier_ref_id"] is None):
            raise PolicyRefused(
                "X did not approve this sign-in. لم يوافق X على تسجيل الدخول هذا.",
                policy_id="x.auth.oauth2_pkce",
            )
        app = await self._app(ctx, XAppId(attempt["x_app_id"]))
        verifier = await vault.resolve(ctx, _ref(attempt["pkce_verifier_ref_id"]))
        response = await self._form(ctx, app, _TOKEN_URL, {
            "grant_type": "authorization_code", "code": callback.code,
            "redirect_uri": attempt["redirect_uri"], "code_verifier": verifier.reveal(),
        })
        granted = _tokens(response) if response.status == 200 else None
        if granted is None:
            if 400 <= response.status < 500:
                raise RefusedBeforeEffect(
                    "X refused the sign-in code. Start again. رفض X رمز الدخول. ابدأ من جديد.",
                    reason="x_refused_code",
                )
            raise DeliveryUnknown(_UNKNOWN)
        access, refresh, scopes, expires = granted
        user = await self._me(ctx, f"Bearer {access}")
        wanted = attempt["x_account_id"]
        if wanted is not None:
            known = await accounts.get_account(ctx, ConnectedAccountId(wanted))
            if known.external_id != user.id:
                raise PolicyRefused(
                    "You signed in as a different X account. Sign in as the one you are renewing. "
                    "دخلت بحساب X مختلف. ادخل بالحساب الذي تجدده.",
                    policy_id="x.auth.oauth2_pkce",
                )
        fresh = await self._keep(ctx, access, refresh)
        old: list[UUID] = []

        async def work(session):
            # First: it takes the platform account's lock before any other.
            account_id = await accounts.save_account(ctx, ConnectedAccount(
                id=ConnectedAccountId(new_id()), workspace_id=attempt["workspace_id"],
                network=NetworkId("x.network"), external_id=str(user.id), handle=user.username,
                display_name=user.name, status=AccountStatus.CONNECTED,
                connected_at=datetime.now(timezone.utc),
                reply_window=ReplyWindow.NONE,  # X states no time limit
            ))
            await session.execute(
                "insert into x_account_details (id, tenant_id, network, x_app_id, auth_kind, "
                "scopes, connected_by, verified_type, protected) "
                "values (%s, %s, 'x.network', %s, 'oauth2_pkce', %s, %s, %s, %s) "
                "on conflict (id) do update set x_app_id = excluded.x_app_id, "
                "auth_kind = excluded.auth_kind, scopes = excluded.scopes, "
                "connected_by = excluded.connected_by, verified_type = excluded.verified_type, "
                "protected = excluded.protected, x_status = '', disconnected_at = null",
                (account_id, ctx.tenant_id, attempt["x_app_id"], sorted(scopes),
                 attempt["initiated_by"], user.verified_type, user.protected),
            )
            for kind, ref, life in (("oauth2_access", fresh[0], expires),
                                    ("oauth2_refresh", fresh[1], None)):
                before = await session.fetch_value(
                    "select secret_ref_id from x_tokens where tenant_id = %s "
                    "and x_account_id = %s and kind = %s for update",
                    (ctx.tenant_id, account_id, kind),
                )
                if before is not None:
                    old.append(before)
                await session.execute(
                    "insert into x_tokens (id, tenant_id, x_account_id, kind, secret_ref_id, "
                    "scopes, expires_at) values (%s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (tenant_id, x_account_id, kind) do update set "
                    "secret_ref_id = excluded.secret_ref_id, scopes = excluded.scopes, "
                    "expires_at = excluded.expires_at, failure_count = 0, "
                    "last_failure_code = null, revoked_at = null",
                    (new_id(), ctx.tenant_id, account_id, kind, ref.id, sorted(scopes), life),
                )
            await session.execute(
                "update x_auth_attempts set x_account_id = %s where tenant_id = %s and id = %s",
                (account_id, ctx.tenant_id, attempt["id"]),
            )

        try:
            await database.transaction(ctx, work)
        except BaseException:
            await self._drop(ctx, [ref.id for ref in fresh])
            raise
        await self._drop(ctx, old)
        return XTokenGrant(
            XAuthKind.OAUTH2_USER, XSecretRef(fresh[0].uri()), x_user=user.id,
            username=user.username, refresh_ref=XSecretRef(fresh[1].uri()), scopes=scopes,
            expires_at=expires,
        )

    async def oauth2_refresh(self, ctx: Context, account_id: XAccountId) -> XTokenGrant:
        seen = await self._token(ctx, account_id, "oauth2_refresh")
        async with self._lock(ctx, account_id):
            account, details = await self._usable(ctx, account_id)
            held = await self._token(ctx, account_id, "oauth2_refresh")
            if held is None or held["revoked_at"] is not None:
                raise CredentialsRefused(_SIGN_IN_AGAIN)
            if seen is not None and seen["secret_ref_id"] != held["secret_ref_id"]:
                # Refreshed while this call waited: the new tokens are the answer.
                access = await self._token(ctx, account_id, "oauth2_access")
                return XTokenGrant(
                    XAuthKind.OAUTH2_USER, XSecretRef(_ref(access["secret_ref_id"]).uri()),
                    x_user=XUserRef(account.external_id), username=account.handle,
                    refresh_ref=XSecretRef(_ref(held["secret_ref_id"]).uri()),
                    scopes=frozenset(access["scopes"] or ()), expires_at=access["expires_at"],
                )
            return await self._spend(ctx, account, details, held["secret_ref_id"])

    async def _spend(self, ctx: Context, account, details: Mapping, old_ref: UUID) -> XTokenGrant:
        """Use the refresh token once. Its row says it is out until the answer is saved."""
        database, vault = self._part("database"), self._part("secrets")
        account_id = XAccountId(account.id)

        async def claim(session):
            # The lock between processes: one update takes the row, or none does.
            return await session.execute(
                "update x_tokens set last_failure_code = 'in_flight' where tenant_id = %s "
                "and x_account_id = %s and kind = 'oauth2_refresh' and secret_ref_id = %s "
                "and last_failure_code is null",
                (ctx.tenant_id, account_id, old_ref),
            )

        async def release(session):
            await session.execute(
                "update x_tokens set last_failure_code = null where tenant_id = %s "
                "and x_account_id = %s and kind = 'oauth2_refresh' and secret_ref_id = %s",
                (ctx.tenant_id, account_id, old_ref),
            )

        if not await database.transaction(ctx, claim):
            async def why(session):
                return await session.fetch_one(
                    "select last_failure_code, "
                    "(updated_at < now() - interval '5 minutes') as stale from x_tokens "
                    "where tenant_id = %s and x_account_id = %s and kind = 'oauth2_refresh'",
                    (ctx.tenant_id, account_id),
                )

            row = await database.transaction(ctx, why)
            if row is not None and row["last_failure_code"] == "in_flight" and not row["stale"]:
                raise RefusedBeforeEffect(_BUSY, reason="refresh_in_progress")
            # A process died with the request out, or an answer was lost.
            await self._needs_sign_in(ctx, account_id)
            raise CredentialsRefused(_SIGN_IN_AGAIN)

        try:
            app = await self._app(ctx, XAppId(details["x_app_id"]))
            token = await vault.resolve(ctx, _ref(old_ref))
            response = await self._form(
                ctx, app, _TOKEN_URL,
                {"grant_type": "refresh_token", "refresh_token": token.reveal()},
            )
        except DeliveryUnknown:
            await self._lost(ctx, account_id, old_ref)
            raise
        except (ConfigError, RefusedBeforeEffect):  # nothing left
            await database.transaction(ctx, release)
            raise
        except BaseException:
            await self._lost(ctx, account_id, old_ref)
            raise

        granted = _tokens(response) if response.status == 200 else None
        if granted is None:
            error = _json(response).get("error")
            if response.status in (401, 403) or error in ("invalid_client", "unauthorized_client"):
                await database.transaction(ctx, release)  # the app was refused, not the token
                raise ConfigError(_BAD_APP)
            if response.status == 429:
                await database.transaction(ctx, release)
                raise RefusedBeforeEffect(_BUSY, reason="rate_limited")
            await self._lost(ctx, account_id, old_ref)
            if 400 <= response.status < 500:
                raise CredentialsRefused(_SIGN_IN_AGAIN)
            raise DeliveryUnknown(_UNKNOWN)
        access, refresh, scopes, expires = granted
        scopes = scopes or frozenset(details["scopes"] or ())
        replaced: list[UUID] = [old_ref]
        try:
            fresh = await self._keep(ctx, access, refresh)

            async def save(session):
                changed = await session.execute(
                    "update x_tokens set secret_ref_id = %s, refreshed_at = now(), "
                    "last_failure_code = null where tenant_id = %s and x_account_id = %s "
                    "and kind = 'oauth2_refresh' and secret_ref_id = %s",
                    (fresh[1].id, ctx.tenant_id, account_id, old_ref),
                )
                if not changed:  # a new sign-in replaced the tokens: its own stand
                    return False
                before = await session.fetch_value(
                    "select secret_ref_id from x_tokens where tenant_id = %s "
                    "and x_account_id = %s and kind = %s for update",
                    (ctx.tenant_id, account_id, "oauth2_access"),
                )
                if before is not None:
                    replaced.append(before)
                await session.execute(
                    "update x_tokens set secret_ref_id = %s, expires_at = %s, refreshed_at = now() "
                    "where tenant_id = %s and x_account_id = %s and kind = 'oauth2_access'",
                    (fresh[0].id, expires, ctx.tenant_id, account_id),
                )
                return True

            saved = await database.transaction(ctx, save)
        except BaseException:
            # X may have replaced the token and it is not kept.
            await self._lost(ctx, account_id, old_ref)
            raise
        if not saved:
            await self._drop(ctx, [ref.id for ref in fresh])
            raise RefusedBeforeEffect(_BUSY, reason="signed_in_again")
        await self._drop(ctx, replaced)
        return XTokenGrant(
            XAuthKind.OAUTH2_USER, XSecretRef(fresh[0].uri()),
            x_user=XUserRef(account.external_id), username=account.handle,
            refresh_ref=XSecretRef(fresh[1].uri()), scopes=scopes, expires_at=expires,
        )

    async def oauth2_revoke(self, ctx: Context, account_id: XAccountId) -> None:
        database, vault = self._part("database"), self._part("secrets")
        async with self._lock(ctx, account_id):
            details = await self._account(ctx, account_id)
            held = await self._token(ctx, account_id, "oauth2_refresh")
            access = await self._token(ctx, account_id, "oauth2_access")
            live = [row for row in (held, access) if row is not None and row["revoked_at"] is None]
            if not live:
                return
            app = await self._app(ctx, XAppId(details["x_app_id"]))

            async def claim(session):
                return await session.execute(
                    "update x_tokens set last_failure_code = 'revoking' where tenant_id = %s "
                    "and x_account_id = %s and kind = 'oauth2_refresh' "
                    "and (last_failure_code is distinct from 'in_flight' "
                    "or updated_at < now() - interval '5 minutes')",
                    (ctx.tenant_id, account_id),
                )

            if held is not None and not await database.transaction(ctx, claim):
                raise RefusedBeforeEffect(_BUSY, reason="refresh_in_progress")
            # Local use stops first, whatever X answers.
            await self._needs_sign_in(ctx, account_id)
            for row in live:
                token = await vault.resolve(ctx, _ref(row["secret_ref_id"]))
                response = await self._form(ctx, app, _REVOKE_URL, {"token": token.reveal()})
                if response.status != 200:
                    if 400 <= response.status < 500:
                        raise RefusedBeforeEffect(
                            "X refused to revoke the access. رفض X إبطال الوصول.",
                            reason="x_refused_revoke",
                        )
                    raise DeliveryUnknown(_UNKNOWN)

            async def revoked(session):
                await session.execute(
                    "update x_tokens set revoked_at = now() where tenant_id = %s "
                    "and x_account_id = %s",
                    (ctx.tenant_id, account_id),
                )

            await database.transaction(ctx, revoked)
            await self._drop(ctx, [row["secret_ref_id"] for row in live])

    async def app_bearer(self, ctx: Context, app_id: XAppId) -> XSecretRef:
        self._not_wired()

    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        self._not_wired()

    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        if kind is not XAuthKind.OAUTH2_USER:
            self._not_wired()
        vault = self._part("secrets")
        if not url.startswith(_API):
            raise PolicyRefused(
                "A token is only sent to X's API. لا يُرسل الرمز إلا إلى واجهة X البرمجية.",
                policy_id="x.auth.oauth2_pkce",
            )
        await self._usable(ctx, account_id)
        row = await self._token(ctx, account_id, "oauth2_access")
        if row is None or row["revoked_at"] is not None:
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        ref = _ref(row["secret_ref_id"])
        if row["expires_at"] is None or row["expires_at"] <= datetime.now(timezone.utc) + _EARLY:
            grant = await self.oauth2_refresh(ctx, account_id)
            ref = _ref(grant.access_ref.removeprefix("secret://"))
        return f"Bearer {(await vault.resolve(ctx, ref)).reveal()}"

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        header = await self.authorization_header(
            ctx, account_id, XAuthKind.OAUTH2_USER, "GET", _ME_URL, {})
        try:
            user = await self._me(ctx, header)
        except CredentialsRefused:
            await self._needs_sign_in(ctx, account_id)
            raise
        account = await self._part("store").get_account(ctx, ConnectedAccountId(account_id))
        if user.id != account.external_id:
            await self._needs_sign_in(ctx, account_id)
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        return user

    # -- helpers -----------------------------------------------------------

    def _lock(self, ctx: Context, account_id: XAccountId) -> asyncio.Lock:
        locks = self.__dict__.setdefault("_locks", {})
        return locks.setdefault((ctx.tenant_id, account_id), asyncio.Lock())

    async def _app(self, ctx: Context, app_id: XAppId) -> Mapping:
        async def work(session):
            return await session.fetch_one(
                "select client_id, client_secret_ref_id, callback_urls, status from x_apps "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, app_id),
            )

        app = await self._part("database").transaction(ctx, work)
        if app is None or app["status"] != "active" or not app["client_id"]:
            raise ConfigError(_BAD_APP)
        return app

    async def _account(self, ctx: Context, account_id: XAccountId) -> Mapping:
        async def work(session):
            return await session.fetch_one(
                "select x_app_id, scopes, x_status from x_account_details "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            )

        details = await self._part("database").transaction(ctx, work)
        if details is None:
            raise ConfigError("The X account is not stored. حساب X غير مخزن.")
        return details

    async def _usable(self, ctx: Context, account_id: XAccountId):
        """(the shared account, X's details), refusing one that must sign in again."""
        details = await self._account(ctx, account_id)
        account = await self._part("store").get_account(ctx, ConnectedAccountId(account_id))
        if (details["x_status"] == "token_failed" or account.closed
                or account.status in (AccountStatus.NEEDS_REAUTH, AccountStatus.DISCONNECTED)):
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        return account, details

    async def _token(self, ctx: Context, account_id: XAccountId, kind: str) -> Mapping | None:
        async def work(session):
            return await session.fetch_one(
                "select secret_ref_id, scopes, expires_at, revoked_at from x_tokens "
                "where tenant_id = %s and x_account_id = %s and kind = %s",
                (ctx.tenant_id, account_id, kind),
            )

        return await self._part("database").transaction(ctx, work)

    async def _keep(self, ctx: Context, access: str, refresh: str) -> tuple[SecretRef, SecretRef]:
        vault, name = self._part("secrets"), new_id()
        first = await vault.put(
            ctx, f"x.oauth2.access.{name}", SecretValue(access), purpose="x.oauth2")
        second = await vault.put(
            ctx, f"x.oauth2.refresh.{name}", SecretValue(refresh), purpose="x.oauth2")
        return first, second

    async def _drop(self, ctx: Context, ref_ids: list[UUID]) -> None:
        """Erase secrets no row points to. A leftover one is not worth failing a sign-in for."""
        for ref_id in ref_ids:
            with suppress(Exception):
                await self._part("secrets").delete(ctx, _ref(ref_id))

    async def _lost(self, ctx: Context, account_id: XAccountId, old_ref: UUID) -> None:
        """The refresh token may be spent: never send it again."""
        async def work(session):
            return await session.execute(
                "update x_tokens set last_failure_code = 'outcome_unknown' where tenant_id = %s "
                "and x_account_id = %s and kind = 'oauth2_refresh' and secret_ref_id = %s",
                (ctx.tenant_id, account_id, old_ref),
            )

        if await self._part("database").transaction(ctx, work):
            await self._needs_sign_in(ctx, account_id)

    async def _needs_sign_in(self, ctx: Context, account_id: XAccountId) -> None:
        async def work(session):
            await session.execute(
                "update x_account_details set x_status = 'token_failed' "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            )

        await self._part("database").transaction(ctx, work)
        store = self._part("store")
        account = await store.get_account(ctx, ConnectedAccountId(account_id))
        await store.require_sign_in(ctx, ConnectedAccountId(account_id), account.connected_at)

    async def _form(
        self, ctx: Context, app: Mapping, url: str, form: dict[str, str],
    ) -> OutboundResponse:
        """One POST to X's token endpoints. Nothing is retried."""
        headers = {"content-type": "application/x-www-form-urlencoded"}
        if app["client_secret_ref_id"] is None:  # a public client names itself in the body
            form = {**form, "client_id": app["client_id"]}
        else:
            secret = await self._part("secrets").resolve(ctx, _ref(app["client_secret_ref_id"]))
            pair = f"{quote(app['client_id'], safe='')}:{quote(secret.reveal(), safe='')}"
            headers["authorization"] = "Basic " + base64.b64encode(pair.encode()).decode("ascii")
        return await self._send(ctx, OutboundRequest(
            "POST", url, headers=headers, body=urlencode(form).encode("ascii"),
            max_bytes=64 * 1024, delivers_nothing=True,
        ))

    async def _send(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        http = self._part("http")
        try:
            return await http.request(ctx, request)
        except (ConfigError, RefusedBeforeEffect):
            raise  # DeliveryNotStarted and DeliveryUnknown are ConfigError
        except Exception:
            raise DeliveryUnknown(_UNKNOWN) from None

    async def _me(self, ctx: Context, header: str) -> XUser:
        response = await self._send(ctx, OutboundRequest(
            "GET", _ME_URL, headers={"authorization": header}, max_bytes=64 * 1024,
        ))
        if response.status == 401:
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        data = _json(response).get("data") if response.status == 200 else None
        if not (isinstance(data, dict) and isinstance(data.get("id"), str) and data["id"].isdigit()
                and isinstance(data.get("username"), str) and data["username"]):
            if 400 <= response.status < 500:
                raise RefusedBeforeEffect(
                    "X did not say who signed in. لم يحدد X من سجّل الدخول.", reason="x_refused",
                )
            raise DeliveryUnknown(_UNKNOWN)
        verified = data.get("verified_type")
        return XUser(
            XUserRef(data["id"]), data["username"], name=str(data.get("name") or ""),
            protected=data.get("protected") is True,
            verified_type=verified if isinstance(verified, str) else None,
        )
