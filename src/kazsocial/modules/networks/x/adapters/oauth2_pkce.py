"""Sign in with X through OAuth 2.0 with PKCE."""

from __future__ import annotations

import asyncio
import hashlib
import re
import secrets
import types
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import ActorKind, Context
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
    XAccountId, XAccountRecord, XAccountStatus, XAppId, XAppRecord, XAuthAttemptId,
    XAuthAttemptRecord, XAuthAttemptStatus, XAuthCallback, XAuthKind, XAuthorizationStart,
    XAuthPort, XRestriction, XSecretRef, XTokenGrant, XTokenId, XTokenRecord, XUser, XUserRef,
)
from kazsocial.modules.security.ports import SecretValue, parse_secret_uri

_REVOKE_URL = "https://api.x.com/2/oauth2/revoke"
_ME_URL = "https://api.x.com/2/users/me"
#: The only addresses the account's token is given out for.
_API = "https://api.x.com/"
_TIMEOUT = 30.0
#: Needed to read who signed in, and to stay signed in past two hours.
_REQUIRED_SCOPES = frozenset({"tweet.read", "users.read", "offline.access"})
_SCOPE = re.compile(r"[a-z]+(\.[a-z]+)+")
_ATTEMPT_LIFE = timedelta(minutes=10)
_STATE_MAX = 500  # X's own limit
_EARLY = timedelta(seconds=60)
#: How long a refresh token that is out may still be on its way back.
_IN_FLIGHT = timedelta(minutes=5)

_BAD_STATE = (
    "This sign-in link expired or was already used. Start again. "
    "انتهت صلاحية رابط تسجيل الدخول أو استُعمل من قبل. ابدأ من جديد."
)
_SIGN_IN_AGAIN = "Sign in with X again. سجّل الدخول عبر X من جديد."
_BUSY = (
    "This account's tokens are being changed. Try again shortly. "
    "رموز هذا الحساب قيد التغيير. حاول بعد قليل."
)
_NOT_YOURS = (
    "Only the member who started this sign-in can finish it. "
    "لا يُنهي تسجيل الدخول هذا إلا العضو الذي بدأه."
)
_UNKNOWN = "X's answer could not be read. تعذرت قراءة رد X."
_BAD_APP = (
    "X refused the developer app's credentials, or the app is not ready for sign-in. "
    "رفض X بيانات تطبيق المطوّر، أو أن التطبيق غير جاهز لتسجيل الدخول."
)


def _digest(state: str) -> bytes:
    return hashlib.sha256(state.encode("utf-8")).digest()


def _member(ctx: Context):
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _recent(held: XTokenRecord) -> bool:
    return held.refreshed_at is not None and held.refreshed_at > _utcnow() - _IN_FLIGHT


def _tokens(data: object, spent: str = "") -> tuple[str, str, frozenset[str], datetime] | None:
    """(access, refresh, scopes, expiry) from the SDK's token, or None when it is not whole.

    The SDK keeps the refresh token it sent when X gave no new one. X replaces it
    at each use, so the spent one coming back is not whole either.
    """
    if not isinstance(data, dict):
        return None
    access, refresh, life = data.get("access_token"), data.get("refresh_token"), data.get("expires_in")
    scope = data.get("scope") or ""
    if not (isinstance(access, str) and access and isinstance(refresh, str) and refresh
            and refresh != spent and type(life) is int and 0 < life < 10**8
            and isinstance(scope, str)):
        return None
    return access, refresh, frozenset(scope.split()), _utcnow() + timedelta(seconds=life)


def _grant(account, held: XTokenRecord) -> XTokenGrant:
    return XTokenGrant(
        XAuthKind.OAUTH2_USER, held.access_ref, x_user=XUserRef(account.external_id),
        username=account.handle, refresh_ref=held.refresh_ref, scopes=held.scopes,
        expires_at=held.expires_at,
    )


async def _locked(session, ctx: Context, account_id: XAccountId) -> None:
    """One change of an account's tokens at a time, between processes, until commit."""
    await session.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"kazsocial-x-tokens:{ctx.tenant_id}:{account_id}",),
    )


class _Requests:
    """What the SDK's two token functions see under the name ``requests``, for one call.

    One ``post``, over the SDK client's own session, so it leaves through the
    transport mounted there. It always has a timeout and follows no redirect.
    """

    def __init__(self, session) -> None:
        self.session, self.response = session, None

    def post(self, url: str, **kwargs):
        self.response = self.session.post(
            url, timeout=_TIMEOUT, allow_redirects=False, **kwargs)
        return self.response


class OAuth2PkceAuth(Adapter, XAuthPort):
    """OAuth 2.0 authorization code with PKCE (RFC 6749, RFC 7636), through X's SDK.

    Access tokens last two hours; with ``offline.access`` X issues a refresh
    token and replaces it at each use. The OAuth 1.0a and app-only methods are
    other options' and are not wired here.

    The SDK builds the sign-in address and reads ``/2/users/me``. Its
    ``exchange_code`` and ``refresh_token`` run unchanged, with only the name
    ``requests`` in their globals replaced for that one call (XDK 0.19.0 calls
    ``requests.post`` with no session and no timeout; a test fails when a new
    version changes that). Its error text holds X's answer, so only the status is
    kept. **The SDK has no method to revoke** a token: that one POST goes over the
    same client's session.

    A member begins a sign-in and only that member finishes it. The web route
    that receives X's callback must ask for that member's own signed-in session,
    name the organisation with :meth:`attempt_tenant`, check the session belongs
    to it and may connect accounts, and build ``ctx`` with that session's member:
    never from the address, and never from the stored attempt. It keeps ``code``
    and ``state`` out of logs and referrers.

    Config: ``database``, ``secrets``, ``records`` (``XAccountRecordsPort``),
    ``store`` (conversations' accounts) and ``xdk_client``, the one seam every
    call leaves through: ``xdk_client(ctx, *, access_token="",
    delivers_nothing=False)`` gives a new ``xdk.Client`` with ``max_retries=0``,
    a timeout and KazSocial's transport mounted on its session. It is made on the
    event loop, used for one call in a worker thread, and its session is then
    closed. The transport raises ``DeliveryNotStarted``, ``DeliveryUnknown`` or
    ``RefusedBeforeEffect`` as the pinned client does.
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
        records = self._part("records")
        if not state or len(state) > _STATE_MAX:
            return None
        found = await records.auth_attempt_by_state(_digest(state))
        return None if found is None or found[1].kind is not XAuthKind.OAUTH2_USER else found[0]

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
        records, vault = self._part("records"), self._part("secrets")
        workspace = ctx.require_workspace()
        member = _member(ctx)
        if member is None:
            raise PolicyRefused(
                "Only a signed-in member can start signing in with X. "
                "لا يبدأ تسجيل الدخول عبر X إلا عضو مسجّل دخوله.",
                policy_id="x.auth.oauth2_pkce",
            )
        app = await self._app(ctx, app_id)
        if redirect_uri not in app.callback_urls:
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
        sdk = self._sdk()(
            client_id=app.client_id, redirect_uri=redirect_uri, scope=" ".join(sorted(asked)))
        sdk.set_pkce_parameters(verifier)
        url = sdk.get_authorization_url(state)
        attempt_id, expires = XAuthAttemptId(new_id()), _utcnow() + _ATTEMPT_LIFE
        held = await vault.put(
            ctx, f"x.pkce.{attempt_id}", SecretValue(verifier), purpose="x.oauth2.pkce_verifier")
        await records.save_auth_attempt(ctx, XAuthAttemptRecord(
            id=attempt_id, app_id=app_id, kind=XAuthKind.OAUTH2_USER, state_hash=_digest(state),
            redirect_uri=redirect_uri, expires_at=expires, workspace_id=workspace,
            pkce_verifier_ref=XSecretRef(held.uri()), scopes=asked, initiated_by=member,
            account_id=account_id,
        ))
        return XAuthorizationStart(url, state, attempt_id, XAuthKind.OAUTH2_USER, expires)

    async def oauth2_exchange(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        records = self._part("records")
        for name in ("secrets", "store", "database", "xdk_client"):
            self._part(name)
        found = await records.auth_attempt_by_state(_digest(callback.state)) if callback.state else None
        if found is None or found[0] != ctx.tenant_id or found[1].kind is not XAuthKind.OAUTH2_USER:
            raise PolicyRefused(_BAD_STATE, policy_id="x.auth.oauth2_pkce")
        attempt = found[1]
        # Before the claim: another member's try does not spend the state.
        if _member(ctx) is None or attempt.initiated_by != _member(ctx):
            raise PolicyRefused(_NOT_YOURS, policy_id="x.auth.oauth2_pkce")
        # Of two callbacks with one state, one gets past this.
        await records.finish_auth_attempt(ctx, attempt.id, XAuthAttemptStatus.COMPLETED)
        try:
            return await self._finish(ctx, callback, attempt)
        except BaseException as exc:
            code = exc.code if isinstance(exc, KazSocialError) else "failed"
            await records.finish_auth_attempt(
                ctx, attempt.id, XAuthAttemptStatus.FAILED, error_code=code)
            raise

    async def _finish(
        self, ctx: Context, callback: XAuthCallback, attempt: XAuthAttemptRecord,
    ) -> XTokenGrant:
        database, vault = self._part("database"), self._part("secrets")
        records, accounts = self._part("records"), self._part("store")
        if (callback.error or not callback.code or attempt.workspace_id is None
                or attempt.pkce_verifier_ref is None):
            raise PolicyRefused(
                "X did not approve this sign-in. لم يوافق X على تسجيل الدخول هذا.",
                policy_id="x.auth.oauth2_pkce",
            )
        app = await self._app(ctx, attempt.app_id)
        verifier = await vault.resolve(ctx, parse_secret_uri(attempt.pkce_verifier_ref))
        status, token = await self._sdk_token(
            ctx, app, "exchange_code", (callback.code, verifier.reveal()), attempt.redirect_uri)
        granted = _tokens(token)
        if granted is None:
            if status is not None and 400 <= status < 500:
                raise RefusedBeforeEffect(
                    "X refused the sign-in code. Start again. رفض X رمز الدخول. ابدأ من جديد.",
                    reason="x_refused_code",
                ) from None
            raise DeliveryUnknown(_UNKNOWN) from None
        access, refresh, scopes, expires = granted
        user = await self._me(ctx, access)
        if attempt.account_id is not None:
            known = await accounts.get_account(ctx, ConnectedAccountId(attempt.account_id))
            if known.external_id != user.id:
                raise PolicyRefused(
                    "You signed in as a different X account. Sign in as the one you are renewing. "
                    "دخلت بحساب X مختلف. ادخل بالحساب الذي تجدده.",
                    policy_id="x.auth.oauth2_pkce",
                )
        fresh = await self._keep(ctx, access, refresh)
        old: list[XSecretRef | None] = []

        async def work(session):
            # First: it takes the platform account's lock before any other.
            account_id = XAccountId(await accounts.save_account(ctx, ConnectedAccount(
                id=ConnectedAccountId(new_id()), workspace_id=attempt.workspace_id,
                network=NetworkId("x.network"), external_id=str(user.id), handle=user.username,
                display_name=user.name, status=AccountStatus.CONNECTED,
                connected_at=_utcnow(), reply_window=ReplyWindow.NONE,  # X states no time limit
            )))
            await _locked(session, ctx, account_id)
            before = await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)
            if before is not None:
                old.extend((before.access_ref, before.refresh_ref))
            known = await records.get_account(ctx, account_id)
            record = known or XAccountRecord(id=account_id, x_app_id=attempt.app_id)
            await records.save_account(ctx, replace(
                record, x_app_id=attempt.app_id, scopes=scopes, connected_by=attempt.initiated_by,
                verified_type=user.verified_type, protected=user.protected,
                x_status=XRestriction.NONE, disconnected_at=None,
            ))
            await records.save_token(ctx, XTokenRecord(
                id=XTokenId(new_id()), account_id=account_id, kind=XAuthKind.OAUTH2_USER,
                access_ref=fresh[0], refresh_ref=fresh[1], scopes=scopes, expires_at=expires,
            ))
            await records.finish_auth_attempt(
                ctx, attempt.id, XAuthAttemptStatus.COMPLETED, account_id=account_id)

        try:
            await database.transaction(ctx, work)
        except BaseException:
            await self._drop(ctx, list(fresh))
            raise
        await self._drop(ctx, old)
        return XTokenGrant(
            XAuthKind.OAUTH2_USER, fresh[0], x_user=user.id, username=user.username,
            refresh_ref=fresh[1], scopes=scopes, expires_at=expires,
        )

    async def oauth2_refresh(self, ctx: Context, account_id: XAccountId) -> XTokenGrant:
        records = self._part("records")
        seen = await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)
        async with self._lock(ctx, account_id):
            account, details = await self._usable(ctx, account_id)
            held = await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)
            if held is None:
                raise CredentialsRefused(_SIGN_IN_AGAIN)
            if held.refresh_ref is not None and seen is not None and seen.access_ref != held.access_ref:
                return _grant(account, held)  # refreshed while this call waited
            return await self._spend(ctx, account, details)

    async def _spend(self, ctx: Context, account, details: XAccountRecord) -> XTokenGrant:
        """Use the refresh token once. It is out of the records until the answer is saved."""
        database, vault = self._part("database"), self._part("secrets")
        records = self._part("records")
        account_id = XAccountId(account.id)
        state, taken = await self._take(ctx, account_id)
        if state == "busy":
            raise RefusedBeforeEffect(_BUSY, reason="refresh_in_progress")
        if state:
            # A process died with the request out, or an answer was lost.
            await self._needs_sign_in(ctx, account_id)
            raise CredentialsRefused(_SIGN_IN_AGAIN)

        try:
            app = await self._app(ctx, details.x_app_id)
            spent = (await vault.resolve(ctx, parse_secret_uri(taken.refresh_ref))).reveal()
            status, token = await self._sdk_token(ctx, app, "refresh_token", (spent,))
        except DeliveryUnknown:
            await self._lost(ctx, taken)
            raise
        except (ConfigError, RefusedBeforeEffect):  # nothing left
            await self._put_back(ctx, taken)
            raise
        except BaseException:
            await self._lost(ctx, taken)
            raise

        granted = _tokens(token, spent)
        if granted is None:
            if status in (401, 403):  # the app was refused, not the token
                await self._put_back(ctx, taken)
                raise ConfigError(_BAD_APP) from None
            if status == 429:
                await self._put_back(ctx, taken)
                raise RefusedBeforeEffect(_BUSY, reason="rate_limited") from None
            await self._lost(ctx, taken)
            if status is not None and 400 <= status < 500:
                raise CredentialsRefused(_SIGN_IN_AGAIN) from None
            raise DeliveryUnknown(_UNKNOWN) from None
        access, refresh, scopes, expires = granted
        scopes = scopes or details.scopes
        try:
            fresh = await self._keep(ctx, access, refresh)
            kept = replace(
                taken, access_ref=fresh[0], refresh_ref=fresh[1], scopes=scopes,
                expires_at=expires, refreshed_at=_utcnow())

            async def save(session):
                await _locked(session, ctx, account_id)
                if not await self._still_out(ctx, taken):
                    return False  # a new sign-in replaced the tokens: its own stand
                await records.save_token(ctx, kept)
                return True

            saved = await database.transaction(ctx, save)
        except BaseException:
            # X may have replaced the token and it is not kept.
            await self._lost(ctx, taken)
            raise
        if not saved:
            await self._drop(ctx, list(fresh))
            raise RefusedBeforeEffect(_BUSY, reason="signed_in_again")
        await self._drop(ctx, [taken.access_ref, taken.refresh_ref])
        return _grant(account, kept)

    async def oauth2_revoke(self, ctx: Context, account_id: XAccountId) -> None:
        records, vault = self._part("records"), self._part("secrets")
        async with self._lock(ctx, account_id):
            details = await self._account(ctx, account_id)
            if await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER) is None:
                return
            app = await self._app(ctx, details.x_app_id)
            state, taken = await self._take(ctx, account_id)
            if state == "busy" and details.x_status is not XRestriction.TOKEN_FAILED:
                raise RefusedBeforeEffect(_BUSY, reason="refresh_in_progress")
            if taken is None:
                return
            # Local use stops first, whatever X answers.
            await self._needs_sign_in(ctx, account_id)
            try:
                for ref in (taken.refresh_ref, taken.access_ref):
                    if ref is None:
                        continue
                    token = await vault.resolve(ctx, parse_secret_uri(ref))
                    status = await self._revoke_one(ctx, app, token.reveal())
                    if status != 200:
                        if 400 <= status < 500:
                            raise RefusedBeforeEffect(
                                "X refused to revoke the access. رفض X إبطال الوصول.",
                                reason="x_refused_revoke",
                            )
                        raise DeliveryUnknown(_UNKNOWN)
            except BaseException:
                await self._put_back(ctx, taken)  # so it can be revoked again
                raise
            await records.revoke_tokens(ctx, account_id)
            await self._drop(ctx, [taken.refresh_ref])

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
        vault, records = self._part("secrets"), self._part("records")
        if not url.startswith(_API):
            raise PolicyRefused(
                "A token is only sent to X's API. لا يُرسل الرمز إلا إلى واجهة X البرمجية.",
                policy_id="x.auth.oauth2_pkce",
            )
        await self._usable(ctx, account_id)
        held = await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)
        if held is None:
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        ref = held.access_ref
        if held.expires_at is None or held.expires_at <= _utcnow() + _EARLY:
            ref = (await self.oauth2_refresh(ctx, account_id)).access_ref
        return f"Bearer {(await vault.resolve(ctx, parse_secret_uri(ref))).reveal()}"

    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        header = await self.authorization_header(
            ctx, account_id, XAuthKind.OAUTH2_USER, "GET", _ME_URL, {})
        try:
            user = await self._me(ctx, header.removeprefix("Bearer "))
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

    async def _app(self, ctx: Context, app_id: XAppId) -> XAppRecord:
        app = await self._part("records").get_app(ctx, app_id)
        if app is None or not app.client_id:
            raise ConfigError(_BAD_APP)
        return app

    async def _account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord:
        details = await self._part("records").get_account(ctx, account_id)
        if details is None:
            raise ConfigError("The X account is not stored. حساب X غير مخزن.")
        return details

    async def _usable(self, ctx: Context, account_id: XAccountId):
        """(the shared account, X's details), refusing one that must sign in again."""
        details = await self._account(ctx, account_id)
        account = await self._part("store").get_account(ctx, ConnectedAccountId(account_id))
        if (details.x_status is XRestriction.TOKEN_FAILED or account.closed
                or account.status in (AccountStatus.NEEDS_REAUTH, AccountStatus.DISCONNECTED)):
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        return account, details

    async def _take(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[str, XTokenRecord | None]:
        """Take the refresh token out of the records, in one transaction under the lock.

        ``""``: it is this caller's. ``busy``: it is out, and may still come back.
        ``lost``: it is not coming back. The record is what was held before.
        """
        records = self._part("records")

        async def work(session):
            await _locked(session, ctx, account_id)
            held = await records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)
            if held is None:
                return "lost", None
            if held.refresh_ref is None:
                return ("busy" if _recent(held) else "lost"), held
            await records.save_token(ctx, replace(held, refresh_ref=None, refreshed_at=_utcnow()))
            return "", held

        return await self._part("database").transaction(ctx, work)

    async def _still_out(self, ctx: Context, taken: XTokenRecord) -> bool:
        """Whether the records are as :meth:`_take` left them. Ask under the lock."""
        now = await self._part("records").current_token(
            ctx, taken.account_id, XAuthKind.OAUTH2_USER)
        return now is not None and now.access_ref == taken.access_ref and now.refresh_ref is None

    async def _put_back(self, ctx: Context, taken: XTokenRecord) -> None:
        """The token was not used: its reference goes back, unless a new sign-in came."""
        async def work(session):
            await _locked(session, ctx, taken.account_id)
            if await self._still_out(ctx, taken):
                await self._part("records").save_token(ctx, taken)

        await self._part("database").transaction(ctx, work)

    async def _lost(self, ctx: Context, taken: XTokenRecord) -> None:
        """The refresh token may be spent: never send it again."""
        async def work(session):
            await _locked(session, ctx, taken.account_id)
            return await self._still_out(ctx, taken)

        if await self._part("database").transaction(ctx, work):
            await self._needs_sign_in(ctx, taken.account_id)
            await self._drop(ctx, [taken.refresh_ref])

    async def _keep(self, ctx: Context, access: str, refresh: str) -> tuple[XSecretRef, XSecretRef]:
        vault, name = self._part("secrets"), new_id()
        first = await vault.put(
            ctx, f"x.oauth2.access.{name}", SecretValue(access), purpose="x.oauth2")
        second = await vault.put(
            ctx, f"x.oauth2.refresh.{name}", SecretValue(refresh), purpose="x.oauth2")
        return XSecretRef(first.uri()), XSecretRef(second.uri())

    async def _drop(self, ctx: Context, refs: list) -> None:
        """Erase secrets no row points to. A leftover one is not worth failing a sign-in for."""
        for ref in refs:
            if ref is not None:
                with suppress(Exception):
                    await self._part("secrets").delete(ctx, parse_secret_uri(ref))

    async def _needs_sign_in(self, ctx: Context, account_id: XAccountId) -> None:
        await self._part("records").set_account_status(
            ctx, account_id, XAccountStatus.NEEDS_REAUTH)

    def _sdk(self):
        try:
            from xdk.oauth2_auth import OAuth2PKCEAuth
        except ImportError:
            raise ConfigError(
                "X's SDK (xdk 0.19.0) is not installed. حزمة X البرمجية غير مثبتة.") from None
        return OAuth2PKCEAuth

    async def _sdk_token(
        self, ctx: Context, app: XAppRecord, name: str, args: tuple[str, ...],
        redirect_uri: str | None = None,
    ) -> tuple[int | None, dict | None]:
        """Run the SDK's *name* once. (X's status, the token), either None when unknown."""
        sdk = self._sdk()
        secret = None
        if app.client_secret_ref is not None:
            secret = (await self._part("secrets").resolve(
                ctx, parse_secret_uri(app.client_secret_ref))).reveal()
        client = self._part("xdk_client")(ctx, delivers_nothing=True)
        sent = _Requests(client.session)
        function = getattr(sdk, name)
        run = types.FunctionType(
            function.__code__, {**function.__globals__, "requests": sent}, name,
            function.__defaults__)
        token = None
        try:
            token = await asyncio.to_thread(
                run, sdk(client_id=app.client_id, client_secret=secret, redirect_uri=redirect_uri),
                *args)
        except (ConfigError, RefusedBeforeEffect):
            raise  # DeliveryNotStarted and DeliveryUnknown are ConfigError
        except Exception:
            pass  # The SDK's message holds X's answer body. Only the status is kept.
        finally:
            client.session.close()
        return (None if sent.response is None else sent.response.status_code), token

    async def _revoke_one(self, ctx: Context, app: XAppRecord, token: str) -> int:
        """The SDK has no revoke: one POST over its client's session. Nothing is retried."""
        form, auth = {"token": token}, None
        if app.client_secret_ref is None:  # a public client names itself in the body
            form["client_id"] = app.client_id
        else:
            secret = await self._part("secrets").resolve(
                ctx, parse_secret_uri(app.client_secret_ref))
            auth = (app.client_id, secret.reveal())
        client = self._part("xdk_client")(ctx, delivers_nothing=True)
        try:
            response = await asyncio.to_thread(
                client.session.post, _REVOKE_URL, data=form, auth=auth,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=_TIMEOUT, allow_redirects=False)
        except (ConfigError, RefusedBeforeEffect):
            raise
        except Exception:
            raise DeliveryUnknown(_UNKNOWN) from None
        finally:
            client.session.close()
        return response.status_code

    async def _me(self, ctx: Context, access: str) -> XUser:
        """``GET /2/users/me`` through the SDK, as the holder of *access*."""
        client = self._part("xdk_client")(ctx, access_token=access)
        status, data = None, None
        try:
            answer = await asyncio.to_thread(
                client.users.get_me, user_fields=["protected", "verified_type"])
            data = None if answer.data is None else answer.data.model_dump()
        except (ConfigError, RefusedBeforeEffect):
            raise
        except Exception as exc:
            status = getattr(exc, "status_code", None)  # its message holds X's answer
        finally:
            client.session.close()
        if status == 401:
            raise CredentialsRefused(_SIGN_IN_AGAIN)
        if not (data and str(data.get("id") or "").isdigit() and data.get("username")):
            if status is not None and 400 <= status < 500:
                raise RefusedBeforeEffect(
                    "X did not say who signed in. لم يحدد X من سجّل الدخول.", reason="x_refused",
                )
            raise DeliveryUnknown(_UNKNOWN)
        verified = data.get("verified_type")
        return XUser(
            XUserRef(str(data["id"])), str(data["username"]), name=str(data.get("name") or ""),
            protected=data.get("protected") is True,
            verified_type=None if verified is None else str(verified),
        )
