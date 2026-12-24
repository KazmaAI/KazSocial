"""Signing in and out, by every method, before and after the organisation is known.

Most of these run before an organisation is bound, so they take no context:
the organisation comes from the session, the connection or the user's
membership, never from what the browser claims. Every attempt is recorded as
a sign-in event, and every answer is the same for an unknown address and a
wrong password.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    BreachedPasswordPort,
    CodeDelivery,
    DeviceInfo,
    DirectoryPort,
    FederatedStart,
    FederationPort,
    HumanCheckPort,
    OneTimeTokenPort,
    PasskeyPort,
    PasswordPort,
    RecoveryCodePort,
    SecondFactor,
    SessionGrant,
    SessionStore,
    SignInMethod,
    SignInOutcome,
    SsoConnectionId,
    TotpPort,
    UserStore,
)
from kazsocial.modules.tenancy.ports import MemberStore


@dataclass(frozen=True, slots=True)
class SignInChoices:
    """What the sign-in page offers for an address (home-realm discovery)."""

    methods: tuple[SignInMethod, ...]
    connection_id: SsoConnectionId | None = None
    sso_required: bool = False


@dataclass(frozen=True, slots=True)
class SignInStep:
    """Where a sign-in stands: done (a session), or what it needs next."""

    outcome: SignInOutcome
    session: SessionGrant | None = None
    challenge_id: str | None = None
    factors: tuple[SecondFactor, ...] = ()
    federated: FederatedStart | None = None
    tenants: tuple[TenantId, ...] = ()


class SignInService:
    """Every way in and out."""

    def __init__(
        self,
        users: UserStore,
        passwords: PasswordPort,
        breached: BreachedPasswordPort,
        tokens: OneTimeTokenPort,
        totp: TotpPort,
        passkeys: PasskeyPort,
        recovery: RecoveryCodePort,
        federation: Mapping[str, FederationPort],
        directories: Mapping[str, DirectoryPort],
        sessions: SessionStore,
        policies: AccessPolicyStore,
        human: HumanCheckPort,
        members: MemberStore,
    ) -> None:
        self.users = users
        self.passwords = passwords
        self.breached = breached
        self.tokens = tokens
        self.totp = totp
        self.passkeys = passkeys
        self.recovery = recovery
        self.federation = federation
        self.directories = directories
        self.sessions = sessions
        self.policies = policies
        self.human = human
        self.members = members

    async def discover(self, email: str) -> SignInChoices:
        """Which methods an address may use, and whether its domain requires SSO."""
        not_wired("identity.home_realm_discovery")

    async def sign_up(
        self, email: str, password: str, display_name: str, locale: Locale, human_response: str, ip: str
    ) -> SignInStep:
        """Create an account (for individuals, or where the organisation allows it).

        The address is verified next.
        """
        not_wired("identity.sign_up")

    async def verify_email(self, token: str) -> bool:
        """Confirm an address from the link mailed to it."""
        not_wired("identity.email_verification")

    async def sign_in_password(self, email: str, password: str, device: DeviceInfo) -> SignInStep:
        """Sign in with an address and a password."""
        not_wired("identity.sign_in.password")

    async def send_magic_link(self, email: str, return_to: str) -> None:
        """Mail a single-use sign-in link; the answer is the same whether the address exists or not."""
        not_wired("identity.magic_link")

    async def redeem_magic_link(self, token: str, device: DeviceInfo) -> SignInStep:
        """Sign in from a mailed link."""
        not_wired("identity.magic_link")

    async def send_sign_in_code(self, email: str, delivery: CodeDelivery) -> str:
        """Send a short sign-in code by email, SMS, WhatsApp or voice; return the challenge id."""
        not_wired("identity.sign_in.code")

    async def verify_sign_in_code(self, challenge_id: str, code: str, device: DeviceInfo) -> SignInStep:
        """Sign in with a code."""
        not_wired("identity.sign_in.code")

    async def sign_in_passkey(self, response: Mapping[str, object], device: DeviceInfo) -> SignInStep:
        """Sign in with a passkey, with no password at all."""
        not_wired("identity.sign_in.passkey")

    async def begin_federated(
        self, connection_id: SsoConnectionId, return_to: str, login_hint: str | None = None
    ) -> FederatedStart:
        """Start sign-in through an identity provider (OIDC, SAML, national identity, social)."""
        not_wired("identity.sign_in.federated")

    async def complete_federated(
        self, connection_id: SsoConnectionId, flow_id: str, params: Mapping[str, str], device: DeviceInfo
    ) -> SignInStep:
        """Finish sign-in at the provider's callback; link or create the member as the connection allows."""
        not_wired("identity.sign_in.federated")

    async def poll_federated(
        self, connection_id: SsoConnectionId, flow_id: str, device: DeviceInfo
    ) -> SignInStep:
        """Wait for a push approval in a national identity app."""
        not_wired("identity.sign_in.push_approval")

    async def sign_in_directory(
        self, connection_id: SsoConnectionId, username: str, password: str, device: DeviceInfo
    ) -> SignInStep:
        """Sign in with a directory account (LDAP or Active Directory)."""
        not_wired("identity.sign_in.directory")

    async def second_factor(
        self, challenge_id: str, factor: SecondFactor, response: str, device: DeviceInfo
    ) -> SignInStep:
        """Answer the second step: an authenticator code, a passkey, a recovery code or a sent code."""
        not_wired("identity.mfa.challenge")

    async def forgot_password(self, email: str) -> None:
        """Mail a reset link; the answer is the same whether the address exists or not."""
        not_wired("identity.password_reset")

    async def reset_password(self, token: str, new_password: str) -> bool:
        """Set a new password from a reset link and end every session of the user."""
        not_wired("identity.password_reset")

    async def check_lockout(self, email: str) -> bool:
        """Whether an address is locked out after too many failures."""
        not_wired("identity.lockout")

    async def switch_organisation(self, token: str, tenant_id: TenantId) -> SessionGrant:
        """Move a session to another organisation the user belongs to."""
        not_wired("identity.tenant_switch")

    async def sign_out(self, token: str) -> str | None:
        """End a session; return the provider's sign-out URL when it has one."""
        not_wired("identity.sign_out")

    async def handle_provider_logout(self, connection_id: SsoConnectionId, params: Mapping[str, str]) -> int:
        """A sign-out started at the identity provider (back-channel or SAML single logout)."""
        not_wired("identity.sign_out.federated")
