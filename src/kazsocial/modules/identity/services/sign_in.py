"""Signing in and out, by every method, before and after the organisation is known.

Most of these run before an organisation is bound, so they take no context:
the organisation comes from the session, the connection or the user's
membership, never from what the browser claims. Every attempt is recorded as
a sign-in event, and every answer is the same for an unknown address and a
wrong password.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import TenantId, UserId, new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    AccountMail,
    BreachedPasswordPort,
    CodeDelivery,
    DeviceInfo,
    DirectoryPort,
    FederatedStart,
    FederationPort,
    HumanCheckPort,
    OneTimeTokenPort,
    PasskeyPort,
    PasswordPolicy,
    PasswordPort,
    RecoveryCodePort,
    SecondFactor,
    SessionGrant,
    SessionStore,
    SignInEvent,
    SignInMethod,
    SignInOutcome,
    SsoConnectionId,
    TokenPurpose,
    TotpPort,
    User,
    UserStore,
)
from kazsocial.modules.security.ports import RateLimiterPort, RateRule
from kazsocial.modules.tenancy.ports import MemberStore

logger = logging.getLogger(__name__)

#: Attempts counted per account and per network address, whether or not anyone
#: has the account, so that the answer tells nothing.
_ACCOUNT = RateRule("identity.sign_in.account", 10, 900)
_ADDRESS = RateRule("identity.sign_in.address", 50, 900)
_RESET = RateRule("identity.password_reset.account", 3, 3600)
_LOCK_AFTER = 10
_LOCKED_FOR = timedelta(minutes=15)
_CHALLENGE_FOR = timedelta(minutes=5)
_RESET_FOR = timedelta(hours=1)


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
        limiter: RateLimiterPort | None = None,
        mail: AccountMail | None = None,
    ) -> None:
        self.limiter = limiter
        self.mail = mail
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
        """Sign in with an address and a password.

        ``FAILED`` for a wrong password, an unknown address and a disabled
        account alike, and ``LOCKED`` alike after too many tries.
        """
        limiter = self._limiter()
        key = fold(email.strip())
        if not (
            (await limiter.hit_anonymous(_ADDRESS, device.ip)).allowed
            and (await limiter.hit_anonymous(_ACCOUNT, key)).allowed
        ):
            return SignInStep(SignInOutcome.LOCKED)
        user = await self._by_email(email)
        since = datetime.now(timezone.utc) - _LOCKED_FOR
        if user is not None and await self.sessions.failed_attempts(user.email, since) >= _LOCK_AFTER:
            return SignInStep(SignInOutcome.LOCKED)
        # An unknown address is compared with nothing, and takes as long.
        right = await self.passwords.verify_password(
            user.id if user is not None else UserId(new_id()), password)
        if user is None or user.disabled or not right:
            await self._record(user, email, SignInOutcome.FAILED, device)
            return SignInStep(SignInOutcome.FAILED)
        if await self.totp.enrolled(user.id):
            challenge = await self.tokens.issue_token(
                user.id, TokenPurpose.SECOND_FACTOR_CODE, _CHALLENGE_FOR)
            return SignInStep(
                SignInOutcome.NEEDS_SECOND_FACTOR, challenge_id=challenge,
                factors=(SecondFactor.TOTP, SecondFactor.RECOVERY_CODE),
            )
        return await self._signed_in(user, device, second_factor=False)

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
        """Answer the second step: an authenticator code or a recovery code.

        A challenge takes one answer. After a wrong one the person starts again
        with the password, and the failure counts towards the lock.
        """
        if factor not in (SecondFactor.TOTP, SecondFactor.RECOVERY_CODE):
            return SignInStep(SignInOutcome.FAILED)
        if not (await self._limiter().hit_anonymous(_ADDRESS, device.ip)).allowed:
            return SignInStep(SignInOutcome.LOCKED)
        user_id = await self.tokens.redeem_token(TokenPurpose.SECOND_FACTOR_CODE, challenge_id)
        user = None if user_id is None else await self.users.get_user(user_id)
        if user is None or user.disabled:
            return SignInStep(SignInOutcome.FAILED)
        check = self.totp.verify if factor is SecondFactor.TOTP else self.recovery.redeem
        if not await check(user.id, response):
            await self._record(user, user.email, SignInOutcome.FAILED, device)
            return SignInStep(SignInOutcome.FAILED)
        return await self._signed_in(user, device, second_factor=True)

    async def forgot_password(self, email: str) -> None:
        """Mail a reset link; the answer is the same whether the address exists or not."""
        if self.mail is None:
            raise ConfigError("No mail sender is set up. لم يُضبط مرسل البريد.")
        if not (await self._limiter().hit_anonymous(_RESET, fold(email.strip()))).allowed:
            return
        user = await self._by_email(email)
        if user is None or user.disabled:
            return
        token = await self.tokens.issue_token(user.id, TokenPurpose.PASSWORD_RESET, _RESET_FOR)
        try:
            await self.mail.password_reset(user.email, token, user.locale)
        except Exception as exc:
            # Raising would tell that the account exists. The error's words may
            # hold the address or the token, so only its kind is logged.
            logger.warning("A reset mail may not have been sent (%s).", type(exc).__name__)

    async def reset_password(self, token: str, new_password: str) -> bool:
        """Set a new password from a reset link and end every session of the user.

        False for a link that cannot be used. A password that is too weak is
        refused before the link is spent; one used before, after it.
        """
        problems = await self.passwords.strength_problems(new_password, PasswordPolicy())
        if problems:
            raise PolicyRefused(" ".join(problems), policy_id="identity.password_strength")
        user_id = await self.tokens.redeem_token(TokenPurpose.PASSWORD_RESET, token)
        user = None if user_id is None else await self.users.get_user(user_id)
        if user is None or user.disabled:
            return False
        if await self.passwords.used_before(user.id, new_password, PasswordPolicy().history):
            raise PolicyRefused(
                "That password was used before. Ask for a new link. "
                "استُخدمت كلمة المرور هذه من قبل. اطلب رابطا جديدا.",
                policy_id="identity.password_history",
            )
        await self.passwords.set_password(user.id, new_password)
        # The link reached the mailbox, so the address is proved.
        await self.users.update_user(user.id, {"email_verified": True})
        await self._limiter().reset_anonymous(_ACCOUNT, fold(user.email))
        return True

    async def check_lockout(self, email: str) -> bool:
        """Whether an address is locked out after too many failures."""
        not_wired("identity.lockout")

    async def switch_organisation(self, token: str, tenant_id: TenantId) -> SessionGrant:
        """Move a session to another organisation the user belongs to."""
        session = await self.sessions.resolve(token)
        if session is None:
            raise NotPermitted("identity.session")
        return await self.sessions.bind_tenant(session.id, tenant_id)

    async def sign_out(self, token: str) -> str | None:
        """End a session. No provider signs out yet, so there is no URL."""
        await self.sessions.end(token)
        return None

    async def handle_provider_logout(self, connection_id: SsoConnectionId, params: Mapping[str, str]) -> int:
        """A sign-out started at the identity provider (back-channel or SAML single logout)."""
        not_wired("identity.sign_out.federated")

    def _limiter(self) -> RateLimiterPort:
        if self.limiter is None:
            raise ConfigError("Sign-in needs a rate limiter. الدخول يحتاج محدد المعدل.")
        return self.limiter

    async def _by_email(self, email: str) -> User | None:
        """None also for text that is no address: the answer is the same."""
        try:
            return await self.users.find_by_email(email)
        except ConfigError:
            return None

    async def _record(
        self, user: User | None, email: str, outcome: SignInOutcome, device: DeviceInfo
    ) -> None:
        await self.sessions.record_sign_in(SignInEvent(
            at=datetime.now(timezone.utc), email=email, method=SignInMethod.PASSWORD,
            outcome=outcome, ip=device.ip, user_agent=device.user_agent,
            user_id=None if user is None else user.id,
        ))

    async def _signed_in(self, user: User, device: DeviceInfo, *, second_factor: bool) -> SignInStep:
        """A new session, in the organisation when there is exactly one."""
        await self._limiter().reset_anonymous(_ACCOUNT, fold(user.email))
        await self._record(user, user.email, SignInOutcome.SUCCEEDED, device)
        tenants = await self.users.tenants_of(user.id)
        session = await self.sessions.create(
            user.id, SignInMethod.PASSWORD, device,
            tenants[0] if len(tenants) == 1 else None, second_factor,
        )
        return SignInStep(SignInOutcome.SUCCEEDED, session=session, tenants=tenants)
