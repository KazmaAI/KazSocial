"""A local master key, for installs with no outside KMS."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import KeyId, KeyManagementPort, KeyPurpose, KeyVersion, WrappedKey


class LocalMasterKey(Adapter, KeyManagementPort):
    """Local master key. Stub: every method raises NotWired.

    A 256-bit master key read from a file outside the data directory (or derived from a passphrase with
    scrypt); it wraps data keys with AES-256-GCM.
    """

    option_id = "secrets.kms.local"

    async def create_key(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        self._not_wired()

    async def generate_data_key(self, ctx: Context, purpose: KeyPurpose) -> tuple[bytes, WrappedKey]:
        self._not_wired()

    async def wrap(self, ctx: Context, purpose: KeyPurpose, plaintext_key: bytes) -> WrappedKey:
        self._not_wired()

    async def unwrap(self, ctx: Context, wrapped: WrappedKey) -> bytes:
        self._not_wired()

    async def rewrap(self, ctx: Context, wrapped: WrappedKey) -> WrappedKey:
        self._not_wired()

    async def rotate(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        self._not_wired()

    async def list_versions(self, ctx: Context, purpose: KeyPurpose) -> list[KeyVersion]:
        self._not_wired()

    async def retire_version(self, ctx: Context, key_id: KeyId, version: int) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()
