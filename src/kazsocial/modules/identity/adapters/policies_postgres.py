"""Sign-in policies and SSO connections, in Postgres.

Tables mfa_policies, ip_allowlists, sso_connections and tenant_settings.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter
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

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.store.access_policies"

    async def get_policies(self, ctx: Context) -> AccessPolicies:
        self._not_wired()

    async def set_mfa_policy(self, ctx: Context, policy: MfaPolicy) -> None:
        self._not_wired()

    async def set_session_policy(self, ctx: Context, policy: SessionPolicy) -> None:
        self._not_wired()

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
