"""Request signatures for webhooks.

HMAC uses the standard library. Ed25519, RSA, ECDSA P-256 and signed tokens use
``cryptography``, imported inside the method that needs it: this adapter
package is its one SDK home (``SDK_HOMES`` in ``kazsocial.options.gates``).
"""

from __future__ import annotations

import hashlib
import hmac
import json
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


#: Bounds on what an outsider can make the core work through.
_MAX_KEY = 16_384
_MAX_SIGNATURE = 1_024
_MAX_RSA_BITS = 8_192
_MIN_RSA_BITS = 2_048
_MAX_TOKEN = 8_192
_MAX_KEY_SET = 65_536
_MAX_KEYS = 32


def _public_key(text: bytes):
    from cryptography.hazmat.primitives import serialization

    if len(text) > _MAX_KEY:
        raise ValueError("key too long")
    if text.lstrip().startswith(b"-----BEGIN"):
        return serialization.load_pem_public_key(text.strip())
    return serialization.load_der_public_key(text)


def _rsa(key, padding_name: str, digest: str, signature: bytes, message: bytes) -> bool:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    if not isinstance(key, rsa.RSAPublicKey):
        return False
    if not _MIN_RSA_BITS <= key.key_size <= _MAX_RSA_BITS:
        return False
    chosen = {"sha1": hashes.SHA1, "sha256": hashes.SHA256, "sha512": hashes.SHA512}[digest]()
    pad = padding.PKCS1v15() if padding_name == "pkcs1v15" else padding.PSS(
        mgf=padding.MGF1(chosen), salt_length=padding.PSS.AUTO)
    key.verify(signature, message, pad, chosen)
    return True


def _p256(key, signature: bytes, message: bytes, raw: bool) -> bool:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        return False
    if raw:
        if len(signature) != 64:
            return False
        signature = encode_dss_signature(
            int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big"))
    key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
    return True


_FIXTURE_NAMES = {
    "EdDSA": "ed25519", "RS256": "rsa_pkcs1v15", "PS256": "rsa_pss", "ES256": "ecdsa_p256",
}


def _fixture_key(algorithm: str, private_key: str):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    if _FIXTURE_NAMES.get(algorithm, algorithm) == "ed25519":
        return ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key))
    return serialization.load_pem_private_key(private_key.encode(), password=None)


def sign_fixture(algorithm: str, private_key: str, message: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    key, kind = _fixture_key(algorithm, private_key), _FIXTURE_NAMES.get(algorithm, algorithm)
    if kind == "ed25519":
        return key.sign(message)
    if kind == "ecdsa_p256":
        signature = key.sign(message, ec.ECDSA(hashes.SHA256()))
        if algorithm != "ES256":
            return signature
        first, second = decode_dss_signature(signature)
        return first.to_bytes(32, "big") + second.to_bytes(32, "big")
    if kind not in ("rsa_pkcs1v15", "rsa_pss"):
        raise ValueError("unknown signature algorithm")
    pad = padding.PKCS1v15() if kind == "rsa_pkcs1v15" else padding.PSS(
        mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH)
    return key.sign(message, pad, hashes.SHA256())


def fixture_public(algorithm: str, private_key: str) -> str:
    from cryptography.hazmat.primitives import serialization

    public = _fixture_key(algorithm, private_key).public_key()
    if _FIXTURE_NAMES.get(algorithm, algorithm) == "ed25519":
        return public.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return public.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def verify_public(
    algorithm: str, digest: str, key: bytes, signature: bytes, message: bytes, *,
    ecdsa_raw: bool = False,
) -> bool:
    """One RSA or ECDSA P-256 verification. Every failure is ``False``."""
    if not signature or len(signature) > _MAX_SIGNATURE:
        return False
    try:
        public = _public_key(key)
        if algorithm == "ecdsa_p256":
            return _p256(public, signature, message, ecdsa_raw)
        return _rsa(public, algorithm.removeprefix("rsa_"), str(digest), signature, message)
    except Exception:  # noqa: BLE001 - a key or signature that cannot be read proves nothing
        return False


def _unpad(text: str) -> bytes:
    import base64

    if not text or not text.isascii() or "=" in text:
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _number(text: object) -> int:
    return int.from_bytes(_unpad(str(text)), "big")


def _jwk(entry: dict, algorithm: str):
    """The public key of one entry, when it is of the family *algorithm* needs."""
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

    kind = entry.get("kty")
    if entry.get("use") == "enc" or entry.get("alg", algorithm) != algorithm:
        return None
    if algorithm in ("RS256", "PS256") and kind == "RSA":
        return rsa.RSAPublicNumbers(_number(entry["e"]), _number(entry["n"])).public_key()
    if algorithm == "ES256" and kind == "EC" and entry.get("crv") == "P-256":
        return ec.EllipticCurvePublicNumbers(
            _number(entry["x"]), _number(entry["y"]), ec.SECP256R1()).public_key()
    if algorithm == "EdDSA" and kind == "OKP" and entry.get("crv") == "Ed25519":
        return ed25519.Ed25519PublicKey.from_public_bytes(_unpad(str(entry["x"])))
    return None


def _token_signature(key, algorithm: str, signature: bytes, message: bytes) -> bool:
    if algorithm == "RS256":
        return _rsa(key, "pkcs1v15", "sha256", signature, message)
    if algorithm == "PS256":
        return _rsa(key, "pss", "sha256", signature, message)
    if algorithm == "ES256":
        return _p256(key, signature, message, True)
    key.verify(signature, message)
    return True


def _claims_hold(scheme, claims: dict, audience: str, body: bytes, now: float, leeway: int) -> bool:
    def number(value: object) -> bool:
        return isinstance(value, int | float) and not isinstance(value, bool)

    expires = claims.get("exp")
    if not number(expires) or not now <= expires + leeway:
        return False
    for name in ("nbf", "iat"):
        if name in claims and not (number(claims[name]) and claims[name] <= now + leeway):
            return False
    if claims.get("iss") != scheme.issuer:
        return False
    named = claims.get("aud")
    matched = False
    for item in named if isinstance(named, list) else [named]:
        if isinstance(item, str):
            matched |= hmac.compare_digest(item.encode(), audience.encode())
    if not matched:
        return False
    if scheme.body_claim:
        said = claims.get(scheme.body_claim)
        if not isinstance(said, str) or not said.isascii():
            return False
        return hmac.compare_digest(said.lower(), hashlib.sha256(body).hexdigest())
    return True


def verify_token(
    scheme, audience: str, token: str, body: bytes, keys: str, *, now: float, leeway_s: int,
) -> bool:
    """A JWT against the platform's key set. The algorithm is the scheme's alone."""
    if not token or len(token) > _MAX_TOKEN or not keys or len(keys) > _MAX_KEY_SET:
        return False
    try:
        head, claims_text, signature_text = token.split(".")
        header = json.loads(_unpad(head))
        algorithm = str(scheme.algorithm)
        if header.get("alg") != algorithm or "crit" in header:
            return False
        signature = _unpad(signature_text)
        if len(signature) > _MAX_SIGNATURE:
            return False
        message = f"{head}.{claims_text}".encode("ascii")
        entries = json.loads(keys)["keys"][:_MAX_KEYS]
        named = header.get("kid")
        if named is not None:
            entries = [item for item in entries if item.get("kid") == named]
        for entry in entries[:8]:
            try:
                key = _jwk(entry, algorithm)
                if key is None or not _token_signature(key, algorithm, signature, message):
                    continue
            except Exception:  # noqa: BLE001 - this key proves nothing
                continue
            claims = json.loads(_unpad(claims_text))
            return _claims_hold(scheme, claims, audience, body, float(now), int(leeway_s))
        return False
    except Exception:  # noqa: BLE001 - a proof that cannot be read is false
        return False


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
