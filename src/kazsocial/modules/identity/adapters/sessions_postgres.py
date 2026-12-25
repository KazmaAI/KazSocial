"""Sessions in user_sessions. A token is stored only as its SHA-256."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import secrets
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId, UserId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.text import fold
from kazsocial.modules.identity.adapters.calls import acting_member, missing, run, value
from kazsocial.modules.identity.ports import (
    Device,
    DeviceId,
    DeviceInfo,
    Session,
    SessionGrant,
    SessionId,
    SessionPolicy,
    SessionStore,
    SignInEvent,
    SignInMethod,
    SignInOutcome,
)

#: Failures of one account before it is locked, and for how long.
LOCK_AFTER = 10
LOCK_MINUTES = 15


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).digest()


def _ip(text: str) -> str | None:
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return None


def _session(row) -> Session:
    return Session(
        id=SessionId(row["id"]), user_id=row["user_id"], method=SignInMethod(row["method"]),
        created_at=row["created_at"], last_seen_at=row["last_seen_at"] or row["created_at"],
        expires_at=row["expires_at"], ip="" if row["ip"] is None else str(row["ip"]),
        user_agent=str(row["user_agent"] or ""), tenant_id=row["active_tenant"],
        device_id=row["device_id"], second_factor_at=row["mfa_at"],
        impersonated_by=row["impersonated_by"],
    )


class PostgresSessionStore(Adapter, SessionStore):
    """Sessions in user_sessions.

    Sessions are created, resolved, moved to an organisation, rotated, listed
    and ended, and sign-in failures counted per account. Devices and the list
    of sign-in events raise ``NotWired``: nothing stores them yet.
    """

    option_id = "identity.sessions.postgres"

    async def _policy(self, tenant_id: TenantId | None) -> SessionPolicy:
        """The organisation's own timeouts and limit, or the defaults."""
        found = None
        if tenant_id is not None:
            rows = await value(
                self, "select kazsocial_tenant_settings_json(%s)", (tenant_id,))
            rows = json.loads(rows) if isinstance(rows, str) else rows
            found = next(
                (item["value"] for item in rows or () if item["key"] == "identity.policy.session"),
                None)
        return SessionPolicy() if found is None else SessionPolicy(**found)

    @tenantless
    async def create(
        self,
        user_id: UserId,
        method: SignInMethod,
        device: DeviceInfo,
        tenant_id: TenantId | None,
        second_factor: bool,
    ) -> SessionGrant:
        policy = await self._policy(tenant_id)
        token = secrets.token_urlsafe(32)
        session = SessionId(new_id())
        expires = await value(
            self,
            "select kazsocial_create_session(%s, %s, %s, %s, %s, %s, %s::inet, %s, %s, %s, %s, %s)",
            (
                session, user_id, _digest(token), tenant_id, method.value, device.device_id,
                _ip(device.ip), device.user_agent[:512], second_factor, policy.idle_minutes,
                policy.absolute_hours, policy.max_sessions,
            ),
        )
        return SessionGrant(session, token, expires)

    @tenantless
    async def resolve(self, token: str) -> Session | None:
        row = await run(self, "select * from kazsocial_resolve_session(%s)", (_digest(token),))
        return None if row is None else _session(row)

    @tenantless
    async def bind_tenant(self, session_id: SessionId, tenant_id: TenantId) -> SessionGrant:
        policy = await self._policy(tenant_id)
        token = secrets.token_urlsafe(32)
        expires = await value(
            self, "select kazsocial_bind_session(%s, %s, %s, %s, %s)",
            (session_id, _digest(token), tenant_id, policy.idle_minutes, policy.absolute_hours),
        )
        return SessionGrant(session_id, token, expires)

    @tenantless
    async def end(self, token: str) -> None:
        await run(self, "select kazsocial_end_session(%s)", (_digest(token),))

    async def _user_of(self, email: str) -> UserId | None:
        row = await run(self, "select id from kazsocial_find_user(null, %s)", (fold(email.strip()),))
        return None if row is None else UserId(row["id"])

    @tenantless
    async def record_sign_in(self, event: SignInEvent) -> None:
        """Counts a failure or clears the count of a known person. The attempt
        itself is not kept."""
        if event.user_id is None or event.outcome not in (
            SignInOutcome.SUCCEEDED, SignInOutcome.FAILED,
        ):
            return
        await run(
            self, "select kazsocial_note_sign_in(%s, %s, %s, %s)",
            (event.user_id, event.outcome is SignInOutcome.SUCCEEDED, LOCK_AFTER, LOCK_MINUTES),
        )

    @tenantless
    async def failed_attempts(self, email: str, since: datetime) -> int:
        """0 for an address nobody has; the rate limit counts those."""
        user = await self._user_of(email)
        return int(await value(
            self, "select kazsocial_failed_sign_ins(%s, %s)", (user, since)))

    async def list_sessions(self, ctx: Context, user_id: UserId) -> tuple[Session, ...]:
        rows = await run(
            self, "select * from kazsocial_list_sessions(%s, %s, %s)",
            (ctx.tenant_id, acting_member(ctx, "member.manage"), user_id), ctx=ctx, many=True,
        )
        return tuple(_session(row) for row in rows)

    async def _revoke(self, ctx: Context, user_id, session_id, keep) -> int:
        return int(await value(
            self, "select kazsocial_revoke_sessions(%s, %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id, acting_member(ctx, "member.manage"), user_id, session_id, keep,
                ctx.trace_id,
            ),
            ctx=ctx,
        ))

    async def revoke(self, ctx: Context, session_id: SessionId) -> None:
        await self._revoke(ctx, None, session_id, None)

    async def revoke_all(self, ctx: Context, user_id: UserId, keep: SessionId | None = None) -> int:
        if user_id is None:
            raise missing()
        return await self._revoke(ctx, user_id, None, keep)

    async def _change(self, ctx: Context, session_id, digest, second: bool):
        return await value(
            self, "select kazsocial_change_session(%s, %s, %s, %s, %s)",
            (ctx.tenant_id, acting_member(ctx, "identity.session"), session_id, digest, second),
            ctx=ctx,
        )

    async def mark_second_factor(self, ctx: Context, session_id: SessionId) -> None:
        await self._change(ctx, session_id, None, True)

    async def rotate(self, ctx: Context, session_id: SessionId) -> SessionGrant:
        token = secrets.token_urlsafe(32)
        expires = await self._change(ctx, session_id, _digest(token), False)
        return SessionGrant(session_id, token, expires)

    async def list_devices(self, ctx: Context, user_id: UserId) -> tuple[Device, ...]:
        self._not_wired()

    async def trust_device(self, ctx: Context, device_id: DeviceId, until: datetime) -> None:
        self._not_wired()

    async def forget_device(self, ctx: Context, device_id: DeviceId) -> None:
        self._not_wired()

    async def sign_in_events(
        self, ctx: Context, page: PageRequest, user_id: UserId | None = None
    ) -> PageOf[SignInEvent]:
        self._not_wired()
