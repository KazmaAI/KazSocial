"""HashiCorp Vault: secrets (KV v2) and keys (Transit)."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import (
    KeyId,
    KeyManagementPort,
    KeyPurpose,
    KeyVersion,
    SecretMeta,
    SecretRef,
    SecretStorePort,
    SecretValue,
    WrappedKey,
)


class HashiCorpVault(Adapter, SecretStorePort):
    """HashiCorp Vault. Stub: every method raises NotWired.

    Vault's KV v2 HTTP API through hvac, with AppRole, Kubernetes or JWT auth; a path per tenant.
    """

    option_id = "secrets.hashicorp_vault"

    async def put(self, ctx: Context, name: str, value: SecretValue, *, purpose: str) -> SecretRef:
        self._not_wired()

    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        self._not_wired()

    async def rotate(self, ctx: Context, ref: SecretRef, value: SecretValue) -> SecretRef:
        self._not_wired()

    async def describe(self, ctx: Context, ref: SecretRef) -> SecretMeta:
        self._not_wired()

    async def list_secrets(self, ctx: Context, *, prefix: str = "") -> list[SecretMeta]:
        self._not_wired()

    async def destroy_version(self, ctx: Context, ref: SecretRef, version: int) -> None:
        self._not_wired()

    async def delete(self, ctx: Context, ref: SecretRef) -> None:
        self._not_wired()

    async def health(self) -> bool:
        self._not_wired()


class VaultTransitKeys(Adapter, KeyManagementPort):
    """HashiCorp Vault Transit keys. Stub: every method raises NotWired.

    Vault's Transit engine: datakey, decrypt and rewrap; versioned keys with rotation.
    """

    option_id = "secrets.kms.vault_transit"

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
