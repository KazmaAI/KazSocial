"""Users and their linked provider identities, in users and user_identities."""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping

from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import TenantId, UserId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.text import fold
from kazsocial.modules.identity.adapters.calls import run
from kazsocial.modules.identity.ports import ExternalIdentity, User, UserStore

_NOT_AN_ADDRESS = "That is not an email address. هذا ليس عنوان بريد."


def _address(email: str) -> tuple[str, str]:
    """The address as given and as it is compared. A refusal does not repeat it."""
    given = email.strip()
    local, at, domain = given.rpartition("@")
    if not (local and at and domain) or any(part.isspace() for part in given):
        raise ConfigError(_NOT_AN_ADDRESS)
    return given, fold(given)


def _spelled(email: str) -> str:
    """An address as two are told apart: composed, in lower case.

    The folded form joins letters that different people's addresses differ by
    (ß and ss, the Arabic ya and alef maqsura). It only finds a candidate.
    """
    return unicodedata.normalize("NFC", email.strip()).lower()


class PostgresUserStore(Adapter, UserStore):
    """Users and their linked provider identities, in users and user_identities.

    A person is created, looked up by id or by folded address, and changed, and
    their organisations are listed. Disabling, deleting and provider identities
    raise ``NotWired``. No address is logged.
    """

    option_id = "identity.store.users"

    @tenantless
    async def get_user(self, user_id: UserId) -> User | None:
        return await self._find(user_id, None)

    @tenantless
    async def find_by_email(self, email: str) -> User | None:
        given, folded = _address(email)
        found = await self._find(None, folded)
        if found is None or _spelled(found.email) != _spelled(given):
            return None
        return found

    @tenantless
    async def create_user(self, email: str, display_name: str, locale: Locale) -> User:
        given, folded = _address(email)
        user = UserId(new_id())

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_create_user(%s, %s, %s, %s, %s)",
                (user, given, folded, display_name, locale.value),
            )

        if await self._database().dispatcher_transaction(work) is not True:
            raise PolicyRefused(
                "A person with that address already exists. يوجد شخص بهذا العنوان.",
                policy_id="identity.user_exists",
            )
        created = await self._find(user, None)
        assert created is not None
        return created

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The users have no database. المستخدمون بلا قاعدة بيانات.")
        return database

    async def _find(self, user_id: UserId | None, folded: str | None) -> User | None:
        async def work(session):
            return await session.fetch_one(
                "select id, email, display_name, locale, status, email_verified, created_at "
                "from kazsocial_find_user(%s, %s)",
                (user_id, folded),
            )

        row = await self._database().dispatcher_transaction(work)
        if row is None:
            return None
        return User(
            id=UserId(row["id"]), email=str(row["email"]),
            display_name=str(row["display_name"] or ""),
            email_verified=bool(row["email_verified"]), locale=Locale(row["locale"]),
            disabled=row["status"] != "active", created_at=row["created_at"],
        )

    @tenantless
    async def update_user(self, user_id: UserId, changes: Mapping[str, object]) -> User:
        """``display_name``, ``locale``, and ``email_verified`` set to True. The
        caller has checked the mailbox."""
        if not changes or set(changes) - {"display_name", "locale", "email_verified"} or (
            changes.get("email_verified", True) is not True
        ):
            raise ConfigError(
                "Only the name, the language and a proved address change. "
                "يتغير الاسم واللغة وإثبات العنوان فقط."
            )
        locale = Locale(changes["locale"]).value if "locale" in changes else None
        name = str(changes["display_name"]).strip() if "display_name" in changes else None

        await run(
            self, "select kazsocial_update_user(%s, %s, %s, %s)",
            (user_id, name, locale, "email_verified" in changes),
        )
        found = await self._find(user_id, None)
        assert found is not None
        return found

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

    @tenantless
    async def tenants_of(self, user_id: UserId) -> tuple[TenantId, ...]:
        rows = await run(
            self, "select id from kazsocial_user_organisations(%s) as id", (user_id,), many=True)
        return tuple(TenantId(row["id"]) for row in rows)
