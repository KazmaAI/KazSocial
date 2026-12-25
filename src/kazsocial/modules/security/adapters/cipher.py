"""Ciphers: envelope encryption and deterministic encryption."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import CipherPort, KeyPurpose, Sealed


class AesGcmEnvelopeCipher(Adapter, CipherPort):
    """Envelope encryption with AES-256-GCM, the sealing the vault stores.

    cryptography's AESGCM: a fresh data key per object, 96-bit random nonces,
    and associated data the caller supplies (the vault binds tenant, secret
    and version). The key-management adapter wraps the data key; this adapter
    never holds a key in clear beyond the call.
    """

    option_id = "secrets.envelope.aes_gcm"

    def _kms(self):
        from kazsocial.modules.security.adapters.kms_local import LocalMasterKey

        given = self.config.get("kms")
        if given is not None:
            return given
        return LocalMasterKey(self.config)

    async def seal(self, ctx: Context, plaintext: bytes, *, purpose: KeyPurpose, aad: bytes) -> Sealed:
        import os

        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        data_key, wrapped = await self._kms().generate_data_key(ctx, purpose)
        nonce = os.urandom(12)
        ciphertext = AESGCM(data_key).encrypt(nonce, plaintext, aad)
        return Sealed("AES-256-GCM", nonce, ciphertext, wrapped)

    async def open(self, ctx: Context, sealed: Sealed, *, aad: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from kazsocial.kernel.errors import ConfigError

        if sealed.algorithm != "AES-256-GCM":
            raise ConfigError(
                "The sealed value uses an unknown algorithm. القيمة المختومة تستخدم خوارزمية غير معروفة.",
            )
        data_key = await self._kms().unwrap(ctx, sealed.wrapped_key)
        try:
            return AESGCM(data_key).decrypt(sealed.nonce, sealed.ciphertext, aad)
        except Exception as exc:
            raise ConfigError(
                "The sealed value could not be opened. تعذّر فتح القيمة المختومة.",
            ) from exc

    async def encrypt_column(self, ctx: Context, table: str, column: str, value: bytes) -> bytes:
        self._not_wired()

    async def decrypt_column(self, ctx: Context, table: str, column: str, blob: bytes) -> bytes:
        self._not_wired()

    async def blind_index(self, ctx: Context, table: str, column: str, folded_value: str) -> bytes:
        """HMAC-SHA256 under a key of this organisation, table and column.

        The key is derived from the master key, which stays in its adapter. A KMS
        that cannot derive one has no blind index.
        """
        import hashlib
        import hmac

        derive = getattr(self._kms(), "derive", None)
        if derive is None:
            self._not_wired()
        key = await derive(ctx, f"blind_index|{table}|{column}")
        return hmac.new(key, folded_value.encode(), hashlib.sha256).digest()

    async def reencrypt(self, ctx: Context, blob: bytes) -> bytes:
        self._not_wired()


class AesSivCipher(Adapter, CipherPort):
    """Deterministic encryption (AES-SIV). Stub: every method raises NotWired.

    RFC 5297 AES-SIV through cryptography, for encrypted columns that must be matched by equality.
    """

    option_id = "security.crypto.aes_siv"

    async def seal(self, ctx: Context, plaintext: bytes, *, purpose: KeyPurpose, aad: bytes) -> Sealed:
        self._not_wired()

    async def open(self, ctx: Context, sealed: Sealed, *, aad: bytes) -> bytes:
        self._not_wired()

    async def encrypt_column(self, ctx: Context, table: str, column: str, value: bytes) -> bytes:
        self._not_wired()

    async def decrypt_column(self, ctx: Context, table: str, column: str, blob: bytes) -> bytes:
        self._not_wired()

    async def blind_index(self, ctx: Context, table: str, column: str, folded_value: str) -> bytes:
        self._not_wired()

    async def reencrypt(self, ctx: Context, blob: bytes) -> bytes:
        self._not_wired()
