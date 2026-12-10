"""Ciphers: envelope encryption and deterministic encryption."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import CipherPort, KeyPurpose, Sealed


class AesGcmEnvelopeCipher(Adapter, CipherPort):
    """Envelope encryption with AES-256-GCM. Stub: every method raises NotWired.

    cryptography's AESGCM: a fresh data key per object, 96-bit random nonces, associated data binding
    tenant, table, column and row.
    """

    option_id = "secrets.envelope.aes_gcm"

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
