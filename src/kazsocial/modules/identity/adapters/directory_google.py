"""Users and groups of Google Workspace through the Admin SDK Directory API."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import (
    DirectoryEntry,
    DirectoryPort,
    ExternalIdentity,
    SsoConnection,
    SyncReport,
)


class GoogleDirectory(Adapter, DirectoryPort):
    """Users and groups of Google Workspace through the Admin SDK Directory API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.directory.google"

    async def authenticate(
        self, connection: SsoConnection, username: str, password: str
    ) -> ExternalIdentity | None:
        self._not_wired()

    async def search(
        self, ctx: Context, connection: SsoConnection, query: str, limit: int = 25
    ) -> tuple[DirectoryEntry, ...]:
        self._not_wired()

    async def groups_of(self, ctx: Context, connection: SsoConnection, subject: str) -> tuple[str, ...]:
        self._not_wired()

    async def sync(self, ctx: Context, connection: SsoConnection) -> SyncReport:
        self._not_wired()

    async def test_connection(self, ctx: Context, connection: SsoConnection) -> tuple[str, ...]:
        self._not_wired()
