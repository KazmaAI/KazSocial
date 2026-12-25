"""Request signatures for webhooks.

HMAC-SHA256 uses the standard library. Ed25519 verification uses
``cryptography``, imported inside the method that needs it: this adapter
package is its one SDK home (``SDK_HOMES`` in ``kazsocial.options.gates``).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.security.ports import (
    RequestSignerPort,
    SecretRef,
    SignatureDigest,
    SignatureScheme,
    STANDARD_WEBHOOKS,
    sign_request_headers,
    verify_signed_request,
)
from kazsocial.modules.storage.ports import could_not_tell


def mac(digest: SignatureDigest, key: bytes, message: bytes) -> bytes:
    """The HMAC of *message*. A digest the core does not have is a ``KeyError``."""
    import hashlib
    import hmac

    function = {
        SignatureDigest.SHA256: hashlib.sha256,
        SignatureDigest.SHA1: hashlib.sha1,
        SignatureDigest.SHA512: hashlib.sha512,
    }[digest]
    return hmac.new(key, message, function).digest()


def pbkdf2_sha256(secret: bytes, salt: bytes, iterations: int) -> bytes:
    """PBKDF2-HMAC-SHA256 of the standard library."""
    import hashlib

    return hashlib.pbkdf2_hmac("sha256", secret, salt, iterations)


def verify_ed25519(key: bytes, signature: bytes, message: bytes) -> bool:
    """One Ed25519 verification. The import stays in this adapter package.

    A wrong key length, a wrong signature length and an invalid signature are
    all ``False``. A public key is not a secret, but the caller reads it
    through the store like any other value.
    """
    if len(key) != 32 or len(signature) != 64:
        return False
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        public = Ed25519PublicKey.from_public_bytes(key)
        public.verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


async def _optional_secret(adapter: Adapter, ctx: Context, ref: SecretRef) -> str | None:
    """The resolved secret, or None: no store, not a reference, a fault, empty.

    A read that did not happen raises: it says nothing about the secret.
    """
    store = adapter.config.get("secrets")
    if store is None or not isinstance(ref, SecretRef):
        return None
    try:
        value = await store.resolve(ctx, ref)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 - a vault that fails must not accept a request
        if could_not_tell(exc):
            raise
        return None
    text = value.reveal() if hasattr(value, "reveal") else value
    if not isinstance(text, str) or not text.strip():
        return None
    return text


async def _required_secret(adapter: Adapter, ctx: Context, ref: SecretRef) -> str:
    value = await _optional_secret(adapter, ctx, ref)
    if value is None:
        raise ConfigError(
            "The signer has no resolvable secret. لا يوجد سر يمكن حله للموقّع."
        )
    return value


def _now(adapter: Adapter) -> float:
    return float(adapter.config.get("now", time.time()))


class HmacSha256Signer(Adapter, RequestSignerPort):
    """HMAC-SHA256 signatures, the Standard Webhooks scheme by default.

    Config keys: ``secrets`` (a SecretStorePort) and ``now`` (epoch seconds,
    for tests). The secret is read through the store, never from the settings.
    """

    option_id = "security.signing.hmac_sha256"

    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str,
        timestamp: datetime, scheme: SignatureScheme | None = None,
    ) -> dict[str, str]:
        value = await _required_secret(self, ctx, secret)
        return sign_request_headers(
            scheme or STANDARD_WEBHOOKS, value, body,
            message_id=message_id, timestamp=timestamp,
        )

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
        value = await _optional_secret(self, ctx, secret)
        if value is None:
            return False
        return verify_signed_request(
            scheme or STANDARD_WEBHOOKS, value, headers, body,
            now=_now(self), tolerance_s=tolerance_s,
        )


class Ed25519Signer(Adapter, RequestSignerPort):
    """Ed25519 verification (Standard Webhooks v1a by default).

    The public key is read through the store. Signing needs a private key,
    which this adapter does not hold, so ``sign`` raises ``NotWired``.
    Config keys: ``secrets`` (a SecretStorePort) and ``now`` (epoch seconds).
    """

    option_id = "security.signing.ed25519"

    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str,
        timestamp: datetime, scheme: SignatureScheme | None = None,
    ) -> dict[str, str]:
        del ctx, secret, body, message_id, timestamp, scheme
        self._not_wired()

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
        value = await _optional_secret(self, ctx, secret)
        if value is None:
            return False
        return verify_signed_request(
            scheme or STANDARD_WEBHOOKS, value, headers, body,
            now=_now(self), tolerance_s=tolerance_s,
        )
