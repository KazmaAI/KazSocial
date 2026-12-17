"""Secrets and the security controls around them.

This module is the security area's contracts: the vault and key management,
ciphers for envelope and column encryption, masking by key and by value, the
pinned outbound HTTP client, rate limits, request signing, the guard on
inbound requests, security events and secret scanning.

No secret travels (docs/03-lessons.md, lesson 10). Settings and rows hold a
:class:`SecretRef` (``secret://<uuid>``), never the value. A value read from
the vault is a :class:`SecretValue`, which never prints itself.
"""

from __future__ import annotations

import re
from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.errors import ConfigError, not_wired
from kazmax.kernel.base import Port, tenantless

SecretRefId = NewType("SecretRefId", UUID)
KeyId = NewType("KeyId", UUID)

#: The scheme of a secret reference in settings: ``secret://<uuid>``.
SECRET_URI_SCHEME = "secret"

#: What a masked value is replaced with: no length hint, no last four.
MASK = "****"

#: Key-name fragments whose values are secrets, matched on ``.``/``_``/``-`` boundaries.
SECRET_KEY_FRAGMENTS: tuple[str, ...] = (
    "api_key", "apikey", "token", "secret", "password", "passphrase", "passwd",
    "credential", "private_key", "authorization", "cookie", "session", "bearer",
    "access_key", "access_key_id", "client_secret", "signing_key", "webhook_secret",
    "dsn", "connection_string",
)

#: Credentials recognised by their value. Each pattern must stay linear on hostile text.
TOKEN_SHAPE_NAMES: tuple[str, ...] = (
    "authorization_header", "bearer_token", "oauth1_token", "openai_key", "anthropic_key",
    "slack_token", "telegram_bot_token", "discord_bot_token", "github_token",
    "google_api_key", "aws_access_key_id", "azure_connection_string", "stripe_key",
    "jwt", "pem_private_key", "url_password",
)


# --- references and values ------------------------------------------------


class SecretProvider(StrEnum):
    BUILTIN = "builtin"
    HASHICORP_VAULT = "hashicorp_vault"
    AWS_SECRETS_MANAGER = "aws_secrets_manager"
    AZURE_KEY_VAULT = "azure_key_vault"
    GCP_SECRET_MANAGER = "gcp_secret_manager"
    KUBERNETES = "kubernetes"
    MOUNTED_FILES = "mounted_files"
    ENVIRONMENT = "environment"


@dataclass(frozen=True, slots=True)
class SecretRef:
    """A pointer into the vault: what settings and rows hold instead of a secret."""

    id: SecretRefId
    provider: SecretProvider = SecretProvider.BUILTIN
    version: int | None = None

    def uri(self) -> str:
        """The reference as ``secret://<uuid>``."""
        return f"{SECRET_URI_SCHEME}://{self.id}"


def parse_secret_uri(text: str) -> SecretRef:
    """The reference in ``secret://<uuid>``; ``ConfigError`` for anything else."""
    prefix = f"{SECRET_URI_SCHEME}://"
    if not text.startswith(prefix):
        raise ConfigError("A secret setting must be a vault reference (secret://...).")
    try:
        return SecretRef(SecretRefId(UUID(text[len(prefix):])))
    except ValueError as exc:
        raise ConfigError("The vault reference is not a valid identifier.") from exc


@dataclass(frozen=True, slots=True, eq=False)
class SecretValue:
    """A secret read from the vault. It never prints or logs, and compares only by identity."""

    _value: str = field(repr=False)

    def reveal(self) -> str:
        """The secret itself: pass it straight to the call that needs it, never further."""
        return self._value

    def __repr__(self) -> str:
        return f"SecretValue({MASK})"

    __str__ = __repr__


@dataclass(frozen=True, slots=True)
class SecretMeta:
    ref: SecretRef
    name: str
    purpose: str
    created_at: datetime
    rotated_at: datetime | None = None
    rotation_days: int | None = None
    versions: int = 1


# --- keys and ciphers --------------------------------------------------------


class KeyPurpose(StrEnum):
    VAULT = "vault"
    COLUMN = "column"
    BLIND_INDEX = "blind_index"
    AUDIT_SEAL = "audit_seal"
    PSEUDONYM = "pseudonym"
    WEBHOOK_SIGNING = "webhook_signing"
    BACKUP = "backup"


class KeyStatus(StrEnum):
    ACTIVE = "active"
    RETIRING = "retiring"  # still decrypts, no longer encrypts
    RETIRED = "retired"
    DESTROYED = "destroyed"


@dataclass(frozen=True, slots=True)
class KeyVersion:
    """``encryption_keys``: one version of a key; never key material in clear."""

    __columns__: ClassVar[dict[str, str]] = {"key_id": "id"}

    key_id: KeyId
    version: int
    purpose: KeyPurpose
    status: KeyStatus
    provider: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class WrappedKey:
    """A data key encrypted by a key-encryption key. Never key material in clear."""

    key_id: KeyId
    version: int
    ciphertext: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class Sealed:
    """An envelope: data encrypted by a data key, and that key wrapped by the KMS."""

    algorithm: str
    nonce: bytes = field(repr=False)
    ciphertext: bytes = field(repr=False)
    wrapped_key: WrappedKey = field(repr=False)


# --- outbound HTTP -------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ClientCertificate:
    """A client certificate for mutual TLS; both parts are vault references."""

    certificate: SecretRef
    private_key: SecretRef
    ca_bundle: SecretRef | None = None


#: A Telegram bot token sits in the path ``/bot<token>/``. Mask that segment.
_BOT_TOKEN = re.compile(r"/bot[^/?#\s\"']+")


def redact_secrets(text: str) -> str:
    """Replace a bot token in a URL path with ``/bot***``. No length hint remains."""
    return _BOT_TOKEN.sub("/bot***", text)


@dataclass(frozen=True, slots=True)
class OutboundRequest:
    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = field(default=None, repr=False)
    timeout_s: float = 30.0
    max_bytes: int = 10 * 1024 * 1024
    #: Plain ``http`` is refused unless this is set.
    allow_http: bool = False
    #: Private and loopback addresses are refused unless this is set.
    allow_private: bool = False
    #: A local service: public addresses are refused. Private ones need ``allow_private``.
    local_only: bool = False
    #: Redirects are never followed blindly; each hop is checked when this is set.
    follow_checked_redirects: bool = False
    client_certificate: ClientCertificate | None = None

    def __repr__(self) -> str:
        url = redact_secrets(self.url)
        return (
            f"OutboundRequest(method={self.method!r}, url={url!r}, timeout_s={self.timeout_s!r}, "
            f"max_bytes={self.max_bytes!r}, allow_http={self.allow_http!r}, "
            f"allow_private={self.allow_private!r}, local_only={self.local_only!r}, "
            f"follow_checked_redirects={self.follow_checked_redirects!r})"
        )


@dataclass(frozen=True, slots=True)
class OutboundResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes = field(repr=False)
    peer_ip: str = ""
    elapsed_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class AddressVerdict:
    allowed: bool
    #: A safe reason when refused: private, loopback, link-local, metadata, reserved, unresolved.
    reason: str = ""
    addresses: tuple[str, ...] = ()


# --- rate limits ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RateRule:
    name: str
    limit: int
    window_s: float
    burst: int = 0


@dataclass(frozen=True, slots=True)
class RateDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_s: float = 0.0


# --- signing -------------------------------------------------------------------


class SignatureAlgorithm(StrEnum):
    HMAC_SHA256 = "hmac_sha256"
    ED25519 = "ed25519"


# --- inbound requests ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ClientIdentity:
    """Who a client certificate names, after it was checked against the trusted CAs."""

    subject: str
    issuer: str
    fingerprint_sha256: str
    not_after: datetime


class Surface(StrEnum):
    """Where a request arrives, for IP allowlists and rate limits."""

    UI = "ui"
    API = "api"
    SCIM = "scim"
    WEBHOOK = "webhook"
    SIGN_IN = "sign_in"


# --- security events -----------------------------------------------------------------


class SecuritySeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class SecurityEventKind(StrEnum):
    SIGN_IN_FAILED = "sign_in_failed"
    SIGN_IN_LOCKED = "sign_in_locked"
    MFA_FAILED = "mfa_failed"
    RATE_LIMITED = "rate_limited"
    CSRF_REJECTED = "csrf_rejected"
    IP_REFUSED = "ip_refused"
    CERTIFICATE_REFUSED = "certificate_refused"
    SSRF_BLOCKED = "ssrf_blocked"
    SIGNATURE_INVALID = "signature_invalid"
    SECRET_DETECTED = "secret_detected"
    MALWARE_FOUND = "malware_found"
    PERMISSION_DENIED = "permission_denied"
    TENANT_MISMATCH = "tenant_mismatch"
    KEY_ROTATED = "key_rotated"
    SECRET_ROTATED = "secret_rotated"
    PROMPT_INJECTION_SUSPECTED = "prompt_injection_suspected"


@dataclass(frozen=True, slots=True)
class SecurityEvent:
    """``security_events``: one security event, kept and forwarded to the SIEM."""

    kind: SecurityEventKind
    severity: SecuritySeverity
    occurred_at: datetime
    ip: str | None = None
    user_agent: str | None = None
    #: Who it concerns, masked: never a password or a token.
    subject_hint: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SecretFinding:
    shape: str
    start: int
    end: int
    #: The line with the secret masked, never the secret.
    excerpt: str = ""


# --- masking (one masker, used by every surface) ------------------------------------------


async def key_is_secret(key: str) -> bool:
    """Whether a setting or field named *key* holds a secret (:data:`SECRET_KEY_FRAGMENTS`)."""
    not_wired("security.masking.by_key")


async def mask_tokens(text: str) -> str:
    """*text* with every credential found by its value (:data:`TOKEN_SHAPE_NAMES`) masked."""
    not_wired("security.masking.by_value")


async def mask_deep(value: object) -> object:
    """A copy of a nested mapping or sequence, masked by key and by value, depth-bounded."""
    not_wired("security.masking.deep")


# --- ports ---------------------------------------------------------------------------------------


class SecretStorePort(Port):
    """A vault: where secrets live."""

    @abstractmethod
    async def put(self, ctx: Context, name: str, value: SecretValue, *, purpose: str) -> SecretRef:
        """Store a new secret; return its reference."""

    @abstractmethod
    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        """The value behind *ref* (its latest version unless *ref* names one)."""

    @abstractmethod
    async def rotate(self, ctx: Context, ref: SecretRef, value: SecretValue) -> SecretRef:
        """Store a new version; the previous one stays readable until destroyed."""

    @abstractmethod
    async def describe(self, ctx: Context, ref: SecretRef) -> SecretMeta:
        """Details of a secret, never its value."""

    @abstractmethod
    async def list_secrets(self, ctx: Context, *, prefix: str = "") -> list[SecretMeta]:
        """The tenant's secrets, without values."""

    @abstractmethod
    async def destroy_version(self, ctx: Context, ref: SecretRef, version: int) -> None:
        """Destroy one old version for good."""

    @abstractmethod
    async def delete(self, ctx: Context, ref: SecretRef) -> None:
        """Delete a secret and every version of it."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the vault answers and is unsealed."""


class KeyManagementPort(Port):
    """Key-encryption keys: they wrap data keys and never leave the KMS or HSM in clear."""

    @abstractmethod
    async def create_key(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        """Create the tenant's key for *purpose*."""

    @abstractmethod
    async def generate_data_key(self, ctx: Context, purpose: KeyPurpose) -> tuple[bytes, WrappedKey]:
        """A fresh data key, in clear for one use, and wrapped for storage."""

    @abstractmethod
    async def wrap(self, ctx: Context, purpose: KeyPurpose, plaintext_key: bytes) -> WrappedKey:
        """Wrap a data key under the active version."""

    @abstractmethod
    async def unwrap(self, ctx: Context, wrapped: WrappedKey) -> bytes:
        """Unwrap a data key, under whichever version wrapped it."""

    @abstractmethod
    async def rewrap(self, ctx: Context, wrapped: WrappedKey) -> WrappedKey:
        """Wrap again under the active version, after a rotation."""

    @abstractmethod
    async def rotate(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        """Make a new version active; older ones keep decrypting until retired."""

    @abstractmethod
    async def list_versions(self, ctx: Context, purpose: KeyPurpose) -> list[KeyVersion]:
        """Every version of the tenant's key for *purpose*."""

    @abstractmethod
    async def retire_version(self, ctx: Context, key_id: KeyId, version: int) -> None:
        """Stop a version from decrypting (after every blob was re-wrapped)."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the KMS or HSM answers."""


class CipherPort(Port):
    """Encryption of data with data keys from :class:`KeyManagementPort`."""

    @abstractmethod
    async def seal(self, ctx: Context, plaintext: bytes, *, purpose: KeyPurpose, aad: bytes) -> Sealed:
        """Encrypt *plaintext*, bound to *aad* (the tenant, table and row)."""

    @abstractmethod
    async def open(self, ctx: Context, sealed: Sealed, *, aad: bytes) -> bytes:
        """Decrypt, refusing anything whose *aad* or tag does not match."""

    @abstractmethod
    async def encrypt_column(self, ctx: Context, table: str, column: str, value: bytes) -> bytes:
        """A self-describing encrypted blob for one column of one row."""

    @abstractmethod
    async def decrypt_column(self, ctx: Context, table: str, column: str, blob: bytes) -> bytes:
        """The value inside an encrypted column."""

    @abstractmethod
    async def blind_index(self, ctx: Context, table: str, column: str, folded_value: str) -> bytes:
        """A keyed hash of a folded value, to find rows by an encrypted column."""

    @abstractmethod
    async def reencrypt(self, ctx: Context, blob: bytes) -> bytes:
        """The same value under the active key version."""


class HttpClientPort(Port):
    """Every outbound HTTP call: the address is checked, then the socket is pinned to it."""

    @abstractmethod
    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        """Send one request. The default refuses private, loopback and metadata addresses."""

    @abstractmethod
    async def stream(self, ctx: Context, request: OutboundRequest) -> AsyncIterator[bytes]:
        """Send one request and read a bounded body in chunks."""

    @tenantless
    @abstractmethod
    async def fetch_public(self, request: OutboundRequest) -> OutboundResponse:
        """A request made before any organisation is known (an identity provider's discovery)."""

    @tenantless
    @abstractmethod
    async def check_address(
        self, url: str, *, allow_private: bool = False, local_only: bool = False,
    ) -> AddressVerdict:
        """Resolve every address of *url*'s host and say whether it may be reached.

        Public addresses are allowed. Private and loopback addresses are allowed
        only when *allow_private* is set. Link-local and metadata addresses are
        never allowed. When *local_only* is set, a public address is refused and
        a private address is allowed only with *allow_private*. Loopback stays
        allowed, so a service on this machine does not need the private flag.
        """


class RateLimiterPort(Port):
    """Counts requests against rules, shared between processes when the backend is."""

    @abstractmethod
    async def hit(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        """Count one request for *key* under *rule*."""

    @abstractmethod
    async def peek(self, ctx: Context, rule: RateRule, key: str) -> RateDecision:
        """The state of *key* without counting."""

    @abstractmethod
    async def reset(self, ctx: Context, rule: RateRule, key: str) -> None:
        """Clear *key* (after a successful sign-in, for example)."""

    @tenantless
    @abstractmethod
    async def hit_anonymous(self, rule: RateRule, key: str) -> RateDecision:
        """Count a request made before the organisation is known (sign-in by IP and account)."""

    @tenantless
    @abstractmethod
    async def reset_anonymous(self, rule: RateRule, key: str) -> None:
        """Clear an anonymous key."""


class RequestSignerPort(Port):
    """Signs outgoing webhooks and verifies signed requests."""

    @abstractmethod
    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str, timestamp: datetime
    ) -> dict[str, str]:
        """The headers that sign *body* (id, timestamp and signature)."""

    @abstractmethod
    async def verify(
        self,
        ctx: Context,
        secret: SecretRef,
        headers: Mapping[str, str],
        body: bytes,
        *,
        tolerance_s: int = 300,
    ) -> bool:
        """Whether *headers* sign *body*, in constant time, within the time tolerance."""


class WebGuardPort(Port):
    """The checks on every inbound request: headers, CSRF, client IP, mTLS and allowlists."""

    @tenantless
    @abstractmethod
    async def security_headers(self, page_kind: str, *, nonce: str) -> dict[str, str]:
        """CSP, HSTS, frame, referrer and permissions headers for one response."""

    @tenantless
    @abstractmethod
    async def issue_csrf_token(self, session_id: str) -> str:
        """A token bound to the session."""

    @tenantless
    @abstractmethod
    async def verify_csrf(self, session_id: str, token: str, *, origin: str | None) -> bool:
        """Whether a state-changing request carries a valid token from an allowed origin."""

    @tenantless
    @abstractmethod
    async def client_ip(self, remote_addr: str, headers: Mapping[str, str]) -> str:
        """The client's address, trusting forwarding headers only from configured proxies."""

    @tenantless
    @abstractmethod
    async def verify_client_certificate(self, headers: Mapping[str, str]) -> ClientIdentity | None:
        """The checked client certificate (mutual TLS), or ``None``."""

    @abstractmethod
    async def check_ip(self, ctx: Context, ip: str, surface: Surface) -> bool:
        """Whether the tenant's IP allowlist admits *ip* on *surface*."""


class SecurityEventPort(Port):
    """Records security events (``security_events``) for review and SIEM forwarding."""

    @abstractmethod
    async def record(self, ctx: Context, event: SecurityEvent) -> UUID:
        """Record an event of the tenant."""

    @tenantless
    @abstractmethod
    async def record_unbound(self, event: SecurityEvent) -> UUID:
        """Record an event seen before any organisation is known, under the platform tenant."""

    @abstractmethod
    async def list_events(
        self, ctx: Context, *, since: datetime, kinds: Sequence[SecurityEventKind] = (), limit: int = 100
    ) -> list[SecurityEvent]:
        """The tenant's events, newest first."""

    @abstractmethod
    async def count(self, ctx: Context, kind: SecurityEventKind, *, since: datetime) -> int:
        """How many events of *kind* since *since*."""


class SecretScannerPort(Port):
    """Finds secrets in text and files before they are stored, logged or shown."""

    @abstractmethod
    async def scan_text(self, ctx: Context, text: str) -> list[SecretFinding]:
        """Secrets in *text*."""

    @abstractmethod
    async def scan_bytes(self, ctx: Context, data: bytes, *, filename: str = "") -> list[SecretFinding]:
        """Secrets in a file."""

    @tenantless
    @abstractmethod
    async def rules_version(self) -> str:
        """The version of the rules in use."""


# -- reading a web page safely (moved from tools: knowledge and tools both use it) -------


@dataclass(frozen=True, slots=True)
class FetchedPage:
    """One web page, read through the pinned fetch."""

    url: str
    final_url: str
    status: int
    mime_type: str
    title: str
    text: str
    fetched_at: datetime
    language: str | None = None
    truncated: bool = False


class UrlReaderPort(Port):
    """Reading one web page, only through a fetch pinned to a checked address (no SSRF)."""

    @abstractmethod
    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        """The page's main text."""
