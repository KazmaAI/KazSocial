"""The built-in vault: secrets sealed in Postgres with envelope encryption."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import SecretMeta, SecretRef, SecretStorePort, SecretValue


class BuiltinVault(Adapter, SecretStorePort):
    """Built-in encrypted vault. Stub: every method raises NotWired.

    Secrets in vault_secrets, sealed with AES-256-GCM data keys that the configured key-management option
    wraps (envelope encryption); secret_refs holds only references.
    """

    option_id = "secrets.vault.builtin"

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
