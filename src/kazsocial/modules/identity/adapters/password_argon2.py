"""Local passwords hashed with Argon2id (RFC 9106), through argon2-cffi."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.ids import UserId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import PasswordPolicy, PasswordPort


class Argon2Passwords(Adapter, PasswordPort):
    """Local passwords hashed with Argon2id (RFC 9106), through argon2-cffi.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.password.argon2"

    async def set_password(self, user_id: UserId, password: str) -> None:
        self._not_wired()

    async def verify_password(self, user_id: UserId, password: str) -> bool:
        self._not_wired()

    async def has_password(self, user_id: UserId) -> bool:
        self._not_wired()

    async def strength_problems(self, password: str, policy: PasswordPolicy) -> tuple[str, ...]:
        self._not_wired()

    async def used_before(self, user_id: UserId, password: str, history: int) -> bool:
        self._not_wired()

    async def changed_at(self, user_id: UserId) -> datetime | None:
        self._not_wired()

    async def remove_password(self, user_id: UserId) -> None:
        self._not_wired()
