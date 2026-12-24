"""Hardware security modules over PKCS#11."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import KeyId, KeyManagementPort, KeyPurpose, KeyVersion, WrappedKey


class Pkcs11Hsm(Adapter, KeyManagementPort):
    """Hardware security module (PKCS#11). Stub: every method raises NotWired.

    PKCS#11 v2.40 or 3.0 through python-pkcs11: CKM_AES_KEY_WRAP_KWP or RSA-OAEP wrapping; keys never
    leave the HSM.
    """

    option_id = "secrets.kms.pkcs11"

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
