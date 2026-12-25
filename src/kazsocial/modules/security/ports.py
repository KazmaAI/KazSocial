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

import itertools
import re
import time
from abc import abstractmethod
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType, NoReturn
from urllib.parse import urlsplit
from uuid import UUID
from weakref import WeakKeyDictionary

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, ConfigError, not_wired
from kazsocial.kernel.base import Port, tenantless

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


#: The path of a URL in a line of text, or a line that is a path itself.
#: An apostrophe is an ordinary character of a path, so it ends nothing.
_PATH = re.compile(r"((?:^(?=/))|://[^/?#\s\"<>]*)(/[^?#\s\"<>]*)")
#: A path segment that may be a token: 16 characters or more with a digit, or 32
#: of any kind. A long id is masked with it, and nothing is lost by that.
_TOKEN_LIKE = re.compile(r"(?=[^/]*\d)[^/]{16,}|[^/]{32,}")


def redact_path(path: str) -> str:
    """Mask what may be a token in a URL's path, one component at a time.

    Whatever characters a component holds. A bot token becomes ``bot***``,
    any other long component ``***``. No length hint remains.
    """
    return "/".join(
        "bot***" if part.startswith("bot") and len(part) > 3
        else "***" if _TOKEN_LIKE.fullmatch(part)
        else part
        for part in path.split("/")
    )


def safe_url(url: str) -> str:
    """*url* as a log, a metric or a repr shows it: scheme, host and masked path.

    A URL that cannot be taken apart shows nothing of itself.
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return "***"
    host = parts.netloc.rpartition("@")[2]
    lead = f"{parts.scheme}://{host}" if parts.scheme or host else ""
    return lead + redact_path(parts.path)


def redact_secrets(text: str) -> str:
    """:func:`redact_path` over every path in a line of text."""
    text = _BOT_TOKEN.sub("/bot***", text)
    return _PATH.sub(lambda found: found[1] + redact_path(found[2]), text)


#: A URL in a line of text: its scheme, any user info, host and path, then query and fragment.
_URL_EXTRAS = re.compile(
    r"([a-zA-Z][a-zA-Z0-9+.-]*://)(?:[^/?#\s\"<>]*@)?([^?#\s\"<>]*)(?:[?#][^\s\"<>]*)?"
)


def without_query(text: str) -> str:
    """Drop the user info, query and fragment of every URL in *text*. Either may hold a token."""
    return _URL_EXTRAS.sub(r"\1\2", text)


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
    #: This request posts, sends and changes nothing anyone sees, so it may leave
    #: again: a token renewal, or a query or status poll sent by POST. Never set
    #: it on a request that delivers. It matters only during a permitted call
    #: (``kazsocial.kernel.callguard``).
    delivers_nothing: bool = False

    def __repr__(self) -> str:
        url = safe_url(self.url)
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


class PublicKeyAlgorithm(StrEnum):
    """Signatures that are only verified here, never made.

    The stored "secret" is the platform's public key, as PEM (``secret_encoding``
    TEXT) or base64 DER (BASE64).
    """

    RSA_PKCS1V15 = "rsa_pkcs1v15"
    RSA_PSS = "rsa_pss"
    ECDSA_P256 = "ecdsa_p256"


class SignatureDigest(StrEnum):
    """The hash inside an HMAC signature."""

    SHA256 = "sha256"
    SHA1 = "sha1"
    SHA512 = "sha512"


class SignatureEncoding(StrEnum):
    """How a signature or a secret is written as text."""

    TEXT = "text"
    HEX = "hex"
    BASE64 = "base64"
    BASE64URL = "base64url"


class TimestampUnit(StrEnum):
    """The unit of a timestamp header."""

    SECONDS = "seconds"
    MILLISECONDS = "milliseconds"


@dataclass(frozen=True, slots=True)
class SignatureScheme:
    """How one platform marks a signed request. A module declares this as data.

    Platforms differ in header names, in what is signed, in the encoding of
    the signature and in whether they send a timestamp. ``signed`` is a
    template over ``{timestamp}``, ``{message_id}``, ``{url}`` and ``{body}``:
    the first two are their header text and the body is the raw bytes.
    ``{url}`` is the public address the request came to, as the core knows it
    (:func:`addressed_as`); without one, nothing verifies. The signature
    header holds one or more candidates (a rotation) separated by
    ``signature_separator``, each encoded as ``signature_encoding`` and after
    ``signature_prefix`` when one is declared. ``secret_encoding`` decodes the
    stored secret; ``secret_prefix`` is dropped when present.

    ``shared_token`` is a platform that sends the secret itself in a header
    (Telegram's webhook token) instead of a signature: it is compared in
    constant time and nothing is signed.

    A signature proves who sent the bytes, not that the request is new: a
    replay inside the tolerance window verifies again. The receiver that
    stores the effect refuses it (see :class:`RequestSignerPort`).

    A declaration that proves nothing is refused where it is written, with a
    ``ConfigError``: a template without ``{body}``, a declared timestamp or
    message id header the template does not cover, a template field whose
    header is not declared, an unknown field, an unclosed brace, an empty
    signature header or separator, or a shared token that also declares a
    timestamp, a message id or a template.
    """

    algorithm: SignatureAlgorithm | PublicKeyAlgorithm = SignatureAlgorithm.HMAC_SHA256
    signature_header: str = "webhook-signature"
    timestamp_header: str | None = "webhook-timestamp"
    message_id_header: str | None = "webhook-id"
    signed: str = "{message_id}.{timestamp}.{body}"
    signature_encoding: SignatureEncoding = SignatureEncoding.BASE64
    signature_prefix: str = "v1,"
    signature_separator: str = " "
    secret_encoding: SignatureEncoding = SignatureEncoding.BASE64
    secret_prefix: str = "whsec_"
    timestamp_unit: TimestampUnit = TimestampUnit.SECONDS
    shared_token: bool = False
    #: The hash of an HMAC or RSA signature. Ed25519 and ECDSA P-256 take no other.
    digest: SignatureDigest = SignatureDigest.SHA256
    #: An ECDSA signature as the 64 bytes r and s, not DER.
    ecdsa_raw: bool = False

    def __post_init__(self) -> None:
        """Refuse a declaration that proves nothing, in English and Arabic."""

        def refuse(english: str, arabic: str) -> NoReturn:
            raise ConfigError(f"{english} {arabic}")

        if not isinstance(self.signature_header, str) or not self.signature_header:
            refuse(
                "The signature header must be named.",
                "يجب تسمية ترويسة التوقيع.",
            )
        if not isinstance(self.signature_separator, str) or not self.signature_separator:
            refuse(
                "The signature separator must not be empty.",
                "لا يجوز أن يكون فاصل التوقيع فارغاً.",
            )
        if not isinstance(self.signed, str):
            refuse("The signed template must be text.", "يجب أن يكون قالب التوقيع نصاً.")
        for given, known in (
            (self.algorithm, (SignatureAlgorithm, PublicKeyAlgorithm)),
            (self.signature_encoding, SignatureEncoding),
            (self.secret_encoding, SignatureEncoding),
            (self.timestamp_unit, TimestampUnit),
            (self.digest, SignatureDigest),
        ):
            if not isinstance(given, known):
                kind = getattr(known, "__name__", "SignatureAlgorithm")
                refuse(
                    f"The scheme names an unknown {kind}.",
                    f"المخطط يسمي {kind} مجهولاً.",
                )
        if self.digest is not SignatureDigest.SHA256 and (
            self.shared_token or self.algorithm not in (
                SignatureAlgorithm.HMAC_SHA256, PublicKeyAlgorithm.RSA_PKCS1V15,
                PublicKeyAlgorithm.RSA_PSS,
            )
        ):
            refuse(
                "Only an HMAC or RSA signature names another digest.",
                "توقيع HMAC أو RSA وحده يسمي خلاصة أخرى.",
            )
        if self.ecdsa_raw and self.algorithm is not PublicKeyAlgorithm.ECDSA_P256:
            refuse(
                "Only an ECDSA signature has a raw form.",
                "توقيع ECDSA وحده له صيغة خام.",
            )
        if self.shared_token:
            if (
                self.timestamp_header is not None
                or self.message_id_header is not None
                or self.signed
            ):
                refuse(
                    "A shared token signs nothing: declare no timestamp header, "
                    "no message id header and an empty template.",
                    "الرمز المشترك لا يوقّع شيئاً: لا تعلن ترويسة وقت ولا ترويسة "
                    "معرّف رسالة وقالباً فارغاً.",
                )
            return
        fields: list[str] = []
        position = 0
        while True:
            start = self.signed.find("{", position)
            if start < 0:
                break
            end = self.signed.find("}", start)
            if end < 0:
                refuse(
                    "The signed template has an unclosed field.",
                    "قالب التوقيع يحوي حقلاً غير مغلق.",
                )
            fields.append(self.signed[start + 1:end])
            position = end + 1
        for name in fields:
            if name not in ("body", "timestamp", "message_id", "url"):
                refuse(
                    f"The signed template names an unknown field '{name}'.",
                    f"قالب التوقيع يسمّي حقلاً مجهولاً '{name}'.",
                )
        if "body" not in fields:
            refuse(
                "The signed template must include {body}: a signature that "
                "leaves the body out proves nothing about it.",
                "يجب أن يتضمن قالب التوقيع {body}: توقيع يترك النص خارجه لا يثبت عنه شيئاً.",
            )
        for header, field_name in (
            (self.timestamp_header, "timestamp"),
            (self.message_id_header, "message_id"),
        ):
            if header is not None and not header:
                refuse(
                    f"The {field_name} header is declared but not named.",
                    f"ترويسة {field_name} معلنة بلا اسم.",
                )
            if header is not None and field_name not in fields:
                refuse(
                    f"The {field_name} header is declared but the signed template "
                    f"does not cover {{{field_name}}}.",
                    f"ترويسة {field_name} معلنة لكن قالب التوقيع لا يغطي {{{field_name}}}.",
                )
            if header is None and field_name in fields:
                refuse(
                    f"The signed template covers {{{field_name}}} but no "
                    f"{field_name} header is declared.",
                    f"قالب التوقيع يغطي {{{field_name}}} لكن لا ترويسة {field_name} معلنة.",
                )


class TokenAlgorithm(StrEnum):
    """How a platform signs a token (JWT). The module names it; the token never does."""

    RS256 = "RS256"
    PS256 = "PS256"
    ES256 = "ES256"
    EDDSA = "EdDSA"


@dataclass(frozen=True, slots=True)
class TokenScheme:
    """A platform that proves a delivery with a signed token in a header.

    The key set is read from ``keys_url`` by the core, kept for an hour and read
    again, at most once in five minutes, when a token does not verify. The
    "secret" of the account is the audience the token must name (the app's id at
    the platform). A token signs no body: unless ``body_claim`` names a claim
    that holds the body's SHA-256 in hex, it proves who sent the request and
    not what was sent.
    """

    algorithm: TokenAlgorithm
    keys_url: str
    issuer: str
    header: str = "authorization"
    prefix: str = "Bearer "
    body_claim: str = ""

    def __post_init__(self) -> None:
        good = (
            isinstance(self.algorithm, TokenAlgorithm)
            and isinstance(self.keys_url, str) and self.keys_url.startswith("https://")
            and isinstance(self.issuer, str) and self.issuer.strip()
            and isinstance(self.header, str) and self.header
            and isinstance(self.prefix, str) and isinstance(self.body_claim, str)
        )
        if not good:
            raise ConfigError(
                "A token scheme names a TokenAlgorithm, an https key address, the issuer "
                "and the header. مخطط الرمز يسمي خوارزمية الرمز وعنوان المفاتيح بـ https "
                "والمُصدر والترويسة."
            )


_KEY_SET: ContextVar[str] = ContextVar("kazsocial_signing_keys", default="")
#: How long a key set is used, how soon it may be read again, and after a failed read.
_KEYS_FOR_S = 3600.0
_KEYS_AGAIN_S = 300.0
_KEYS_FAILED_S = 30.0
_KEYS_MAX_BYTES = 65_536
#: By HTTP client, so that a test's client never fills another's cache.
_KEY_CACHE: WeakKeyDictionary = WeakKeyDictionary()


@contextmanager
def keys_as(document: str) -> Iterator[None]:
    """For the caller of a verifier: the platform's key set (JWKS) for this delivery."""
    token = _KEY_SET.set(document)
    try:
        yield
    finally:
        _KEY_SET.reset(token)


def keys_in_use() -> str:
    return _KEY_SET.get()


async def signing_keys(
    ctx: Context, http, scheme: TokenScheme, *, again: bool = False,
    clock: Callable[[], float] = time.monotonic,
) -> str:
    """The key set at ``scheme.keys_url``, read through the pinned client and kept.

    *again* reads it anew when the kept one is five minutes old: a platform that
    changed its keys. A read that fails raises; nothing is verified on a guess.
    """
    kept = _KEY_CACHE.setdefault(http, {})
    at, document = kept.get(scheme.keys_url, (None, ""))
    now = clock()
    if at is not None:
        age = now - at
        if document and age < _KEYS_FOR_S and not (again and age >= _KEYS_AGAIN_S):
            return document
        if not document and age < _KEYS_FAILED_S:
            raise ConfigError("The key set could not be read. تعذّرت قراءة المفاتيح.")
    kept[scheme.keys_url] = (now, "")
    response = await http.request(ctx, OutboundRequest(
        method="GET", url=scheme.keys_url, timeout_s=5.0, max_bytes=_KEYS_MAX_BYTES,
    ))
    if response.status != 200 or not response.body or len(response.body) > _KEYS_MAX_BYTES:
        raise ConfigError("The key set could not be read. تعذّرت قراءة المفاتيح.")
    document = response.body.decode("utf-8")
    kept[scheme.keys_url] = (now, document)
    return document


#: The Standard Webhooks scheme (standardwebhooks.com): ``webhook-id``,
#: ``webhook-timestamp`` and ``v1,<base64>`` signatures over
#: ``{id}.{timestamp}.{body}``, with a ``whsec_`` base64 secret.
STANDARD_WEBHOOKS = SignatureScheme()


def _header_once(headers: Mapping[str, str], name: str) -> tuple[bool, str]:
    """(exactly one header of that name, whatever its case; its text)."""
    if not isinstance(headers, Mapping):
        return False, ""
    wanted = name.casefold()
    found = [
        value for key, value in headers.items()
        if isinstance(key, str) and key.casefold() == wanted
    ]
    if len(found) != 1 or not isinstance(found[0], str):
        return False, ""
    return True, found[0]


def _decode_text(text: str, encoding: SignatureEncoding) -> bytes:
    """The bytes behind *text*; ``ValueError`` when it is not that encoding."""
    if encoding is SignatureEncoding.TEXT:
        return text.encode("utf-8")
    if encoding is SignatureEncoding.HEX:
        import binascii

        return binascii.unhexlify(text)
    import base64

    if encoding is SignatureEncoding.BASE64:
        return base64.b64decode(text, validate=True)
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded)


def _encode_text(raw: bytes, encoding: SignatureEncoding) -> str:
    if encoding is SignatureEncoding.HEX:
        return raw.hex()
    if encoding is SignatureEncoding.TEXT:
        raise ValueError("binary bytes are not text")
    import base64

    if encoding is SignatureEncoding.BASE64:
        return base64.b64encode(raw).decode("ascii")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


_ADDRESS: ContextVar[str] = ContextVar("kazsocial_webhook_address", default="")


@contextmanager
def addressed_as(url: str) -> Iterator[None]:
    """For the webhook entry: the public address the request came to.

    A scheme that signs ``{url}`` reads it here and nowhere else. It comes from
    configuration, never from a header: an outsider writes those.
    """
    token = _ADDRESS.set(url)
    try:
        yield
    finally:
        _ADDRESS.reset(token)


def _signed_message(
    scheme: SignatureScheme, body: bytes, timestamp: str, message_id: str, url: str = "",
) -> bytes:
    """The bytes a platform signs, from its template."""
    values = {
        "url": url.encode("utf-8"),
        "body": body,
        "timestamp": timestamp.encode("utf-8"),
        "message_id": message_id.encode("utf-8"),
    }
    out = bytearray()
    text = scheme.signed
    position = 0
    while True:
        start = text.find("{", position)
        if start < 0:
            out += text[position:].encode("utf-8")
            return bytes(out)
        end = text.find("}", start)
        if end < 0:
            raise ValueError("the signed template has an unclosed field")
        out += text[position:start].encode("utf-8")
        out += values[text[start + 1:end]]
        position = end + 1


#: A timestamp header longer than this is refused before it is converted:
#: ``float()`` of a huge int raises ``OverflowError``, and no epoch time in
#: seconds or milliseconds is this long.
_MAX_TIMESTAMP_DIGITS = 20


def _timestamp_seconds(text: str, unit: TimestampUnit) -> float:
    """Epoch seconds of a header timestamp; ``ValueError`` when it is not digits."""
    if not text or not text.isascii() or not text.isdigit():
        raise ValueError("not a timestamp")
    if len(text) > _MAX_TIMESTAMP_DIGITS:
        raise ValueError("timestamp too long")
    value = int(text)
    return value / 1000.0 if unit is TimestampUnit.MILLISECONDS else float(value)


def _candidates(presented: str, scheme: SignatureScheme):
    """Each signature candidate, with the declared prefix removed."""
    for item in presented.split(scheme.signature_separator):
        if scheme.signature_prefix:
            if not item.startswith(scheme.signature_prefix):
                continue
            item = item[len(scheme.signature_prefix):]
        if item:
            yield item


#: A rotation sends a few signatures. A public-key check is not repeated without end.
_MAX_CANDIDATES = 8


def _any_candidate(presented: str, scheme: SignatureScheme, check) -> bool:
    """True when some candidate passes *check*. Every one of the first few is checked."""
    matched = False
    for item in itertools.islice(_candidates(presented, scheme), _MAX_CANDIDATES):
        try:
            raw = _decode_text(item, scheme.signature_encoding)
        except (ValueError, TypeError):
            continue
        matched |= bool(check(raw))
    return matched


def fixture_signature(algorithm: str, private_key: str, message: bytes) -> bytes:
    """Sign *message* with a made-up key, for a module's ``fixtures.py`` and its tests.

    A module may not import a signing library. *algorithm* is a
    ``SignatureAlgorithm.ED25519``, a ``PublicKeyAlgorithm`` or a
    ``TokenAlgorithm``. *private_key* is 64 hex characters (the seed) for
    Ed25519 and a PEM private key for the others. ``ES256`` answers the 64 raw
    bytes a token carries, ``ECDSA_P256`` DER. Never give it a real key.
    """
    from kazsocial.modules.security.adapters.signing import sign_fixture

    return sign_fixture(str(algorithm), private_key, message)


def fixture_public_key(algorithm: str, private_key: str) -> str:
    """The public half of a made-up key, as the account's webhook secret takes it."""
    from kazsocial.modules.security.adapters.signing import fixture_public

    return fixture_public(str(algorithm), private_key)


def verify_signed_request(
    scheme: SignatureScheme | TokenScheme,
    secret: str,
    headers: Mapping[str, str],
    body: bytes,
    *,
    now: float,
    tolerance_s: int,
) -> bool:
    """Whether *headers* sign *body* under *scheme*, in constant time.

    With a :class:`TokenScheme` the secret is the audience, the key set is the
    one the core read for this delivery, and *tolerance_s* is the clock's
    leeway.

    Every failure is ``False``, never an exception: a missing, repeated or
    empty header, a bad encoding, an empty or unresolved secret, a wrong
    length, a stale or future timestamp, or a changed body. The secret must be
    resolved already: a ``secret://`` reference is refused. A replay inside
    the tolerance window still verifies; the receiver that stores the effect
    refuses it.
    """
    import hashlib
    import hmac

    if not isinstance(secret, str) or not secret.strip():
        return False
    if secret.startswith(f"{SECRET_URI_SCHEME}://"):
        return False
    if not isinstance(headers, Mapping):
        return False
    if not isinstance(body, (bytes, bytearray, memoryview)):
        return False
    body = bytes(body)
    if isinstance(scheme, TokenScheme):
        present, presented = _header_once(headers, scheme.header)
        if not present or not presented.startswith(scheme.prefix):
            return False
        from kazsocial.modules.security.adapters.signing import verify_token

        return verify_token(
            scheme, secret, presented[len(scheme.prefix):], body, keys_in_use(),
            now=now, leeway_s=tolerance_s,
        )
    present, presented = _header_once(headers, scheme.signature_header)
    if not present or not presented:
        return False
    if scheme.shared_token:
        try:
            return hmac.compare_digest(presented, secret)
        except TypeError:
            return False
    timestamp = ""
    if scheme.timestamp_header is not None:
        present, timestamp = _header_once(headers, scheme.timestamp_header)
        if not present or not timestamp:
            return False
        try:
            seconds = _timestamp_seconds(timestamp, scheme.timestamp_unit)
        except ValueError:
            return False
        try:
            if abs(float(now) - seconds) > float(tolerance_s):
                return False
        except (TypeError, ValueError):
            return False
    message_id = ""
    if scheme.message_id_header is not None:
        present, message_id = _header_once(headers, scheme.message_id_header)
        if not present or not message_id:
            return False
    url = _ADDRESS.get()
    if "{url}" in scheme.signed and not url:
        return False
    try:
        message = _signed_message(scheme, body, timestamp, message_id, url)
    except (KeyError, ValueError):
        return False
    key = secret
    if scheme.secret_prefix and key.startswith(scheme.secret_prefix):
        key = key[len(scheme.secret_prefix):]
    try:
        key_bytes = _decode_text(key, scheme.secret_encoding)
    except (ValueError, TypeError):
        return False
    if not key_bytes:
        return False
    if scheme.algorithm is SignatureAlgorithm.ED25519:
        from kazsocial.modules.security.adapters.signing import verify_ed25519

        return _any_candidate(
            presented, scheme, lambda raw: verify_ed25519(key_bytes, raw, message),
        )
    if scheme.algorithm is not SignatureAlgorithm.HMAC_SHA256:
        from kazsocial.modules.security.adapters.signing import verify_public

        return _any_candidate(
            presented, scheme, lambda raw: verify_public(
                scheme.algorithm, scheme.digest, key_bytes, raw, message,
                ecdsa_raw=scheme.ecdsa_raw),
        )
    from kazsocial.modules.security.adapters.signing import mac

    expected = mac(scheme.digest, key_bytes, message)
    return _any_candidate(
        presented, scheme, lambda raw: hmac.compare_digest(raw, expected),
    )


def sign_request_headers(
    scheme: SignatureScheme,
    secret: str,
    body: bytes,
    *,
    message_id: str,
    timestamp: datetime,
) -> dict[str, str]:
    """The headers that sign *body*: the id, the timestamp and the signature.

    HMAC and a shared token only. Ed25519 signing needs a private key,
    which this helper does not take; the Ed25519 adapter raises ``NotWired``.
    """
    from datetime import timezone

    if not isinstance(secret, str) or not secret.strip():
        raise ValueError("an empty secret cannot sign")
    if scheme.shared_token:
        return {scheme.signature_header: secret}
    if scheme.algorithm is not SignatureAlgorithm.HMAC_SHA256:
        raise ValueError("only HMAC or a shared token can be signed here")
    if "{url}" in scheme.signed and not _ADDRESS.get():
        raise ValueError("a signature over the address needs the address")
    key = secret
    if scheme.secret_prefix and key.startswith(scheme.secret_prefix):
        key = key[len(scheme.secret_prefix):]
    key_bytes = _decode_text(key, scheme.secret_encoding)
    moment = timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=timezone.utc)
    seconds = int(moment.astimezone(timezone.utc).timestamp())
    stamp = str(seconds * 1000 if scheme.timestamp_unit is TimestampUnit.MILLISECONDS else seconds)
    message = _signed_message(scheme, bytes(body), stamp, message_id, _ADDRESS.get())
    from kazsocial.modules.security.adapters.signing import mac

    signature = _encode_text(
        mac(scheme.digest, key_bytes, message), scheme.signature_encoding)
    headers = {scheme.signature_header: scheme.signature_prefix + signature}
    if scheme.timestamp_header is not None:
        headers[scheme.timestamp_header] = stamp
    if scheme.message_id_header is not None:
        headers[scheme.message_id_header] = message_id
    return headers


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

    async def resolve_accepted(self, ctx: Context, ref: SecretRef) -> tuple[SecretValue, ...]:
        """The values an incoming signature may still be checked against, newest first.

        The current one, then any older one this vault still accepts after a
        rotation. A vault that keeps no older one answers the current one.
        """
        return (await self.resolve(ctx, ref),)

    async def seal_value(self, ctx: Context, value: SecretValue, *, aad: bytes) -> bytes:
        """Seal a short-lived value that another table keeps and erases.

        No secret row is made. *aad* binds it to that row. A vault that cannot
        seal is not wired for it.
        """
        self._not_wired()

    async def open_value(self, ctx: Context, sealed: bytes, *, aad: bytes) -> SecretValue:
        """Unseal what :meth:`seal_value` returned for the same *aad*."""
        self._not_wired()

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


class SocketPort:
    """A WebSocket a module holds open, given by ``HttpClientPort.socket``."""

    #: What the platform closed it with, when it did and gave a code.
    close_code: int | None = None

    async def send(self, text: str) -> None:
        raise NotImplementedError

    async def receive(self) -> str | bytes | None:
        """The next whole message. None: the platform closed. It raises when it broke off."""
        raise NotImplementedError

    async def ping(self) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError


class HttpClientPort(Port):
    """Every outbound HTTP call: the address is checked, then the socket is pinned to it."""

    async def socket(self, ctx: Context, request: OutboundRequest) -> SocketPort:
        """Open a WebSocket to ``wss://``, under the same address rules as a request.

        ``timeout_s`` bounds the opening, ``max_bytes`` one message. ``ws://``
        needs ``allow_http``. Redirects are not followed. It is for receiving:
        never open one during a permitted send.
        """
        raise NotWired("security.http.socket")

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
    """Signs outgoing webhooks and verifies signed requests.

    A signature proves the sender and the bytes, not that the request is new.
    A replay inside the tolerance window verifies again. This port does not
    refuse it: the receiver that stores the effect does. The approval desk
    decides a card once (its row leaves ``pending``), and the effect journal
    claims one request-and-link key once. A verifier alone cannot refuse a
    replay, because it keeps no state.
    """

    @abstractmethod
    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str,
        timestamp: datetime, scheme: SignatureScheme | None = None,
    ) -> dict[str, str]:
        """The headers that sign *body* (id, timestamp and signature).

        *scheme* is the platform's :class:`SignatureScheme`; ``None`` is
        :data:`STANDARD_WEBHOOKS`. The secret is read through the store.
        """

    @abstractmethod
    async def verify(
        self,
        ctx: Context,
        secret: SecretRef,
        headers: Mapping[str, str],
        body: bytes,
        *,
        tolerance_s: int = 300,
        scheme: SignatureScheme | None = None,
    ) -> bool:
        """Whether *headers* sign *body*, in constant time, within the time tolerance.

        *scheme* is the platform's :class:`SignatureScheme`; ``None`` is
        :data:`STANDARD_WEBHOOKS`. Every failure is ``False``. The secret
        (an Ed25519 public key included) is read through the store.
        """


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


def pbkdf2_sha256(secret: bytes, salt: bytes, iterations: int) -> bytes:
    """A slow, salted hash of a short secret: a password or a one-time code."""
    from kazsocial.modules.security.adapters.signing import pbkdf2_sha256 as derive

    return derive(secret, salt, iterations)
