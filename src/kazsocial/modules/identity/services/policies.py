"""An organisation's sign-in rules: two-step, sessions, passwords, networks, methods and SSO."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    IpAllowlist,
    MfaPolicy,
    NetworkSurface,
    PasswordPolicy,
    SessionPolicy,
    SessionStore,
    SignInMethod,
    SsoEnforcement,
)


class AccessPolicyService:
    """Sets the organisation's sign-in rules and answers the network question."""

    def __init__(self, policies: AccessPolicyStore, sessions: SessionStore) -> None:
        self.policies = policies
        self.sessions = sessions

    async def set_mfa_policy(self, ctx: Context, policy: MfaPolicy) -> None:
        """Require a second step of every member. Some roles only, and asking again before
        a sensitive action, are refused: neither is built."""
        await self.policies.set_mfa_policy(ctx, policy)

    async def set_session_policy(self, ctx: Context, policy: SessionPolicy) -> None:
        """Set idle and absolute session timeouts and the session limit."""
        not_wired("identity.policy.session")

    async def set_password_policy(self, ctx: Context, policy: PasswordPolicy) -> None:
        """Set password length, history, breach checks, expiry and lockout."""
        not_wired("identity.policy.password")

    async def save_ip_allowlist(self, ctx: Context, allowlist: IpAllowlist) -> IpAllowlist:
        """Limit the web app, the API, SCIM or chat webhooks to networks.

        Refused when it would lock out the caller.
        """
        not_wired("identity.policy.ip_allowlist")

    async def check_network(self, ctx: Context, ip: str, surface: NetworkSurface) -> bool:
        """Whether an address may reach a surface of this organisation."""
        not_wired("identity.policy.network_check")

    async def set_allowed_methods(self, ctx: Context, methods: frozenset[SignInMethod]) -> None:
        """Choose which sign-in methods members may use."""
        not_wired("identity.policy.methods")

    async def set_self_sign_up(self, ctx: Context, allowed: bool) -> None:
        """Allow or refuse self sign-up into the organisation."""
        not_wired("identity.policy.self_sign_up")

    async def enforce_sso(self, ctx: Context, enforcement: SsoEnforcement) -> None:
        """Require single sign-on; refused until a working connection and a break-glass account exist."""
        not_wired("identity.sso.enforcement")
