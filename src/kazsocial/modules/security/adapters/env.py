"""Secrets from the environment and from mounted files."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import SecretMeta, SecretRef, SecretStorePort, SecretValue


class EnvironmentSecrets(Adapter, SecretStorePort):
    """Environment variables (development). Stub: every method raises NotWired.

    Reads KAZSOCIAL_SECRET_<NAME>; read-only; refused outside development mode, because the environment
    reaches child processes.
    """

    option_id = "secrets.env"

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


class MountedFileSecrets(Adapter, SecretStorePort):
    """Mounted secret files. Stub: every method raises NotWired.

    Docker and Kubernetes secrets mounted as files (/run/secrets/<name>); read-only.
    """

    option_id = "secrets.files"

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
