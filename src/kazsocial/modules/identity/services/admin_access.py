"""Exceptional access: break-glass emergency access and impersonation, both loudly audited."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    DeviceInfo,
    OneTimeTokenPort,
    SessionGrant,
    SessionStore,
    UserStore,
)


class AdminAccessService:
    """The ways in that bypass the usual ones, each recorded and announced."""

    def __init__(
        self,
        users: UserStore,
        sessions: SessionStore,
        tokens: OneTimeTokenPort,
        policies: AccessPolicyStore,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.tokens = tokens
        self.policies = policies

    async def prepare_break_glass(self, ctx: Context, holders: tuple[MemberId, ...]) -> None:
        """Seal an emergency credential, split between holders, for when SSO is down."""
        not_wired("identity.break_glass.setup")

    async def open_break_glass(self, token: str, reason: str, device: DeviceInfo) -> SessionGrant:
        """Sign in with the emergency credential; every owner and the security officer are told at once."""
        not_wired("identity.break_glass")

    async def close_break_glass(self, ctx: Context) -> None:
        """End emergency access and seal a new credential."""
        not_wired("identity.break_glass")

    async def impersonate(self, ctx: Context, member_id: MemberId, reason: str) -> SessionGrant:
        """Act as a member with their consent, read-only unless they allow more; off by default."""
        not_wired("identity.impersonation")

    async def end_impersonation(self, ctx: Context) -> None:
        """Stop acting as another member."""
        not_wired("identity.impersonation")
