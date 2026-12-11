"""Users and their linked provider identities, in users and user_identities."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import TenantId, UserId
from kazmax.kernel.base import Adapter
from kazmax.modules.identity.ports import ExternalIdentity, User, UserStore


class PostgresUserStore(Adapter, UserStore):
    """Users and their linked provider identities, in users and user_identities.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.store.users"

    async def get_user(self, user_id: UserId) -> User | None:
        self._not_wired()

    async def find_by_email(self, email: str) -> User | None:
        self._not_wired()

    async def create_user(self, email: str, display_name: str, locale: Locale) -> User:
        self._not_wired()

    async def update_user(self, user_id: UserId, changes: Mapping[str, object]) -> User:
        self._not_wired()

    async def set_disabled(self, user_id: UserId, disabled: bool) -> None:
        self._not_wired()

    async def delete_user(self, user_id: UserId) -> None:
        self._not_wired()

    async def link_identity(self, user_id: UserId, identity: ExternalIdentity) -> None:
        self._not_wired()

    async def unlink_identity(self, user_id: UserId, provider: str, subject: str) -> None:
        self._not_wired()

    async def find_by_identity(self, provider: str, subject: str) -> User | None:
        self._not_wired()

    async def identities_of(self, user_id: UserId) -> tuple[ExternalIdentity, ...]:
        self._not_wired()

    async def tenants_of(self, user_id: UserId) -> tuple[TenantId, ...]:
        self._not_wired()
