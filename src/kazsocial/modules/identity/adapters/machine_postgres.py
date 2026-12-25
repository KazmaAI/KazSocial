"""API keys (as digests) and service accounts, in api_keys and service_accounts."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import MemberId, TenantId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.identity.adapters.calls import acting_member, missing, run
from kazsocial.modules.identity.ports import (
    ApiKey,
    ApiKeyId,
    ApiKeyKind,
    MachineAccessStore,
    MachinePrincipal,
    ServiceAccount,
    ServiceAccountId,
    SignInMethod,
    WorkloadIdentity,
    WorkloadIdentityId,
)

_COLUMNS = (
    "id, name, key_prefix, kind, scopes, workspace_id, service_account_id, member_id, "
    "expires_at, last_used_at, revoked_at"
)


def _key(row) -> ApiKey:
    return ApiKey(
        id=ApiKeyId(row["id"]), name=str(row["name"]), prefix=str(row["key_prefix"]),
        kind=ApiKeyKind(row["kind"]), scopes=frozenset(row["scopes"]),
        workspace_id=row["workspace_id"], service_account_id=row["service_account_id"],
        member_id=row["member_id"], expires_at=row["expires_at"],
        last_used_at=row["last_used_at"], revoked_at=row["revoked_at"],
    )


def _account(row) -> ServiceAccount:
    return ServiceAccount(
        id=ServiceAccountId(row["id"]), name=str(row["name"]),
        description=str(row["description"] or ""), disabled=bool(row["disabled"]),
    )


def _page(found: list, limit: int) -> PageOf:
    items = tuple(found[:limit])
    return PageOf(items=items, next_cursor=str(items[-1].id) if len(found) > limit else None)


def _cursor(page: PageRequest) -> tuple[int, UUID | None]:
    try:
        after = None if page.cursor is None else UUID(page.cursor)
    except ValueError:
        raise ConfigError("That page cursor is not one. مؤشر الصفحة غير صالح.") from None
    return max(1, min(int(page.limit), 200)), after


def _digest(key: str) -> bytes:
    return hashlib.sha256(key.encode("ascii")).digest()


def _new_key(ctx: Context) -> tuple[str, str]:
    """``<organisation hex>.<256-bit secret>`` and the part shown to recognise it."""
    secret = secrets.token_urlsafe(32)
    return f"{ctx.tenant_id.hex}.{secret}", secret[:8]


class PostgresMachineAccess(Adapter, MachineAccessStore):
    """API keys (as digests) and service accounts, in api_keys and service_accounts.

    Workload identity raises ``NotWired``: no outside token is verified yet.
    """

    option_id = "identity.store.machine_access"

    async def _get_key(self, ctx: Context, key_id: ApiKeyId) -> ApiKey:
        row = await run(
            self, f"select {_COLUMNS} from api_keys where tenant_id = %s and id = %s",
            (ctx.tenant_id, key_id), ctx=ctx,
        )
        if row is None:
            raise missing()
        return _key(row)

    async def create_api_key(
        self,
        ctx: Context,
        name: str,
        kind: ApiKeyKind,
        scopes: frozenset[str],
        *,
        workspace_id: WorkspaceId | None = None,
        service_account_id: ServiceAccountId | None = None,
        member_id: MemberId | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[ApiKey, str]:
        """No scope the maker does not hold for as long as the key lasts."""
        actor = acting_member(ctx, "api_key.manage")
        if not name.strip() or not scopes:
            raise ConfigError("A key needs a name and a scope. المفتاح يحتاج اسما ونطاقا.")
        if expires_at is not None and (
            expires_at.tzinfo is None or expires_at <= datetime.now(timezone.utc)
        ):
            raise ConfigError("A key ends at a later time with a zone. ينتهي المفتاح في وقت لاحق.")
        key, prefix = _new_key(ctx)
        key_id = ApiKeyId(new_id())
        await run(
            self,
            "select kazsocial_create_api_key("
            "%s, %s, %s, %s, %s, %s, %s, %s::text[], %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id, actor, key_id, name.strip(), kind.value, prefix, _digest(key),
                sorted(scopes), workspace_id, service_account_id, member_id, expires_at,
                ctx.trace_id,
            ),
            ctx=ctx,
        )
        return await self._get_key(ctx, key_id), key

    async def list_api_keys(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        member_id: MemberId | None = None,
        service_account_id: ServiceAccountId | None = None,
    ) -> PageOf[ApiKey]:
        limit, after = _cursor(page)
        rows = await run(
            self,
            f"select {_COLUMNS} from api_keys where tenant_id = %s "
            "and (cast(%s as uuid) is null or member_id = cast(%s as uuid)) "
            "and (cast(%s as uuid) is null or service_account_id = cast(%s as uuid)) "
            "and (cast(%s as uuid) is null or id > cast(%s as uuid)) order by id limit %s",
            (
                ctx.tenant_id, member_id, member_id, service_account_id, service_account_id,
                after, after, limit + 1,
            ),
            ctx=ctx, many=True,
        )
        return _page([_key(row) for row in rows], limit)

    async def update_api_key(
        self, ctx: Context, key_id: ApiKeyId, name: str, scopes: frozenset[str],
        expires_at: datetime,
    ) -> ApiKey:
        """Name, scopes and end date of a live key, checked as at its making."""
        actor = acting_member(ctx, "api_key.manage")
        if not name.strip() or not scopes:
            raise ConfigError("A key needs a name and scopes. المفتاح يحتاج اسمًا ونطاقات.")
        await run(
            self, "select kazsocial_change_api_key(%s, %s, %s, %s, %s, %s, %s)",
            (ctx.tenant_id, actor, key_id, name.strip(), sorted(scopes), expires_at,
             ctx.trace_id), ctx=ctx,
        )
        return await self._get_key(ctx, key_id)

    async def rotate_api_key(self, ctx: Context, key_id: ApiKeyId, overlap: timedelta) -> tuple[ApiKey, str]:
        actor = acting_member(ctx, "api_key.manage")
        seconds = int(overlap.total_seconds())
        if not 0 <= seconds <= 30 * 86400:
            raise ConfigError("An overlap is at most 30 days. التداخل 30 يوما على الأكثر.")
        key, prefix = _new_key(ctx)
        new = ApiKeyId(new_id())
        await run(
            self, "select kazsocial_rotate_api_key(%s, %s, %s, %s, %s, %s, %s, %s)",
            (ctx.tenant_id, actor, key_id, new, prefix, _digest(key), seconds, ctx.trace_id),
            ctx=ctx,
        )
        return await self._get_key(ctx, new), key

    async def revoke_api_key(self, ctx: Context, key_id: ApiKeyId) -> None:
        await run(
            self, "select kazsocial_revoke_api_key(%s, %s, %s, %s)",
            (ctx.tenant_id, acting_member(ctx, "api_key.manage"), key_id, ctx.trace_id), ctx=ctx,
        )

    @tenantless
    async def authenticate_api_key(self, presented: str) -> MachinePrincipal | None:
        """None for anything but a live key. A personal key holds only what its
        owner still holds."""
        head, dot, secret = presented.partition(".")
        if not (dot and secret and presented.isascii() and re.fullmatch(r"[0-9a-f]{32}", head)):
            return None
        tenant = TenantId(UUID(head))
        ctx = Context(
            tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="api-key",
        )
        digest = _digest(presented)
        row = await run(
            self,
            "select k.id, k.key_hash, k.kind, k.workspace_id, k.service_account_id, k.member_id, "
            "case when k.kind = 'personal' then array(select s from unnest(k.scopes) as s "
            "where kazsocial_member_may(k.tenant_id, k.member_id, s, k.workspace_id)) "
            "else k.scopes end as scopes "
            "from api_keys k left join service_accounts a "
            "on a.tenant_id = k.tenant_id and a.id = k.service_account_id "
            "where k.tenant_id = %s and k.key_hash = %s and k.revoked_at is null "
            "and (k.expires_at is null or k.expires_at > now()) "
            "and kazsocial_tenant_active(k.tenant_id) "
            "and (k.kind <> 'personal' or (k.member_id is not null "
            "and kazsocial_member_active(k.tenant_id, k.member_id))) "
            "and (k.kind <> 'service_account' or (a.id is not null and not a.disabled))",
            (tenant, digest), ctx=ctx,
        )
        if row is None or not hmac.compare_digest(bytes(row["key_hash"]), digest):
            return None
        method = (
            SignInMethod.SERVICE_ACCOUNT if row["kind"] == "service_account"
            else SignInMethod.API_KEY
        )
        return MachinePrincipal(
            tenant_id=tenant, method=method, scopes=frozenset(row["scopes"]),
            key_id=ApiKeyId(row["id"]), service_account_id=row["service_account_id"],
            member_id=row["member_id"], workspace_id=row["workspace_id"],
        )

    async def record_api_key_use(self, ctx: Context, key_id: ApiKeyId, ip: str) -> None:
        try:
            address = str(ipaddress.ip_address(ip))
        except ValueError:
            address = None
        await run(
            self,
            "update api_keys set last_used_at = now(), last_used_ip = %s::inet "
            "where tenant_id = %s and id = %s returning id",
            (address, ctx.tenant_id, key_id), ctx=ctx,
        )

    async def _change_account(
        self, ctx: Context, account_id, action: str, name: str = "", description: str = ""
    ) -> None:
        await run(
            self, "select kazsocial_service_account(%s, %s, %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id, acting_member(ctx, "service_account.manage"), account_id, action,
                name, description, ctx.trace_id,
            ),
            ctx=ctx,
        )

    async def _get_account(self, ctx: Context, account_id) -> ServiceAccount:
        row = await run(
            self,
            "select id, name, description, disabled from service_accounts "
            "where tenant_id = %s and id = %s",
            (ctx.tenant_id, account_id), ctx=ctx,
        )
        if row is None:
            raise missing()
        return _account(row)

    async def create_service_account(self, ctx: Context, name: str, description: str = "") -> ServiceAccount:
        if not name.strip():
            raise ConfigError("An account needs a name. الحساب يحتاج اسما.")
        account = ServiceAccountId(new_id())
        await self._change_account(ctx, account, "create", name.strip(), description)
        return await self._get_account(ctx, account)

    async def list_service_accounts(self, ctx: Context, page: PageRequest) -> PageOf[ServiceAccount]:
        limit, after = _cursor(page)
        rows = await run(
            self,
            "select id, name, description, disabled from service_accounts where tenant_id = %s "
            "and (cast(%s as uuid) is null or id > cast(%s as uuid)) order by id limit %s",
            (ctx.tenant_id, after, after, limit + 1), ctx=ctx, many=True,
        )
        return _page([_account(row) for row in rows], limit)

    async def set_service_account_disabled(
        self, ctx: Context, account_id: ServiceAccountId, disabled: bool
    ) -> ServiceAccount:
        await self._change_account(ctx, account_id, "disable" if disabled else "enable")
        return await self._get_account(ctx, account_id)

    async def delete_service_account(self, ctx: Context, account_id: ServiceAccountId) -> None:
        await self._change_account(ctx, account_id, "delete")

    async def add_workload_identity(self, ctx: Context, identity: WorkloadIdentity) -> WorkloadIdentity:
        self._not_wired()

    async def remove_workload_identity(self, ctx: Context, identity_id: WorkloadIdentityId) -> None:
        self._not_wired()

    async def exchange_workload_token(self, token: str) -> MachinePrincipal | None:
        self._not_wired()
