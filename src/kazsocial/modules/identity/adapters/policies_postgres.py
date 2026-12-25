"""Sign-in policies and SSO connections, in Postgres.

Tables mfa_policies, ip_allowlists, sso_connections and tenant_settings.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.adapters.calls import acting_member, run, value
from kazsocial.modules.identity.ports import (
    AccessPolicies,
    AccessPolicyStore,
    IpAllowlist,
    IpAllowlistId,
    MfaPolicy,
    PasswordPolicy,
    SessionPolicy,
    SignInMethod,
    SsoConnection,
    SsoConnectionId,
    SsoEnforcement,
)


class PostgresAccessPolicies(Adapter, AccessPolicyStore):
    """Sign-in policies and SSO connections, in mfa_policies, ip_allowlists, sso_connections and
    tenant_settings.

    The sign-in rules are read, and the session policy saved, as a setting of
    the organisation. Every other method raises ``NotWired``: nothing enforces
    two-step, password, method, sign-up, network or SSO rules yet, and a rule
    that is saved and not enforced would mislead.
    """

    option_id = "identity.store.access_policies"

    async def get_policies(self, ctx: Context) -> AccessPolicies:
        rows = await value(
            self, "select kazsocial_tenant_settings_json(%s)", (ctx.tenant_id,), ctx=ctx)
        rows = json.loads(rows) if isinstance(rows, str) else rows
        found = {item["key"]: item["value"] for item in rows or ()}
        session = found.get("identity.policy.session")
        mfa = found.get("identity.policy.mfa") or {}
        return AccessPolicies(
            session=SessionPolicy() if session is None else SessionPolicy(**session),
            mfa=MfaPolicy(required=mfa.get("required") is True))

    async def set_mfa_policy(self, ctx: Context, policy: MfaPolicy) -> None:
        """Whether every member must use a second step. By ``settings.manage``, audited."""
        actor = acting_member(ctx, "settings.manage")
        if policy != MfaPolicy(required=policy.required):
            raise ConfigError(
                "Only requiring a second step of everyone is built. "
                "المبني هو اشتراط الخطوة الثانية على الجميع فقط.")
        await run(
            self, "select kazsocial_change_tenant_setting(%s, %s, %s, %s::jsonb, %s)",
            (ctx.tenant_id, actor, "identity.policy.mfa",
             json.dumps({"required": policy.required}), ctx.trace_id),
            ctx=ctx,
        )

    async def set_session_policy(self, ctx: Context, policy: SessionPolicy) -> None:
        """By a member with ``settings.manage``, audited. It counts for sessions
        made or moved into the organisation afterwards."""
        actor = acting_member(ctx, "settings.manage")
        if not (
            5 <= policy.idle_minutes <= 1440 and 1 <= policy.absolute_hours <= 720
            and 1 <= policy.max_sessions <= 50
        ) or policy.remember_days or policy.bind_to_ip:
            raise ConfigError(
                "Idle 5 to 1440 minutes, 1 to 720 hours, 1 to 50 sessions; remembering and "
                "network binding are not built. الخمول 5-1440 دقيقة، والمدة 1-720 ساعة، "
                "والجلسات 1-50؛ التذكر وربط الشبكة غير مبنيين."
            )
        await run(
            self, "select kazsocial_change_tenant_setting(%s, %s, %s, %s::jsonb, %s)",
            (
                ctx.tenant_id, actor, "identity.policy.session", json.dumps(asdict(policy)),
                ctx.trace_id,
            ),
            ctx=ctx,
        )

    async def set_password_policy(self, ctx: Context, policy: PasswordPolicy) -> None:
        self._not_wired()

    async def set_sso_enforcement(self, ctx: Context, enforcement: SsoEnforcement) -> None:
        self._not_wired()

    async def set_allowed_methods(self, ctx: Context, methods: frozenset[SignInMethod]) -> None:
        self._not_wired()

    async def set_self_sign_up(self, ctx: Context, allowed: bool) -> None:
        self._not_wired()

    async def list_ip_allowlists(self, ctx: Context) -> tuple[IpAllowlist, ...]:
        self._not_wired()

    async def save_ip_allowlist(self, ctx: Context, allowlist: IpAllowlist) -> IpAllowlist:
        self._not_wired()

    async def delete_ip_allowlist(self, ctx: Context, allowlist_id: IpAllowlistId) -> None:
        self._not_wired()

    async def list_connections(self, ctx: Context) -> tuple[SsoConnection, ...]:
        self._not_wired()

    async def get_connection(self, ctx: Context, connection_id: SsoConnectionId) -> SsoConnection:
        self._not_wired()

    async def save_connection(self, ctx: Context, connection: SsoConnection) -> SsoConnection:
        self._not_wired()

    async def delete_connection(self, ctx: Context, connection_id: SsoConnectionId) -> None:
        self._not_wired()

    async def connections_for_domain(self, domain: str) -> tuple[tuple[TenantId, SsoConnection], ...]:
        self._not_wired()

    async def connection_by_id(self, connection_id: SsoConnectionId) -> tuple[TenantId, SsoConnection] | None:
        self._not_wired()
