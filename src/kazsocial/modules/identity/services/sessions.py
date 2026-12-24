"""Sessions and devices: timeouts, revocation, step-up, trusted devices and sign-in events."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId, UserId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    Device,
    DeviceId,
    DeviceInfo,
    OneTimeTokenPort,
    PasskeyPort,
    SecondFactor,
    Session,
    SessionId,
    SessionStore,
    SignInEvent,
    TotpPort,
)


class SessionService:
    """Keeps sessions within the organisation's policy."""

    def __init__(
        self,
        sessions: SessionStore,
        policies: AccessPolicyStore,
        totp: TotpPort,
        passkeys: PasskeyPort,
        tokens: OneTimeTokenPort,
    ) -> None:
        self.sessions = sessions
        self.policies = policies
        self.totp = totp
        self.passkeys = passkeys
        self.tokens = tokens

    async def my_sessions(self, ctx: Context) -> tuple[Session, ...]:
        """The signed-in person's sessions and where they are."""
        not_wired("identity.sessions.list")

    async def revoke_session(self, ctx: Context, session_id: SessionId) -> None:
        """Sign out one session."""
        not_wired("identity.sessions.revoke")

    async def revoke_member_sessions(self, ctx: Context, member_id: MemberId) -> int:
        """Sign a member out everywhere (an admin action, audited)."""
        not_wired("identity.sessions.revoke_all")

    async def enforce_policy(self, ctx: Context, session: Session, now: datetime) -> bool:
        """Whether a session is still within the idle and absolute timeouts and the session limit."""
        not_wired("identity.sessions.timeout")

    async def step_up(self, ctx: Context, session_id: SessionId, factor: SecondFactor, response: str) -> bool:
        """Ask for a fresh second factor before a sensitive action."""
        not_wired("identity.mfa.step_up")

    async def devices(self, ctx: Context, user_id: UserId) -> tuple[Device, ...]:
        """The devices a person signed in from."""
        not_wired("identity.devices")

    async def trust_device(self, ctx: Context, device_id: DeviceId) -> None:
        """Remember a device for the policy's number of days."""
        not_wired("identity.devices")

    async def forget_device(self, ctx: Context, device_id: DeviceId) -> None:
        """Forget a device and end its sessions."""
        not_wired("identity.devices")

    async def alert_new_device(self, ctx: Context, user_id: UserId, device: DeviceInfo) -> None:
        """Tell a person when their account is used from a device it has not seen."""
        not_wired("identity.new_device_alert")

    async def sign_in_events(
        self, ctx: Context, page: PageRequest, user_id: UserId | None = None
    ) -> PageOf[SignInEvent]:
        """Sign-in attempts into the organisation, for security review."""
        not_wired("identity.sign_in_events")
