"""The X data KazSocial keeps, in Postgres under row-level security."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.conversations.ports import AccountStatus, ConnectedAccountId, ConversationId
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAccountRecord, XAccountRecordsPort, XAccountStatus, XActivityEventId, XActivityEventRecord,
    XAppId, XAppRecord, XAuthAttemptId, XAuthAttemptRecord, XAuthAttemptStatus, XAuthKind, XBookmarkRecord,
    XChatStateRecord, XCommunityNoteRecord, XCommunityRecord,
    XComplianceJobRecord, XContentRecordsPort,
    XIntegrationRecordsPort, XLikeRecord,
    XListRecord, XMediaId, XMediaRecord,
    XMonitorId, XMonitorMatchRecord, XMonitorRecord, XPollId, XPollRecord, XPostMetricsRecord,
    XPostRecord, XPostRef, XSpaceRecord, XStreamRuleId, XStreamRuleRecord, XThreadId,
    XThreadItemRecord, XThreadRecord, XTokenRecord, XTrendsSnapshotRecord, XUsageSnapshotRecord,
    XUserMetricsRecord, XUserRef, XWebhookSubscriptionRecord, XWoeid,
    XApiPlan, XAppKind, XLabelState, XRestriction, XSecretRef, XSignInKind, XTokenId,
    XActivityEventKind, XActivitySubscriptionRef, XIntakeMode, XWebhookEvent, XWebhookRef,
    XWebhookSubscriptionId,
)
from kazsocial.modules.security.ports import SecretRef, SecretRefId, parse_secret_uri
from kazsocial.modules.storage.ports import RouteKind


_APP = (
    "id, name, client_id, client_secret_ref_id, consumer_key_ref_id, consumer_secret_ref_id, "
    "bearer_token_ref_id, api_plan, callback_urls"
)
_ACCOUNT = (
    "id, x_app_id, network, verified_type, x_status, auth_kind, scopes, sensitive, "
    "automated_label, label_checked_at, managing_handle, protected, connected_by, disconnected_at"
)
_ATTEMPT = (
    "id, x_app_id, workspace_id, kind, state_hash, pkce_verifier_ref_id, request_token_ref_id, "
    "redirect_uri, requested_scopes, status, initiated_by, x_account_id, expires_at, "
    "completed_at, error_code"
)
_TOKEN = "id, x_account_id, kind, secret_ref_id, scopes, expires_at, refreshed_at, revoked_at"
_ATTEMPT_KIND = {XAuthKind.OAUTH2_USER: "oauth2_pkce", XAuthKind.OAUTH1_USER: "oauth1a"}
#: A record's two rows in ``x_tokens``: the access token and what goes with it.
_TOKEN_KINDS = {
    XAuthKind.OAUTH2_USER: ("oauth2_access", "oauth2_refresh"),
    XAuthKind.OAUTH1_USER: ("oauth1_access", "oauth1_access_secret"),
}
#: The two stored pieces of a combined status. ``pending`` and ``deactivated`` have none.
_STORED = {
    XAccountStatus.CONNECTED: (AccountStatus.CONNECTED, XRestriction.NONE),
    XAccountStatus.NEEDS_REAUTH: (AccountStatus.NEEDS_REAUTH, XRestriction.TOKEN_FAILED),
    XAccountStatus.SUSPENDED: (AccountStatus.RESTRICTED, XRestriction.SUSPENDED),
    XAccountStatus.LOCKED: (AccountStatus.RESTRICTED, XRestriction.LOCKED),
    XAccountStatus.RESTRICTED: (AccountStatus.RESTRICTED, XRestriction.NONE),
    XAccountStatus.DISCONNECTED: (AccountStatus.DISCONNECTED, XRestriction.NONE),
}


def _system(tenant: TenantId) -> Context:
    return Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="x.records")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _user_key(x_user: object) -> str:
    return f"x.network:{x_user}"


def _ref_id(ref: XSecretRef | None):
    return None if ref is None else parse_secret_uri(ref).id


def _uri(ref_id) -> XSecretRef | None:
    return None if ref_id is None else XSecretRef(SecretRef(SecretRefId(ref_id)).uri())


def _app(row) -> XAppRecord:
    return XAppRecord(
        id=XAppId(row["id"]), kind=XAppKind.OWN, name=row["name"],
        client_id=row["client_id"] or "",
        consumer_key_ref=_uri(row["consumer_key_ref_id"]),
        consumer_secret_ref=_uri(row["consumer_secret_ref_id"]),
        client_secret_ref=_uri(row["client_secret_ref_id"]),
        bearer_ref=_uri(row["bearer_token_ref_id"]),
        plan=XApiPlan(row["api_plan"]), callback_urls=tuple(row["callback_urls"] or ()),
    )


def _account(row) -> XAccountRecord:
    return XAccountRecord(
        id=XAccountId(row["id"]), x_app_id=XAppId(row["x_app_id"]), network=row["network"],
        verified_type=row["verified_type"], x_status=XRestriction(row["x_status"]),
        auth_kind=XSignInKind(row["auth_kind"]), scopes=frozenset(row["scopes"] or ()),
        sensitive=row["sensitive"], automated_label=XLabelState(row["automated_label"]),
        label_checked_at=row["label_checked_at"], managing_handle=row["managing_handle"],
        protected=row["protected"], connected_by=row["connected_by"],
        disconnected_at=row["disconnected_at"],
    )


def _combined(account: XAccountRecord, shared: AccountStatus) -> XAccountStatus:
    if account.disconnected_at is not None or shared is AccountStatus.DISCONNECTED:
        return XAccountStatus.DISCONNECTED
    if account.x_status is XRestriction.TOKEN_FAILED or shared is AccountStatus.NEEDS_REAUTH:
        return XAccountStatus.NEEDS_REAUTH
    if account.x_status is XRestriction.SUSPENDED:
        return XAccountStatus.SUSPENDED
    if account.x_status is XRestriction.LOCKED:
        return XAccountStatus.LOCKED
    if shared is AccountStatus.RESTRICTED:
        return XAccountStatus.RESTRICTED
    return XAccountStatus.CONNECTED


def _attempt(row) -> XAuthAttemptRecord:
    kind = XAuthKind.OAUTH2_USER if row["kind"] == "oauth2_pkce" else XAuthKind.OAUTH1_USER
    return XAuthAttemptRecord(
        id=XAuthAttemptId(row["id"]), app_id=XAppId(row["x_app_id"]), kind=kind,
        state_hash=bytes(row["state_hash"]), redirect_uri=row["redirect_uri"],
        expires_at=row["expires_at"], status=XAuthAttemptStatus(row["status"]),
        workspace_id=row["workspace_id"], pkce_verifier_ref=_uri(row["pkce_verifier_ref_id"]),
        request_token_ref=_uri(row["request_token_ref_id"]),
        scopes=frozenset(row["requested_scopes"] or ()), initiated_by=row["initiated_by"],
        account_id=row["x_account_id"], completed_at=row["completed_at"],
        error_code=row["error_code"] or "",
    )


def _token(kind: XAuthKind, rows: dict) -> XTokenRecord | None:
    main_kind, second_kind = _TOKEN_KINDS[kind]
    main, second = rows.get(main_kind), rows.get(second_kind)
    if main is None:
        return None
    other = None if second is None else _uri(second["secret_ref_id"])
    return XTokenRecord(
        id=XTokenId(main["id"]), account_id=XAccountId(main["x_account_id"]), kind=kind,
        access_ref=_uri(main["secret_ref_id"]),
        refresh_ref=other if kind is XAuthKind.OAUTH2_USER else None,
        secret_ref=other if kind is XAuthKind.OAUTH1_USER else None,
        scopes=frozenset(main["scopes"] or ()), expires_at=main["expires_at"],
        refreshed_at=main["refreshed_at"], revoked_at=main["revoked_at"],
    )


class PostgresXAccountRecords(Adapter, XAccountRecordsPort):
    """X apps, accounts, sign-in attempts and token references in Postgres.

    Tables ``x_apps``, ``x_account_details``, ``x_tokens`` and
    ``x_auth_attempts``: vault references only. The handle, workspace and shared
    status of an account are ``conv_accounts``'s, read through the conversation
    store; :meth:`set_account_status` also writes its status, as the port says.

    A call made inside another transaction of the same task joins it.

    Config: ``database``, ``secrets``, ``store`` (the conversations' accounts)
    and ``routes`` (the organisation of a returning ``state`` or of an X user).
    """

    option_id = "x.account.records.postgres"

    # -- XAccountRecordsPort -----------------------------------------------

    @tenantless
    async def route_x_user(self, x_user: XUserRef) -> tuple[TenantId, XAccountId] | None:
        tenant = await self._part("routes").resolve(RouteKind.NETWORK_USER_ID, _user_key(x_user))
        if tenant is None:
            return None
        found = await self.account_by_x_user(_system(tenant), x_user)
        return None if found is None else (tenant, found.id)

    @tenantless
    async def auth_attempt_by_state(self, state_hash: bytes) -> tuple[TenantId, XAuthAttemptRecord] | None:
        tenant = await self._part("routes").resolve(RouteKind.NETWORK_AUTH_STATE, state_hash.hex())
        if tenant is None:
            return None

        async def work(session):
            return await session.fetch_one(
                f"select {_ATTEMPT} from x_auth_attempts where tenant_id = %s "
                "and state_hash = %s and status = 'pending' and expires_at > now()",
                (tenant, state_hash),
            )

        row = await self._tx(_system(tenant), work)
        return None if row is None else (tenant, _attempt(row))

    async def save_auth_attempt(self, ctx: Context, attempt: XAuthAttemptRecord) -> None:
        kind = _ATTEMPT_KIND.get(attempt.kind)
        if kind is None:
            raise ConfigError("An app-only token has no sign-in. رمز التطبيق لا تسجيل دخول له.")

        async def work(session):
            await session.execute(
                "insert into x_auth_attempts (id, tenant_id, x_app_id, workspace_id, kind, "
                "state_hash, pkce_verifier_ref_id, request_token_ref_id, redirect_uri, "
                "requested_scopes, status, initiated_by, x_account_id, expires_at, "
                "completed_at, error_code) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set status = excluded.status, "
                "x_account_id = excluded.x_account_id, expires_at = excluded.expires_at, "
                "completed_at = excluded.completed_at, error_code = excluded.error_code",
                (attempt.id, ctx.tenant_id, attempt.app_id, attempt.workspace_id, kind,
                 attempt.state_hash, _ref_id(attempt.pkce_verifier_ref),
                 _ref_id(attempt.request_token_ref), attempt.redirect_uri,
                 sorted(attempt.scopes), str(attempt.status), attempt.initiated_by,
                 attempt.account_id, attempt.expires_at, attempt.completed_at,
                 attempt.error_code or None),
            )
            if attempt.status is XAuthAttemptStatus.PENDING:
                # Joins this transaction: the attempt and its route stand or fall together.
                await self._part("routes").add(
                    ctx, RouteKind.NETWORK_AUTH_STATE, attempt.state_hash.hex())

        await self._tx(ctx, work)

    async def finish_auth_attempt(
        self, ctx: Context, attempt_id: XAuthAttemptId, status: XAuthAttemptStatus, *,
        account_id: XAccountId | None = None, error_code: str = "",
    ) -> None:
        """An attempt is used once.

        ``completed`` with no account claims a pending, unexpired attempt: of two
        callers one gets it, and the verifier is kept for that caller. Any other
        call closes a pending or claimed attempt and erases its verifier. Either
        way the state stops routing. A closed attempt is refused.
        """
        claim = status is XAuthAttemptStatus.COMPLETED and account_id is None
        if status is XAuthAttemptStatus.PENDING:
            raise ConfigError("Pending does not close a sign-in. الانتظار لا يغلق تسجيل الدخول.")

        async def work(session):
            row = await session.fetch_one(
                "select state_hash, status, expires_at, pkce_verifier_ref_id, "
                "request_token_ref_id from x_auth_attempts where tenant_id = %s and id = %s "
                "for update",
                (ctx.tenant_id, attempt_id),
            )
            held = [] if row is None else [
                row[name] for name in ("pkce_verifier_ref_id", "request_token_ref_id")
                if row[name] is not None]
            pending = row is not None and row["status"] == "pending"
            if claim:
                allowed = pending and row["expires_at"] > _utcnow()
            else:
                allowed = pending or (row is not None and row["status"] == "completed" and bool(held))
            if not allowed:
                raise PolicyRefused(
                    "This sign-in link expired or was already used. Start again. "
                    "انتهت صلاحية رابط تسجيل الدخول أو استُعمل من قبل. ابدأ من جديد.",
                    policy_id="x.auth.callback",
                )
            if claim:
                await session.execute(
                    "update x_auth_attempts set status = 'completed', completed_at = now() "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, attempt_id),
                )
            else:
                await session.execute(
                    "update x_auth_attempts set status = %s, completed_at = now(), "
                    "x_account_id = coalesce(%s, x_account_id), error_code = %s, "
                    "pkce_verifier_ref_id = null, request_token_ref_id = null "
                    "where tenant_id = %s and id = %s",
                    (str(status), account_id, error_code or None, ctx.tenant_id, attempt_id),
                )
            await self._part("routes").remove(
                ctx, RouteKind.NETWORK_AUTH_STATE, bytes(row["state_hash"]).hex())
            if not claim:
                await self._erase(ctx, held)

        await self._tx(ctx, work)

    async def expire_auth_attempts(self, ctx: Context, before: datetime) -> int:
        async def work(session):
            rows = await session.fetch_all(
                "select id, state_hash, pkce_verifier_ref_id, request_token_ref_id "
                "from x_auth_attempts where tenant_id = %s and status = 'pending' "
                "and expires_at < %s for update",
                (ctx.tenant_id, before),
            )
            for row in rows:
                await session.execute(
                    "update x_auth_attempts set status = 'expired', "
                    "pkce_verifier_ref_id = null, request_token_ref_id = null "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, row["id"]),
                )
                await self._part("routes").remove(
                    ctx, RouteKind.NETWORK_AUTH_STATE, bytes(row["state_hash"]).hex())
                await self._erase(ctx, [
                    row["pkce_verifier_ref_id"], row["request_token_ref_id"]])
            return len(rows)

        return await self._tx(ctx, work)

    async def save_app(self, ctx: Context, app: XAppRecord) -> None:
        # Nothing is dropped in silence: what x_apps has no column for is refused.
        if (app.kind is not XAppKind.OWN or app.plan is XApiPlan.UNKNOWN or app.x_app_ref
                or app.webhook is not None):
            raise PolicyRefused(
                "Only the organisation's own app, with its plan, is stored here. "
                "لا يُخزن هنا إلا تطبيق الجهة مع باقته.",
                policy_id="x.account.records",
            )

        async def work(session):
            await session.execute(
                "insert into x_apps (id, tenant_id, name, client_id, client_secret_ref_id, "
                "consumer_key_ref_id, consumer_secret_ref_id, bearer_token_ref_id, api_plan, "
                "callback_urls) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set name = excluded.name, "
                "client_id = excluded.client_id, "
                "client_secret_ref_id = excluded.client_secret_ref_id, "
                "consumer_key_ref_id = excluded.consumer_key_ref_id, "
                "consumer_secret_ref_id = excluded.consumer_secret_ref_id, "
                "bearer_token_ref_id = excluded.bearer_token_ref_id, "
                "api_plan = excluded.api_plan, callback_urls = excluded.callback_urls",
                (app.id, ctx.tenant_id, app.name, app.client_id or None,
                 _ref_id(app.client_secret_ref), _ref_id(app.consumer_key_ref),
                 _ref_id(app.consumer_secret_ref), _ref_id(app.bearer_ref), str(app.plan),
                 list(app.callback_urls)),
            )

        await self._tx(ctx, work)

    async def get_app(self, ctx: Context, app_id: XAppId) -> XAppRecord | None:
        """An app that is suspended or revoked is not handed out: nothing may act through it."""
        async def work(session):
            return await session.fetch_one(
                f"select {_APP} from x_apps where tenant_id = %s and id = %s "
                "and status = 'active'",
                (ctx.tenant_id, app_id),
            )

        row = await self._tx(ctx, work)
        return None if row is None else _app(row)

    async def list_apps(self, ctx: Context) -> tuple[XAppRecord, ...]:
        """The organisation's own apps, whatever their status. No shared app is stored here."""
        async def work(session):
            return await session.fetch_all(
                f"select {_APP} from x_apps where tenant_id = %s order by created_at",
                (ctx.tenant_id,),
            )

        return tuple(_app(row) for row in await self._tx(ctx, work))

    async def delete_app(self, ctx: Context, app_id: XAppId) -> None:
        """Refused by the database while an account, attempt or subscription names the app."""
        async def work(session):
            row = await session.fetch_one(
                f"select {_APP} from x_apps where tenant_id = %s and id = %s for update",
                (ctx.tenant_id, app_id),
            )
            if row is None:
                return
            await session.execute(
                "delete from x_apps where tenant_id = %s and id = %s", (ctx.tenant_id, app_id))
            await self._erase(ctx, [
                row["client_secret_ref_id"], row["consumer_key_ref_id"],
                row["consumer_secret_ref_id"], row["bearer_token_ref_id"]])

        await self._tx(ctx, work)

    async def save_account(self, ctx: Context, account: XAccountRecord) -> None:
        """The ``conv_accounts`` row is saved first. A connected account's X user id
        then routes its webhook events here; an id another organisation holds is refused.
        """
        shared = await self._part("store").get_account(ctx, ConnectedAccountId(account.id))

        async def work(session):
            await session.execute(
                "insert into x_account_details (id, tenant_id, network, x_app_id, verified_type, "
                "x_status, auth_kind, scopes, sensitive, automated_label, label_checked_at, "
                "managing_handle, protected, connected_by, disconnected_at) "
                "values (%s, %s, 'x.network', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set x_app_id = excluded.x_app_id, "
                "verified_type = excluded.verified_type, x_status = excluded.x_status, "
                "auth_kind = excluded.auth_kind, scopes = excluded.scopes, "
                "sensitive = excluded.sensitive, automated_label = excluded.automated_label, "
                "label_checked_at = excluded.label_checked_at, "
                "managing_handle = excluded.managing_handle, protected = excluded.protected, "
                "connected_by = excluded.connected_by, "
                "disconnected_at = excluded.disconnected_at",
                (account.id, ctx.tenant_id, account.x_app_id, account.verified_type,
                 str(account.x_status), str(account.auth_kind), sorted(account.scopes),
                 account.sensitive, str(account.automated_label), account.label_checked_at,
                 account.managing_handle, account.protected, account.connected_by,
                 account.disconnected_at),
            )
            if account.disconnected_at is None and shared.status is not AccountStatus.DISCONNECTED:
                await self._part("routes").add(
                    ctx, RouteKind.NETWORK_USER_ID, _user_key(shared.external_id))

        await self._tx(ctx, work)

    async def get_account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord | None:
        async def work(session):
            return await session.fetch_one(
                f"select {_ACCOUNT} from x_account_details where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            )

        row = await self._tx(ctx, work)
        return None if row is None else _account(row)

    async def account_by_x_user(self, ctx: Context, x_user: XUserRef) -> XAccountRecord | None:
        for account, shared in await self._accounts(ctx):
            if shared.external_id == str(x_user) and not shared.closed:
                return account
        return None

    async def list_accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
        statuses: frozenset[XAccountStatus] = frozenset(),
    ) -> tuple[XAccountRecord, ...]:
        return tuple(
            account for account, shared in await self._accounts(ctx)
            if (workspace_id is None or shared.workspace_id == workspace_id)
            and (not statuses or _combined(account, shared.status) in statuses)
        )

    async def set_account_status(
        self, ctx: Context, account_id: XAccountId, status: XAccountStatus, detail: str = "",
    ) -> None:
        """Neither table has a column for *detail*, so it is not kept."""
        pieces = _STORED.get(status)
        if pieces is None:
            raise PolicyRefused(
                "That state is not one that is stored. هذه الحالة لا تُخزن.",
                policy_id="x.account.records",
            )
        shared_status, restriction = pieces
        store = self._part("store")
        shared = await store.get_account(ctx, ConnectedAccountId(account_id))

        async def work(session):
            changed = await session.execute(
                "update x_account_details set x_status = %s where tenant_id = %s and id = %s",
                (str(restriction), ctx.tenant_id, account_id),
            )
            if not changed:
                raise ConfigError("The X account is not stored. حساب X غير مخزن.")
            if status is XAccountStatus.NEEDS_REAUTH:
                # The store's own way: it keeps a later sign-in and says what happened.
                await store.require_sign_in(
                    ctx, ConnectedAccountId(account_id), shared.connected_at)
                return
            await session.execute(
                "update conv_accounts set status = %s where tenant_id = %s and id = %s "
                "and network = 'x.network'",
                (str(shared_status), ctx.tenant_id, account_id),
            )
            if status is XAccountStatus.DISCONNECTED:
                await session.execute(
                    "update x_account_details set disconnected_at = now() "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, account_id),
                )
                await self._part("routes").remove(
                    ctx, RouteKind.NETWORK_USER_ID, _user_key(shared.external_id))

        await self._tx(ctx, work)

    async def delete_account(self, ctx: Context, account_id: XAccountId) -> None:
        account = await self.get_account(ctx, account_id)
        if account is None:
            return
        shared = await self._part("store").get_account(ctx, ConnectedAccountId(account_id))
        if account.disconnected_at is None and shared.status is not AccountStatus.DISCONNECTED:
            raise PolicyRefused(
                "Disconnect the account before removing it. افصل الحساب قبل حذفه.",
                policy_id="x.account.records",
            )

        async def work(session):
            rows = await session.fetch_all(
                "select secret_ref_id from x_tokens where tenant_id = %s and x_account_id = %s",
                (ctx.tenant_id, account_id),
            )
            # Events name the account and hold it (on delete restrict).
            await session.execute(
                "delete from x_account_activity_events where tenant_id = %s "
                "and x_account_id = %s",
                (ctx.tenant_id, account_id),
            )
            # The token rows go with it (on delete cascade).
            await session.execute(
                "delete from x_account_details where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            )
            await self._part("routes").remove(
                ctx, RouteKind.NETWORK_USER_ID, _user_key(shared.external_id))
            await self._erase(ctx, [row["secret_ref_id"] for row in rows])

        await self._tx(ctx, work)

    async def save_token(self, ctx: Context, token: XTokenRecord) -> None:
        """The account's tokens of this kind are exactly this record.

        A refresh token it no longer names loses its row. Erasing the replaced
        secrets is the caller's, once the new references are stored.
        """
        kinds = _TOKEN_KINDS.get(token.kind)
        if kinds is None:
            raise ConfigError("The app's token is kept with the app. رمز التطبيق يُحفظ مع التطبيق.")
        main, second = kinds
        other = token.refresh_ref if token.kind is XAuthKind.OAUTH2_USER else token.secret_ref
        rows = ((main, token.id, token.access_ref, token.expires_at), (second, new_id(), other, None))

        async def work(session):
            for kind, row_id, ref, expires in rows:
                if ref is None:
                    await session.execute(
                        "delete from x_tokens where tenant_id = %s and x_account_id = %s "
                        "and kind = %s",
                        (ctx.tenant_id, token.account_id, kind),
                    )
                    continue
                await session.execute(
                    "insert into x_tokens (id, tenant_id, x_account_id, kind, secret_ref_id, "
                    "scopes, expires_at, refreshed_at, revoked_at) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (tenant_id, x_account_id, kind) do update set "
                    "secret_ref_id = excluded.secret_ref_id, scopes = excluded.scopes, "
                    "expires_at = excluded.expires_at, refreshed_at = excluded.refreshed_at, "
                    "revoked_at = excluded.revoked_at",
                    (row_id, ctx.tenant_id, token.account_id, kind, _ref_id(ref),
                     sorted(token.scopes), expires, token.refreshed_at, token.revoked_at),
                )

        await self._tx(ctx, work)

    async def current_token(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind,
    ) -> XTokenRecord | None:
        if kind not in _TOKEN_KINDS:
            return None

        async def work(session):
            return await session.fetch_all(
                f"select {_TOKEN} from x_tokens where tenant_id = %s and x_account_id = %s "
                "and revoked_at is null",
                (ctx.tenant_id, account_id),
            )

        return _token(kind, {row["kind"]: row for row in await self._tx(ctx, work)})

    async def tokens_expiring(self, ctx: Context, before: datetime) -> tuple[XTokenRecord, ...]:
        async def work(session):
            return await session.fetch_all(
                f"select {_TOKEN} from x_tokens where tenant_id = %s and revoked_at is null "
                "and expires_at < %s order by expires_at",
                (ctx.tenant_id, before),
            )

        out = []
        for row in await self._tx(ctx, work):
            kind = XAuthKind.OAUTH2_USER if row["kind"] == "oauth2_access" else XAuthKind.OAUTH1_USER
            found = await self.current_token(ctx, XAccountId(row["x_account_id"]), kind)
            if found is not None:
                out.append(found)
        return tuple(out)

    async def revoke_tokens(self, ctx: Context, account_id: XAccountId) -> int:
        async def work(session):
            rows = await session.fetch_all(
                "select secret_ref_id from x_tokens where tenant_id = %s and x_account_id = %s "
                "and revoked_at is null for update",
                (ctx.tenant_id, account_id),
            )
            await session.execute(
                "update x_tokens set revoked_at = now() where tenant_id = %s "
                "and x_account_id = %s and revoked_at is null",
                (ctx.tenant_id, account_id),
            )
            await self._erase(ctx, [row["secret_ref_id"] for row in rows])
            return len(rows)

        return await self._tx(ctx, work)

    # -- helpers -----------------------------------------------------------

    def _part(self, name: str):
        found = self.config.get(name)
        if found is None:
            raise ConfigError(f"The X records have no '{name}'. سجلات X ينقصها '{name}'.")
        return found

    async def _tx(self, ctx: Context, work):
        return await self._part("database").transaction(ctx, work)

    async def _accounts(self, ctx: Context) -> list:
        """(X's details, the shared account) of every account, one store read each."""
        async def work(session):
            return await session.fetch_all(
                f"select {_ACCOUNT} from x_account_details where tenant_id = %s "
                "order by created_at",
                (ctx.tenant_id,),
            )

        store = self._part("store")
        return [
            (_account(row), await store.get_account(ctx, ConnectedAccountId(row["id"])))
            for row in await self._tx(ctx, work)
        ]

    async def _erase(self, ctx: Context, ref_ids: list) -> None:
        for ref_id in ref_ids:
            if ref_id is not None:
                await self._part("secrets").delete(ctx, SecretRef(SecretRefId(ref_id)))


class PostgresXContentRecords(Adapter, XContentRecordsPort):
    """X content and observations in Postgres. Stub: every method raises NotWired.

    Quotes and thread posts, threads, media, polls, DMs, X Chat,
    lists, Spaces, Communities, bookmarks, likes, monitors, metrics and notes.
    """

    option_id = "x.workflow.records.postgres"

    # -- XContentRecordsPort -----------------------------------------------

    async def save_post(self, ctx: Context, post: XPostRecord) -> None:
        self._not_wired()

    async def post_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> XPostRecord | None:
        self._not_wired()

    async def save_thread(self, ctx: Context, thread: XThreadRecord) -> None:
        self._not_wired()

    async def thread(self, ctx: Context, thread_id: XThreadId) -> XThreadRecord | None:
        self._not_wired()

    async def save_thread_item(self, ctx: Context, item: XThreadItemRecord) -> None:
        self._not_wired()

    async def thread_items(self, ctx: Context, thread_id: XThreadId) -> tuple[XThreadItemRecord, ...]:
        self._not_wired()

    async def save_media(self, ctx: Context, media: XMediaRecord) -> None:
        self._not_wired()

    async def media(self, ctx: Context, media_id: XMediaId) -> XMediaRecord | None:
        self._not_wired()

    async def save_poll(self, ctx: Context, poll: XPollRecord) -> None:
        self._not_wired()

    async def poll(self, ctx: Context, poll_id: XPollId) -> XPollRecord | None:
        self._not_wired()

    async def save_chat_state(self, ctx: Context, state: XChatStateRecord) -> None:
        self._not_wired()

    async def chat_state(
        self, ctx: Context, thread_id: ConversationId,
    ) -> XChatStateRecord | None:
        self._not_wired()

    async def save_list(self, ctx: Context, record: XListRecord) -> None:
        self._not_wired()

    async def list_records(self, ctx: Context, account_id: XAccountId) -> tuple[XListRecord, ...]:
        self._not_wired()

    async def save_space(self, ctx: Context, space: XSpaceRecord) -> None:
        self._not_wired()

    async def space_records(self, ctx: Context, account_id: XAccountId) -> tuple[XSpaceRecord, ...]:
        self._not_wired()

    async def save_community(self, ctx: Context, community: XCommunityRecord) -> None:
        self._not_wired()

    async def community_records(self, ctx: Context, account_id: XAccountId) -> tuple[XCommunityRecord, ...]:
        self._not_wired()

    async def save_bookmark(self, ctx: Context, bookmark: XBookmarkRecord) -> None:
        self._not_wired()

    async def delete_bookmark_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        self._not_wired()

    async def save_like(self, ctx: Context, like: XLikeRecord) -> None:
        self._not_wired()

    async def delete_like_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        self._not_wired()

    async def save_monitor(self, ctx: Context, monitor: XMonitorRecord) -> None:
        self._not_wired()

    async def monitor(self, ctx: Context, monitor_id: XMonitorId) -> XMonitorRecord | None:
        self._not_wired()

    async def monitors(
        self, ctx: Context, workspace_id: WorkspaceId | None = None, *, active_only: bool = True,
    ) -> tuple[XMonitorRecord, ...]:
        self._not_wired()

    async def delete_monitor(self, ctx: Context, monitor_id: XMonitorId) -> None:
        self._not_wired()

    async def save_monitor_match(self, ctx: Context, match: XMonitorMatchRecord) -> bool:
        self._not_wired()

    async def monitor_matches(
        self, ctx: Context, monitor_id: XMonitorId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XMonitorMatchRecord]:
        self._not_wired()

    async def save_post_metrics(self, ctx: Context, metrics: XPostMetricsRecord) -> None:
        self._not_wired()

    async def post_metrics(
        self, ctx: Context, account_id: XAccountId, post: XPostRef,
    ) -> tuple[XPostMetricsRecord, ...]:
        self._not_wired()

    async def save_user_metrics(self, ctx: Context, metrics: XUserMetricsRecord) -> None:
        self._not_wired()

    async def user_metrics(
        self, ctx: Context, x_user: XUserRef, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUserMetricsRecord]:
        self._not_wired()

    async def save_trends_snapshot(self, ctx: Context, snapshot: XTrendsSnapshotRecord) -> None:
        self._not_wired()

    async def trends_snapshots(
        self, ctx: Context, page: PageRequest, *, woeid: XWoeid | None = None, since: datetime | None = None,
    ) -> PageOf[XTrendsSnapshotRecord]:
        self._not_wired()

    async def save_community_note(self, ctx: Context, note: XCommunityNoteRecord) -> None:
        self._not_wired()

    async def community_notes(
        self, ctx: Context, account_id: XAccountId, *, on_own_posts: bool | None = None,
    ) -> tuple[XCommunityNoteRecord, ...]:
        self._not_wired()

    async def erase_post_everywhere(self, ctx: Context, post: XPostRef) -> int:
        self._not_wired()

    async def erase_x_user_everywhere(self, ctx: Context, x_user: XUserRef) -> int:
        self._not_wired()


class PostgresXIntegrationRecords(Adapter, XIntegrationRecordsPort):
    """X integration state in Postgres.

    Working: webhook subscriptions (``x_webhook_subscriptions``) and received
    events (``x_account_activity_events``). Stream rules, usage snapshots and
    compliance jobs are stubs with their own options.

    A stored event holds ids only, never anybody's words: what was said lives in
    the conversations, where consent, deletion and erasure reach it.

    Config: ``database``.
    """

    option_id = "x.api.records.postgres"

    # -- XIntegrationRecordsPort -------------------------------------------

    async def save_stream_rule(self, ctx: Context, rule: XStreamRuleRecord) -> None:
        self._not_wired()

    async def stream_rule_records(self, ctx: Context, app_id: XAppId) -> tuple[XStreamRuleRecord, ...]:
        self._not_wired()

    async def delete_stream_rule_record(self, ctx: Context, rule_id: XStreamRuleId) -> None:
        self._not_wired()

    async def save_webhook_subscription(
        self, ctx: Context, subscription: XWebhookSubscriptionRecord,
    ) -> None:
        """A row that is not active is kept as removed."""
        row = subscription
        status = "removed" if not row.active else ("pending" if row.last_crc_at is None else "valid")
        now = _utcnow()

        async def work(session):
            await session.execute(
                "insert into x_webhook_subscriptions (id, tenant_id, x_app_id, x_account_id, "
                "webhook_id, url, status, last_crc_at, subscribed_at, removed_at, mode, "
                "activity_subscription_id) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set x_account_id = excluded.x_account_id, "
                "url = excluded.url, status = excluded.status, "
                "last_crc_at = excluded.last_crc_at, removed_at = excluded.removed_at, "
                "mode = excluded.mode",
                (row.id, ctx.tenant_id, row.app_id, row.account_id, str(row.webhook), row.url,
                 status, row.last_crc_at, None if row.activity_subscription is None else now,
                 None if row.active else now, str(row.mode),
                 None if row.activity_subscription is None else str(row.activity_subscription)),
            )

        await self._tx(ctx, work)

    async def webhook_subscriptions(
        self, ctx: Context, app_id: XAppId | None = None,
    ) -> tuple[XWebhookSubscriptionRecord, ...]:
        """Removed rows are returned too, with ``active`` false."""
        only, params = "", (ctx.tenant_id,)
        if app_id is not None:
            only, params = " and x_app_id = %s", (ctx.tenant_id, app_id)

        async def work(session):
            return await session.fetch_all(
                "select id, x_app_id, x_account_id, webhook_id, url, status, last_crc_at, mode, "
                "activity_subscription_id from x_webhook_subscriptions where tenant_id = %s"
                f"{only} order by created_at, id",
                params,
            )

        return tuple(
            XWebhookSubscriptionRecord(
                id=XWebhookSubscriptionId(row["id"]), app_id=XAppId(row["x_app_id"]),
                webhook=XWebhookRef(row["webhook_id"] or ""), url=row["url"],
                mode=XIntakeMode(row["mode"]), account_id=row["x_account_id"],
                activity_subscription=None if row["activity_subscription_id"] is None
                else XActivitySubscriptionRef(row["activity_subscription_id"]),
                active=row["status"] in ("pending", "valid"), last_crc_at=row["last_crc_at"],
            )
            for row in await self._tx(ctx, work)
        )

    async def save_activity_event(self, ctx: Context, event: XActivityEventRecord) -> bool:
        """False when this event of this account is stored already."""
        kept = _event_ids(event.event)

        async def work(session):
            return await session.fetch_one(
                "insert into x_account_activity_events (id, tenant_id, x_account_id, "
                "event_type, dedupe_key, payload, received_at) "
                "values (%s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, dedupe_key) do nothing returning id",
                (event.id, ctx.tenant_id, event.account_id, str(event.event.kind),
                 _dedupe_key(event), json.dumps(kept), event.event.received_at),
            )

        return await self._tx(ctx, work) is not None

    async def unprocessed_activity_events(
        self, ctx: Context, *, limit: int = 100,
    ) -> tuple[XActivityEventRecord, ...]:
        async def work(session):
            return await session.fetch_all(
                "select id, x_account_id, event_type, payload, received_at "
                "from x_account_activity_events where tenant_id = %s and status = 'received' "
                "order by received_at, id limit %s",
                (ctx.tenant_id, limit),
            )

        out = []
        for row in await self._tx(ctx, work):
            kept = row["payload"]
            if isinstance(kept, str):
                kept = json.loads(kept)
            user = kept.get("for_user")
            out.append(XActivityEventRecord(
                XActivityEventId(row["id"]), XAccountId(row["x_account_id"]),
                XWebhookEvent(
                    XActivityEventKind(row["event_type"]), XUserRef(user) if user else None,
                    row["received_at"], event_id=kept.get("event_id", ""), payload=kept),
            ))
        return tuple(out)

    async def mark_activity_event_processed(self, ctx: Context, event_id: XActivityEventId) -> None:
        async def work(session):
            await session.execute(
                "update x_account_activity_events set status = 'processed', processed_at = now() "
                "where tenant_id = %s and id = %s and status = 'received'",
                (ctx.tenant_id, event_id),
            )

        await self._tx(ctx, work)

    async def save_usage_snapshot(self, ctx: Context, snapshot: XUsageSnapshotRecord) -> None:
        self._not_wired()

    async def usage_snapshots(
        self, ctx: Context, app_id: XAppId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUsageSnapshotRecord]:
        self._not_wired()

    async def save_compliance_job(self, ctx: Context, job: XComplianceJobRecord) -> None:
        self._not_wired()

    async def compliance_job_records(
        self, ctx: Context, page: PageRequest, *, unapplied_only: bool = False,
    ) -> PageOf[XComplianceJobRecord]:
        self._not_wired()

    # -- helpers -----------------------------------------------------------

    async def _tx(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The X records have no 'database'. سجلات X ينقصها 'database'.")
        return await database.transaction(ctx, work)


def _event_ids(event: XWebhookEvent) -> dict[str, str]:
    """The ids of an event's payload (X Activity's ``data``), and no words."""
    data = event.payload
    inner = data.get("payload")
    inner = inner if isinstance(inner, dict) else {}
    messages = inner.get("direct_message_events")
    first = messages[0] if isinstance(messages, list) and messages else None
    source = first if isinstance(first, dict) else inner
    found = {
        "for_user": str(event.for_user or ""), "event_id": event.event_id,
        "event_type": str(data.get("event_type") or ""), "id": str(source.get("id") or ""),
        "author_id": str(source.get("author_id") or ""),
    }
    return {name: value for name, value in found.items() if value}


def _dedupe_key(record: XActivityEventRecord) -> str:
    """One per account, kind and thing: X's event ids may differ between two sends
    of one post. Without an id of the thing, X's event id; without that, the content.
    """
    kept = _event_ids(record.event)
    named = kept.get("id") or kept.get("event_id") or hashlib.sha256(
        json.dumps(record.event.payload, sort_keys=True, default=str).encode()).hexdigest()
    return f"{record.account_id}:{record.event.kind}:{named}"
