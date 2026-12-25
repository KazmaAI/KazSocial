"""Identity: who a person or a program is, and how they prove it.

Users, their credentials and their sessions are global (``users``,
``user_identities``, ``user_credentials``, ``user_sessions``): one person may
belong to several organisations. Sign-in runs before any organisation is
known, so most credential methods are ``@tenantless``. Everything an
organisation configures (single sign-on, SCIM, API keys, service accounts,
IP allowlists, two-step policies, OAuth apps) is tenant-scoped.

A secret (a password, a token, a TOTP seed, a client secret) is never
returned twice and never stored in clear: a token is shown once and kept as a
digest, and configuration holds references into the vault.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import ClassVar, NewType, Protocol
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, TenantId, UserId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Port, tenantless

SessionId = NewType("SessionId", UUID)
DeviceId = NewType("DeviceId", UUID)
CredentialId = NewType("CredentialId", UUID)
SsoConnectionId = NewType("SsoConnectionId", UUID)
ScimTokenId = NewType("ScimTokenId", UUID)
ApiKeyId = NewType("ApiKeyId", UUID)
ServiceAccountId = NewType("ServiceAccountId", UUID)
WorkloadIdentityId = NewType("WorkloadIdentityId", UUID)
IpAllowlistId = NewType("IpAllowlistId", UUID)
OAuthClientId = NewType("OAuthClientId", UUID)
OAuthGrantId = NewType("OAuthGrantId", UUID)


# --- enums ---------------------------------------------------------------------------------------


class SignInMethod(StrEnum):
    """How a session or a call was authenticated."""

    PASSWORD = "password"
    MAGIC_LINK = "magic_link"
    PASSKEY = "passkey"
    EMAIL_CODE = "email_code"
    SMS_CODE = "sms_code"
    OIDC = "oidc"
    SAML = "saml"
    LDAP = "ldap"
    NATIONAL_ID = "national_id"
    SOCIAL = "social"
    DEVICE_CODE = "device_code"
    API_KEY = "api_key"
    SERVICE_ACCOUNT = "service_account"
    WORKLOAD_IDENTITY = "workload_identity"
    OAUTH_CLIENT = "oauth_client"
    BREAK_GLASS = "break_glass"
    IMPERSONATION = "impersonation"


class SecondFactor(StrEnum):
    TOTP = "totp"
    PASSKEY = "passkey"
    RECOVERY_CODE = "recovery_code"
    EMAIL_CODE = "email_code"
    SMS_CODE = "sms_code"


class SignInOutcome(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    NEEDS_SECOND_FACTOR = "needs_second_factor"
    NEEDS_SSO = "needs_sso"
    NEEDS_EMAIL_VERIFICATION = "needs_email_verification"
    NEEDS_PASSWORD_CHANGE = "needs_password_change"
    NEEDS_HUMAN_CHECK = "needs_human_check"
    LOCKED = "locked"
    DISABLED = "disabled"
    REFUSED_BY_NETWORK = "refused_by_network"  # outside the IP allowlist


class FederationProtocol(StrEnum):
    OIDC = "oidc"
    SAML2 = "saml2"
    LDAP = "ldap"
    NATIONAL_ID = "national_id"
    SOCIAL = "social"


class FlowKind(StrEnum):
    """What the browser or the person does to continue a federated sign-in."""

    REDIRECT = "redirect"  # follow a URL (OIDC, OAuth 2.0, SAML redirect binding)
    FORM_POST = "form_post"  # post a form (SAML POST binding)
    PUSH_APPROVAL = "push_approval"  # approve in a phone app, showing a number (Nafath-style)
    QR_CODE = "qr_code"  # scan a code with a phone app


class TokenPurpose(StrEnum):
    """What a one-time token or code is for; a token for one purpose never serves another."""

    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"
    MAGIC_LINK = "magic_link"
    SIGN_IN_CODE = "sign_in_code"
    SECOND_FACTOR_CODE = "second_factor_code"
    EMAIL_CHANGE = "email_change"
    ACCOUNT_DELETION = "account_deletion"
    BREAK_GLASS = "break_glass"


class CodeDelivery(StrEnum):
    """How a one-time code reaches a person."""

    EMAIL = "email"
    SMS = "sms"
    WHATSAPP = "messaging_app"
    VOICE = "voice"


class SsoEnforcement(StrEnum):
    OPTIONAL = "optional"
    REQUIRED_FOR_DOMAINS = "required_for_domains"  # addresses at the verified domains must use SSO
    REQUIRED_FOR_ALL = "required_for_all"  # everyone but the break-glass account


class ApiKeyKind(StrEnum):
    PERSONAL = "personal"  # acts as the member who made it, within its scopes
    WORKSPACE = "workspace"
    SERVICE_ACCOUNT = "service_account"


class NetworkSurface(StrEnum):
    """Where an IP allowlist applies."""

    WEB = "web"
    API = "api"
    SCIM = "scim"
    CHAT_WEBHOOKS = "chat_webhooks"


# --- values --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class User:
    """A person, across every organisation they belong to."""

    id: UserId
    email: str
    display_name: str
    email_verified: bool
    locale: Locale = Locale.EN
    disabled: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ExternalIdentity:
    """Who an identity provider says someone is."""

    protocol: FederationProtocol
    provider: str  # the option id of the adapter that read it
    subject: str  # the provider's stable id for the person, never an email
    email: str | None = None
    email_verified: bool = False
    display_name: str = ""
    groups: tuple[str, ...] = ()
    #: Further claims or attributes, without credentials. A national id is kept as a digest only.
    claims: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    ip: str
    user_agent: str
    label: str = ""
    device_id: DeviceId | None = None


@dataclass(frozen=True, slots=True)
class SessionGrant:
    """A new session; ``token`` goes to the client once and is kept only as a digest."""

    session_id: SessionId
    token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class Session:
    """``user_sessions``: one signed-in session."""

    __columns__: ClassVar[dict[str, str]] = {"second_factor_at": "mfa_at", "tenant_id": "active_tenant"}

    id: SessionId
    user_id: UserId
    method: SignInMethod
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    ip: str
    user_agent: str
    tenant_id: TenantId | None = None
    device_id: DeviceId | None = None
    second_factor_at: datetime | None = None
    #: The member who is acting as this session's user, when it is an impersonation.
    impersonated_by: UserId | None = None


@dataclass(frozen=True, slots=True)
class Device:
    id: DeviceId
    user_id: UserId
    label: str
    first_seen_at: datetime
    last_seen_at: datetime
    trusted_until: datetime | None = None


@dataclass(frozen=True, slots=True)
class SignInEvent:
    """One attempt to sign in, kept as a security event."""

    at: datetime
    email: str
    method: SignInMethod
    outcome: SignInOutcome
    ip: str
    user_agent: str
    user_id: UserId | None = None
    tenant_id: TenantId | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class TotpEnrolment:
    """The ``otpauth://`` URI to show as a QR code, once."""

    provisioning_uri: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class PasskeyCredential:
    id: CredentialId
    user_id: UserId
    label: str
    created_at: datetime
    last_used_at: datetime | None = None
    transports: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SsoConnection:
    """``sso_connections``: one identity provider an organisation signs in with.

    Secrets are vault references.
    """

    __columns__: ClassVar[dict[str, str]] = {"protocol": "kind", "just_in_time": "jit_provisioning"}

    id: SsoConnectionId
    protocol: FederationProtocol
    provider: str  # the option id of the adapter
    name: str
    domains: tuple[str, ...] = ()
    enforced: bool = False
    just_in_time: bool = True
    default_role_key: str = "viewer"
    #: Directory group to role key.
    group_roles: Mapping[str, str] = field(default_factory=dict)
    settings: Mapping[str, str] = field(default_factory=dict)
    secret_refs: Mapping[str, str] = field(default_factory=dict)
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class FederatedStart:
    """How a federated sign-in continues."""

    flow_id: str
    kind: FlowKind
    url: str | None = None
    form: Mapping[str, str] = field(default_factory=dict)
    #: A number or code the person compares in their phone app (push approval).
    display_code: str | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DirectoryEntry:
    subject: str
    email: str
    display_name: str
    groups: tuple[str, ...] = ()
    disabled: bool = False


@dataclass(frozen=True, slots=True)
class SyncReport:
    created: int
    updated: int
    disabled: int
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScimToken:
    """``scim_tokens``: a SCIM provisioning token (its digest only)."""

    __columns__: ClassVar[dict[str, str]] = {"label": "name"}

    id: ScimTokenId
    label: str
    created_at: datetime
    last_used_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ApiKey:
    """``api_keys``: an API key's record; the key itself is shown once and kept as a digest."""

    __columns__: ClassVar[dict[str, str]] = {"prefix": "key_prefix"}

    id: ApiKeyId
    name: str
    prefix: str  # the first characters, to recognise it
    kind: ApiKeyKind
    scopes: frozenset[str]
    workspace_id: WorkspaceId | None = None
    service_account_id: ServiceAccountId | None = None
    member_id: MemberId | None = None
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MachinePrincipal:
    """Who an API key, a workload token or an OAuth access token stands for."""

    tenant_id: TenantId
    method: SignInMethod
    scopes: frozenset[str]
    key_id: ApiKeyId | None = None
    service_account_id: ServiceAccountId | None = None
    member_id: MemberId | None = None
    workspace_id: WorkspaceId | None = None


@dataclass(frozen=True, slots=True)
class ServiceAccount:
    """``service_accounts``: a non-human member that signs in with keys."""

    id: ServiceAccountId
    name: str
    description: str = ""
    disabled: bool = False


@dataclass(frozen=True, slots=True)
class WorkloadIdentity:
    """``workload_identities``: trust an outside issuer's tokens for a service account (no long-lived key)."""

    id: WorkloadIdentityId
    service_account_id: ServiceAccountId
    issuer: str  # e.g. https://token.actions.githubusercontent.com
    subject_pattern: str
    audience: str


@dataclass(frozen=True, slots=True)
class IpAllowlist:
    """``ip_allowlists``: addresses allowed to reach a surface."""

    id: IpAllowlistId
    name: str
    cidrs: tuple[str, ...]
    surfaces: frozenset[NetworkSurface]
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class MfaPolicy:
    required: bool = False
    required_for_roles: frozenset[str] = frozenset()
    allowed_factors: frozenset[SecondFactor] = frozenset({SecondFactor.TOTP, SecondFactor.PASSKEY})
    remember_device_days: int = 0
    #: Ask for a fresh second factor before these permissions, within this many minutes.
    step_up_permissions: frozenset[str] = frozenset()
    step_up_minutes: int = 15
    phishing_resistant_only: bool = False


@dataclass(frozen=True, slots=True)
class SessionPolicy:
    idle_minutes: int = 30
    absolute_hours: int = 12
    max_sessions: int = 5
    remember_days: int = 0
    bind_to_ip: bool = False


@dataclass(frozen=True, slots=True)
class PasswordPolicy:
    min_length: int = 12
    check_breached: bool = True
    history: int = 5
    max_age_days: int = 0
    lockout_attempts: int = 10
    lockout_minutes: int = 15


@dataclass(frozen=True, slots=True)
class AccessPolicies:
    """An organisation's sign-in rules."""

    mfa: MfaPolicy = MfaPolicy()
    session: SessionPolicy = SessionPolicy()
    password: PasswordPolicy = PasswordPolicy()
    sso: SsoEnforcement = SsoEnforcement.OPTIONAL
    allowed_methods: frozenset[SignInMethod] = frozenset()
    self_sign_up: bool = False


@dataclass(frozen=True, slots=True)
class OAuthClient:
    """``oauth_clients``: a third-party app that may act for a member, within the scopes they grant."""

    id: OAuthClientId
    name: str
    redirect_uris: tuple[str, ...]
    scopes: frozenset[str]
    confidential: bool = True
    grant_types: tuple[str, ...] = ("authorization_code", "refresh_token")
    pkce_required: bool = True
    logo_ref: str = ""
    first_party: bool = False


@dataclass(frozen=True, slots=True)
class OAuthGrant:
    """``oauth_grants``: consent a member gave an OAuth client."""

    __columns__: ClassVar[dict[str, str]] = {"client_id": "oauth_client_id"}

    id: OAuthGrantId
    client_id: OAuthClientId
    member_id: MemberId
    scopes: frozenset[str]
    created_at: datetime
    last_used_at: datetime | None = None


# --- ports: users and local credentials ----------------------------------------------------------


class UserStore(Port):
    """People across organisations (``users``, ``user_identities``)."""

    @tenantless
    @abstractmethod
    async def get_user(self, user_id: UserId) -> User | None:
        """One user."""

    @tenantless
    @abstractmethod
    async def find_by_email(self, email: str) -> User | None:
        """The user with this address (compared folded)."""

    @tenantless
    @abstractmethod
    async def create_user(self, email: str, display_name: str, locale: Locale) -> User:
        """Create a user, unverified."""

    @tenantless
    @abstractmethod
    async def update_user(self, user_id: UserId, changes: Mapping[str, object]) -> User:
        """Change a user's name, language or verified address."""

    @tenantless
    @abstractmethod
    async def set_disabled(self, user_id: UserId, disabled: bool) -> None:
        """Disable a user everywhere, or enable them again."""

    @tenantless
    @abstractmethod
    async def delete_user(self, user_id: UserId) -> None:
        """Delete a user who belongs to no organisation any more."""

    @tenantless
    @abstractmethod
    async def link_identity(self, user_id: UserId, identity: ExternalIdentity) -> None:
        """Link a provider's identity to the user."""

    @tenantless
    @abstractmethod
    async def unlink_identity(self, user_id: UserId, provider: str, subject: str) -> None:
        """Unlink one provider's identity."""

    @tenantless
    @abstractmethod
    async def find_by_identity(self, provider: str, subject: str) -> User | None:
        """The user a provider's subject is linked to."""

    @tenantless
    @abstractmethod
    async def identities_of(self, user_id: UserId) -> tuple[ExternalIdentity, ...]:
        """Every linked provider identity."""

    @tenantless
    @abstractmethod
    async def tenants_of(self, user_id: UserId) -> tuple[TenantId, ...]:
        """The organisations the user is an active member of."""


class PasswordPort(Port):
    """Local passwords (``user_credentials``), hashed and never readable."""

    @tenantless
    @abstractmethod
    async def set_password(self, user_id: UserId, password: str) -> None:
        """Hash and store a new password."""

    @tenantless
    @abstractmethod
    async def verify_password(self, user_id: UserId, password: str) -> bool:
        """Whether *password* is the user's, in constant time; rehash when the parameters changed."""

    @tenantless
    @abstractmethod
    async def has_password(self, user_id: UserId) -> bool:
        """Whether the user has a local password at all."""

    @tenantless
    @abstractmethod
    async def strength_problems(self, password: str, policy: PasswordPolicy) -> tuple[str, ...]:
        """What makes *password* refused under *policy*; empty when it is accepted."""

    @tenantless
    @abstractmethod
    async def used_before(self, user_id: UserId, password: str, history: int) -> bool:
        """Whether *password* is one of the user's last *history* passwords."""

    @tenantless
    @abstractmethod
    async def changed_at(self, user_id: UserId) -> datetime | None:
        """When the password was last set."""

    @tenantless
    @abstractmethod
    async def remove_password(self, user_id: UserId) -> None:
        """Remove the local password (a user who signs in only through SSO)."""


class AccountMail(Protocol):
    """Sends a reset token to its address. The installation supplies it: no mail
    sender is built yet."""

    async def password_reset(self, email: str, token: str, locale: Locale) -> None: ...


class BreachedPasswordPort(Port):
    """Whether a password is known from public breaches."""

    @tenantless
    @abstractmethod
    async def is_breached(self, password: str) -> bool:
        """Whether *password* appears in the breach corpus; the password never leaves in clear."""


class OneTimeTokenPort(Port):
    """One-time tokens and codes: email verification, reset, magic link, sign-in codes."""

    @tenantless
    @abstractmethod
    async def issue_token(self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta) -> str:
        """A single-use token for a link; kept only as a digest."""

    @tenantless
    @abstractmethod
    async def redeem_token(self, purpose: TokenPurpose, token: str) -> UserId | None:
        """Spend a token in one step; ``None`` when it is unknown, used, expired or for another purpose."""

    @tenantless
    @abstractmethod
    async def issue_code(
        self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta, digits: int = 6
    ) -> tuple[str, str]:
        """A short numeric code; return ``(challenge_id, code)``. The caller delivers the code."""

    @tenantless
    @abstractmethod
    async def redeem_code(self, challenge_id: str, code: str) -> UserId | None:
        """Spend a code; a wrong code counts towards the challenge's attempt limit."""

    @tenantless
    @abstractmethod
    async def revoke_all(self, user_id: UserId, purpose: TokenPurpose) -> int:
        """Revoke every live token of *purpose* for the user."""


class TotpPort(Port):
    """Time-based one-time passwords (RFC 6238) as a second factor."""

    @tenantless
    @abstractmethod
    async def begin_enrolment(self, user_id: UserId, account_label: str) -> TotpEnrolment:
        """Create a pending seed and return its provisioning URI."""

    @tenantless
    @abstractmethod
    async def confirm_enrolment(self, user_id: UserId, code: str) -> bool:
        """Activate the pending seed when *code* matches it."""

    @tenantless
    @abstractmethod
    async def verify(self, user_id: UserId, code: str) -> bool:
        """Whether *code* is valid now; a code is accepted once."""

    @tenantless
    @abstractmethod
    async def enrolled(self, user_id: UserId) -> bool:
        """Whether the user has an active seed."""

    @tenantless
    @abstractmethod
    async def remove(self, user_id: UserId) -> None:
        """Remove the seed."""


class PasskeyPort(Port):
    """Passkeys and security keys (W3C WebAuthn, FIDO2), as a first or second factor."""

    @tenantless
    @abstractmethod
    async def registration_options(self, user_id: UserId) -> Mapping[str, object]:
        """``PublicKeyCredentialCreationOptions`` for the browser."""

    @tenantless
    @abstractmethod
    async def finish_registration(
        self, user_id: UserId, response: Mapping[str, object], label: str
    ) -> PasskeyCredential:
        """Verify the attestation and store the public key."""

    @tenantless
    @abstractmethod
    async def authentication_options(self, user_id: UserId | None) -> Mapping[str, object]:
        """``PublicKeyCredentialRequestOptions``; with no user, for a discoverable passkey."""

    @tenantless
    @abstractmethod
    async def finish_authentication(self, response: Mapping[str, object]) -> UserId | None:
        """Verify the assertion and its counter; the user it proves, or ``None``."""

    @tenantless
    @abstractmethod
    async def list_passkeys(self, user_id: UserId) -> tuple[PasskeyCredential, ...]:
        """The user's passkeys."""

    @tenantless
    @abstractmethod
    async def rename_passkey(self, credential_id: CredentialId, label: str) -> None:
        """Rename a passkey."""

    @tenantless
    @abstractmethod
    async def remove_passkey(self, credential_id: CredentialId) -> None:
        """Remove a passkey."""


class RecoveryCodePort(Port):
    """Single-use recovery codes for a lost second factor."""

    @tenantless
    @abstractmethod
    async def generate(self, user_id: UserId, count: int = 10) -> tuple[str, ...]:
        """Replace the user's codes; return the new ones, once."""

    @tenantless
    @abstractmethod
    async def redeem(self, user_id: UserId, code: str) -> bool:
        """Spend one code."""

    @tenantless
    @abstractmethod
    async def remaining(self, user_id: UserId) -> int:
        """How many codes are left."""


class HumanCheckPort(Port):
    """A check that a person, not a script, is signing up or signing in."""

    @tenantless
    @abstractmethod
    async def challenge(self) -> Mapping[str, object]:
        """What the page needs to show the check (a site key, or a proof-of-work puzzle)."""

    @tenantless
    @abstractmethod
    async def verify(self, response: str, remote_ip: str) -> bool:
        """Whether the page's answer passes."""


# --- ports: federation ---------------------------------------------------------------------------


class FederationPort(Port):
    """Sign-in through an identity provider: OIDC, SAML 2.0, national identity, social sign-in.

    Every method runs before the organisation is known, except
    :meth:`test_connection`. The connection is looked up first (from the
    callback path or the email domain) and passed in, so the adapter never
    chooses which organisation a sign-in lands in.
    """

    @tenantless
    @abstractmethod
    async def begin(
        self, connection: SsoConnection, return_to: str, login_hint: str | None = None
    ) -> FederatedStart:
        """Start a sign-in: a redirect, a form to post, or a push approval to wait for."""

    @tenantless
    @abstractmethod
    async def complete(
        self, connection: SsoConnection, flow_id: str, params: Mapping[str, str]
    ) -> ExternalIdentity:
        """Finish a redirect or form sign-in: check state, nonce, signature, audience and time."""

    @tenantless
    @abstractmethod
    async def poll(self, connection: SsoConnection, flow_id: str) -> ExternalIdentity | None:
        """For a push approval: the identity once approved, ``None`` while waiting."""

    @tenantless
    @abstractmethod
    async def service_provider_metadata(self, connection: SsoConnection) -> str:
        """What the provider needs from KazSocial (SAML SP metadata, OIDC redirect URIs)."""

    @tenantless
    @abstractmethod
    async def refresh_provider_metadata(self, connection: SsoConnection) -> None:
        """Fetch the provider's keys and metadata again (JWKS, IdP certificates), pinned."""

    @tenantless
    @abstractmethod
    async def logout_url(
        self, connection: SsoConnection, subject: str, session_hint: str | None
    ) -> str | None:
        """Where to send the browser to sign out at the provider, if it supports it."""

    @tenantless
    @abstractmethod
    async def handle_logout(self, connection: SsoConnection, params: Mapping[str, str]) -> tuple[str, ...]:
        """A provider-initiated sign-out (back-channel or SLO); the subjects to sign out."""

    @abstractmethod
    async def test_connection(self, ctx: Context, connection: SsoConnection) -> tuple[str, ...]:
        """What is wrong with the connection's settings; empty when it works."""


class DirectoryPort(Port):
    """A directory of people and groups: LDAP, Active Directory, cloud directories."""

    @tenantless
    @abstractmethod
    async def authenticate(
        self, connection: SsoConnection, username: str, password: str
    ) -> ExternalIdentity | None:
        """Bind as the user (LDAP sign-in); the identity, or ``None`` when refused."""

    @abstractmethod
    async def search(
        self, ctx: Context, connection: SsoConnection, query: str, limit: int = 25
    ) -> tuple[DirectoryEntry, ...]:
        """People matching *query*, to invite or to pick as approvers."""

    @abstractmethod
    async def groups_of(self, ctx: Context, connection: SsoConnection, subject: str) -> tuple[str, ...]:
        """The groups a person is in, nested groups included."""

    @abstractmethod
    async def sync(self, ctx: Context, connection: SsoConnection) -> SyncReport:
        """Bring members and their group roles in line with the directory."""

    @abstractmethod
    async def test_connection(self, ctx: Context, connection: SsoConnection) -> tuple[str, ...]:
        """What is wrong with the connection's settings; empty when it works."""


class ProvisioningPort(Port):
    """KazSocial as a SCIM 2.0 service provider (RFC 7643, RFC 7644), and its tokens (``scim_tokens``)."""

    @tenantless
    @abstractmethod
    async def authenticate(self, bearer_token: str) -> TenantId | None:
        """The organisation a SCIM bearer token belongs to."""

    @abstractmethod
    async def service_provider_config(self, ctx: Context) -> Mapping[str, object]:
        """``/ServiceProviderConfig``, ``/ResourceTypes`` and ``/Schemas`` content."""

    @abstractmethod
    async def list_resources(
        self, ctx: Context, resource_type: str, scim_filter: str | None, start_index: int, count: int
    ) -> Mapping[str, object]:
        """A SCIM ``ListResponse`` of Users or Groups."""

    @abstractmethod
    async def get_resource(self, ctx: Context, resource_type: str, resource_id: str) -> Mapping[str, object]:
        """One User or Group."""

    @abstractmethod
    async def create_resource(
        self, ctx: Context, resource_type: str, body: Mapping[str, object]
    ) -> Mapping[str, object]:
        """Create a User (a member) or a Group (mapped to roles)."""

    @abstractmethod
    async def replace_resource(
        self, ctx: Context, resource_type: str, resource_id: str, body: Mapping[str, object]
    ) -> Mapping[str, object]:
        """Replace a User or Group."""

    @abstractmethod
    async def patch_resource(
        self,
        ctx: Context,
        resource_type: str,
        resource_id: str,
        operations: tuple[Mapping[str, object], ...],
    ) -> Mapping[str, object]:
        """Apply SCIM PATCH operations (deactivating a User suspends the member)."""

    @abstractmethod
    async def delete_resource(self, ctx: Context, resource_type: str, resource_id: str) -> None:
        """Delete a User (removes the member) or a Group."""

    @abstractmethod
    async def bulk(self, ctx: Context, operations: tuple[Mapping[str, object], ...]) -> Mapping[str, object]:
        """A SCIM ``/Bulk`` request."""

    @abstractmethod
    async def issue_token(self, ctx: Context, label: str) -> tuple[ScimToken, str]:
        """A new SCIM token; the token is returned once."""

    @abstractmethod
    async def list_tokens(self, ctx: Context) -> tuple[ScimToken, ...]:
        """The organisation's SCIM tokens."""

    @abstractmethod
    async def revoke_token(self, ctx: Context, token_id: ScimTokenId) -> None:
        """Revoke a SCIM token."""


# --- ports: sessions, machine access, policies, OAuth -------------------------------------------


class SessionStore(Port):
    """Signed-in sessions, devices and sign-in events (``user_sessions``, ``security_events``)."""

    @tenantless
    @abstractmethod
    async def create(
        self,
        user_id: UserId,
        method: SignInMethod,
        device: DeviceInfo,
        tenant_id: TenantId | None,
        second_factor: bool,
    ) -> SessionGrant:
        """Start a session, optionally already bound to an organisation."""

    @tenantless
    @abstractmethod
    async def resolve(self, token: str) -> Session | None:
        """The live session a presented token belongs to; touches its idle timer."""

    @tenantless
    @abstractmethod
    async def bind_tenant(self, session_id: SessionId, tenant_id: TenantId) -> SessionGrant:
        """Switch the session to another organisation the user belongs to (a new token)."""

    @tenantless
    @abstractmethod
    async def end(self, token: str) -> None:
        """Sign out the session a token belongs to."""

    @tenantless
    @abstractmethod
    async def record_sign_in(self, event: SignInEvent) -> None:
        """Keep one sign-in attempt, successful or not."""

    @tenantless
    @abstractmethod
    async def failed_attempts(self, email: str, since: datetime) -> int:
        """Failed attempts for an address since *since*, for lockout."""

    @abstractmethod
    async def list_sessions(self, ctx: Context, user_id: UserId) -> tuple[Session, ...]:
        """A user's live sessions in this organisation."""

    @abstractmethod
    async def revoke(self, ctx: Context, session_id: SessionId) -> None:
        """End one session."""

    @abstractmethod
    async def revoke_all(self, ctx: Context, user_id: UserId, keep: SessionId | None = None) -> int:
        """End every session of a user in this organisation, except *keep*."""

    @abstractmethod
    async def mark_second_factor(self, ctx: Context, session_id: SessionId) -> None:
        """Record a fresh second factor (a step-up) on the session."""

    @abstractmethod
    async def rotate(self, ctx: Context, session_id: SessionId) -> SessionGrant:
        """Give the session a new token (after a privilege change), ending the old one."""

    @abstractmethod
    async def list_devices(self, ctx: Context, user_id: UserId) -> tuple[Device, ...]:
        """The devices a user has signed in from."""

    @abstractmethod
    async def trust_device(self, ctx: Context, device_id: DeviceId, until: datetime) -> None:
        """Skip the second factor on this device until *until*, when the policy allows."""

    @abstractmethod
    async def forget_device(self, ctx: Context, device_id: DeviceId) -> None:
        """Forget a device and end its sessions."""

    @abstractmethod
    async def sign_in_events(
        self, ctx: Context, page: PageRequest, user_id: UserId | None = None
    ) -> PageOf[SignInEvent]:
        """Sign-in attempts into this organisation."""


class MachineAccessStore(Port):
    """API keys, service accounts and workload identity (``api_keys``, ``service_accounts``)."""

    @abstractmethod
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
        """A new key; the key itself is returned once."""

    @abstractmethod
    async def list_api_keys(
        self,
        ctx: Context,
        page: PageRequest,
        *,
        member_id: MemberId | None = None,
        service_account_id: ServiceAccountId | None = None,
    ) -> PageOf[ApiKey]:
        """API keys, optionally of one member or service account."""

    async def update_api_key(
        self, ctx: Context, key_id: ApiKeyId, name: str, scopes: frozenset[str],
        expires_at: datetime,
    ) -> ApiKey:
        """Change a live key's name, scopes and end date."""
        self._not_wired()

    @abstractmethod
    async def rotate_api_key(self, ctx: Context, key_id: ApiKeyId, overlap: timedelta) -> tuple[ApiKey, str]:
        """A replacement key; the old one keeps working for *overlap*."""

    @abstractmethod
    async def revoke_api_key(self, ctx: Context, key_id: ApiKeyId) -> None:
        """Revoke a key now."""

    @tenantless
    @abstractmethod
    async def authenticate_api_key(self, presented: str) -> MachinePrincipal | None:
        """Who a presented key stands for, compared in constant time."""

    @abstractmethod
    async def record_api_key_use(self, ctx: Context, key_id: ApiKeyId, ip: str) -> None:
        """Note when and from where a key was last used."""

    @abstractmethod
    async def create_service_account(self, ctx: Context, name: str, description: str = "") -> ServiceAccount:
        """A non-human principal that holds roles like a member."""

    @abstractmethod
    async def list_service_accounts(self, ctx: Context, page: PageRequest) -> PageOf[ServiceAccount]:
        """The organisation's service accounts."""

    @abstractmethod
    async def set_service_account_disabled(
        self, ctx: Context, account_id: ServiceAccountId, disabled: bool
    ) -> ServiceAccount:
        """Disable a service account and every key of it, or enable it again."""

    @abstractmethod
    async def delete_service_account(self, ctx: Context, account_id: ServiceAccountId) -> None:
        """Delete a service account and revoke its keys."""

    @abstractmethod
    async def add_workload_identity(self, ctx: Context, identity: WorkloadIdentity) -> WorkloadIdentity:
        """Trust an outside issuer for a service account."""

    @abstractmethod
    async def remove_workload_identity(self, ctx: Context, identity_id: WorkloadIdentityId) -> None:
        """Stop trusting an outside issuer."""

    @tenantless
    @abstractmethod
    async def exchange_workload_token(self, token: str) -> MachinePrincipal | None:
        """Exchange an outside OIDC token (CI, Kubernetes, cloud) for a service account's access."""


class AccessPolicyStore(Port):
    """Sign-in policies and SSO connections (``mfa_policies``, ``ip_allowlists``, ``sso_connections``)."""

    @abstractmethod
    async def get_policies(self, ctx: Context) -> AccessPolicies:
        """The organisation's sign-in rules."""

    @abstractmethod
    async def set_mfa_policy(self, ctx: Context, policy: MfaPolicy) -> None:
        """Save the two-step policy."""

    @abstractmethod
    async def set_session_policy(self, ctx: Context, policy: SessionPolicy) -> None:
        """Save the session timeouts and limits."""

    @abstractmethod
    async def set_password_policy(self, ctx: Context, policy: PasswordPolicy) -> None:
        """Save the password rules."""

    @abstractmethod
    async def set_sso_enforcement(self, ctx: Context, enforcement: SsoEnforcement) -> None:
        """Require single sign-on for some or all members."""

    @abstractmethod
    async def set_allowed_methods(self, ctx: Context, methods: frozenset[SignInMethod]) -> None:
        """Which sign-in methods members of this organisation may use."""

    @abstractmethod
    async def set_self_sign_up(self, ctx: Context, allowed: bool) -> None:
        """Whether people may sign up into this organisation on their own."""

    @abstractmethod
    async def list_ip_allowlists(self, ctx: Context) -> tuple[IpAllowlist, ...]:
        """The organisation's IP allowlists."""

    @abstractmethod
    async def save_ip_allowlist(self, ctx: Context, allowlist: IpAllowlist) -> IpAllowlist:
        """Create or change an allowlist."""

    @abstractmethod
    async def delete_ip_allowlist(self, ctx: Context, allowlist_id: IpAllowlistId) -> None:
        """Delete an allowlist."""

    @abstractmethod
    async def list_connections(self, ctx: Context) -> tuple[SsoConnection, ...]:
        """The organisation's SSO and directory connections."""

    @abstractmethod
    async def get_connection(self, ctx: Context, connection_id: SsoConnectionId) -> SsoConnection:
        """One connection."""

    @abstractmethod
    async def save_connection(self, ctx: Context, connection: SsoConnection) -> SsoConnection:
        """Create or change a connection."""

    @abstractmethod
    async def delete_connection(self, ctx: Context, connection_id: SsoConnectionId) -> None:
        """Delete a connection."""

    @tenantless
    @abstractmethod
    async def connections_for_domain(self, domain: str) -> tuple[tuple[TenantId, SsoConnection], ...]:
        """Home-realm discovery: the connections that claim an email domain."""

    @tenantless
    @abstractmethod
    async def connection_by_id(self, connection_id: SsoConnectionId) -> tuple[TenantId, SsoConnection] | None:
        """A connection and its organisation, for a callback that arrives before any tenant is known."""


class OAuthServerPort(Port):
    """KazSocial as an OAuth 2.0 authorisation server for third-party apps.

    Tables ``oauth_clients`` and ``oauth_grants``.
    """

    @abstractmethod
    async def register_client(self, ctx: Context, client: OAuthClient) -> tuple[OAuthClient, str | None]:
        """Register an app; a confidential app's secret is returned once."""

    @abstractmethod
    async def list_clients(self, ctx: Context, page: PageRequest) -> PageOf[OAuthClient]:
        """The organisation's registered apps."""

    @abstractmethod
    async def update_client(self, ctx: Context, client: OAuthClient) -> OAuthClient:
        """Change an app's name, redirect URIs or allowed scopes."""

    @abstractmethod
    async def rotate_client_secret(self, ctx: Context, client_id: OAuthClientId) -> str:
        """A new secret, returned once."""

    @abstractmethod
    async def delete_client(self, ctx: Context, client_id: OAuthClientId) -> None:
        """Delete an app and revoke every grant and token of it."""

    @tenantless
    @abstractmethod
    async def register_dynamic(self, metadata: Mapping[str, object]) -> Mapping[str, object]:
        """Dynamic client registration (RFC 7591), when the operator allows it."""

    @tenantless
    @abstractmethod
    async def validate_authorization(self, params: Mapping[str, str]) -> Mapping[str, object]:
        """Check an authorisation request (client, redirect URI, scopes, PKCE) before consent."""

    @abstractmethod
    async def issue_authorization_code(
        self,
        ctx: Context,
        client_id: OAuthClientId,
        scopes: frozenset[str],
        redirect_uri: str,
        code_challenge: str,
    ) -> str:
        """After the member consents: a single-use authorisation code."""

    @tenantless
    @abstractmethod
    async def token(self, form: Mapping[str, str]) -> Mapping[str, object]:
        """The token endpoint: code, refresh token, client credentials and device code grants."""

    @tenantless
    @abstractmethod
    async def device_authorization(self, form: Mapping[str, str]) -> Mapping[str, object]:
        """Start the device authorisation grant (RFC 8628), for the CLI and devices without a browser."""

    @abstractmethod
    async def approve_device(self, ctx: Context, user_code: str, scopes: frozenset[str]) -> None:
        """A signed-in member approves a device code."""

    @tenantless
    @abstractmethod
    async def introspect(self, token: str) -> Mapping[str, object]:
        """Token introspection (RFC 7662)."""

    @tenantless
    @abstractmethod
    async def revoke(self, token: str) -> None:
        """Token revocation (RFC 7009)."""

    @tenantless
    @abstractmethod
    async def server_metadata(self) -> Mapping[str, object]:
        """Authorisation server metadata (RFC 8414)."""

    @tenantless
    @abstractmethod
    async def jwks(self) -> Mapping[str, object]:
        """The public keys tokens are signed with."""

    @abstractmethod
    async def list_grants(
        self, ctx: Context, page: PageRequest, member_id: MemberId | None = None
    ) -> PageOf[OAuthGrant]:
        """The apps members have authorised."""

    @abstractmethod
    async def revoke_grant(self, ctx: Context, grant_id: OAuthGrantId) -> None:
        """Take back an app's access and its tokens."""
