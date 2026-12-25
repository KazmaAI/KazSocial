"""Local passwords hashed with PBKDF2-HMAC-SHA256 from the standard library, for installs that must use FIPS
140 approved algorithms.

The work factor is OWASP's figure for PBKDF2-HMAC-SHA256, 600,000 iterations:
https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
(read 2026-12-25).
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import secrets
from datetime import datetime

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import UserId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.identity.adapters.calls import run
from kazsocial.modules.identity.ports import PasswordPolicy, PasswordPort
from kazsocial.modules.security.ports import pbkdf2_sha256

ITERATIONS = 600_000
#: A longer password is refused unread, so hashing one cannot be made costly.
LONGEST = 1024
_KEPT = 10


def _hash(password: str, salt: bytes, iterations: int) -> bytes:
    return pbkdf2_sha256(password.encode("utf-8", "surrogatepass"), salt, iterations)


def _encode(password: str) -> str:
    salt = secrets.token_bytes(16)
    parts = (base64.b64encode(item).decode() for item in (salt, _hash(password, salt, ITERATIONS)))
    return "$".join(("pbkdf2-sha256", str(ITERATIONS), *parts))


def _matches(password: str, encoded: str) -> bool:
    name, iterations, salt, digest = encoded.split("$")
    if name != "pbkdf2-sha256":
        return False
    found = _hash(password, base64.b64decode(salt), int(iterations))
    return hmac.compare_digest(found, base64.b64decode(digest))


#: Compared when there is no password, so that answer takes as long as a wrong one.
_NO_PASSWORD = "pbkdf2-sha256$600000$AAAAAAAAAAAAAAAAAAAAAA==$" + "A" * 43 + "="


class Pbkdf2Passwords(Adapter, PasswordPort):
    """Local passwords hashed with PBKDF2-HMAC-SHA256 from the standard library, for installs that must use
    FIPS 140 approved algorithms. Hashing runs in a worker thread.
    """

    option_id = "identity.password.pbkdf2"

    async def _rows(self, user_id: UserId, count: int) -> list:
        return await run(
            self, "select verifier, is_current, set_at from kazsocial_passwords(%s, %s)",
            (user_id, count), many=True,
        )

    async def _current(self, user_id: UserId):
        rows = await self._rows(user_id, _KEPT)
        return next((row for row in rows if row["is_current"]), None)

    @tenantless
    async def set_password(self, user_id: UserId, password: str) -> None:
        """Ends every session and unused token of the person."""
        if not password or len(password) > LONGEST:
            raise ConfigError("A password is 1 to 1024 characters. كلمة المرور من 1 إلى 1024 حرفا.")
        encoded = await asyncio.to_thread(_encode, password)
        await run(
            self, "select kazsocial_set_password(%s, %s, %s, %s)",
            (new_id(), user_id, encoded, _KEPT),
        )

    @tenantless
    async def verify_password(self, user_id: UserId, password: str) -> bool:
        """An older, weaker hash is renewed here, when the password is right."""
        if len(password) > LONGEST:
            return False
        row = await self._current(user_id)
        encoded = _NO_PASSWORD if row is None else str(row["verifier"])
        right = await asyncio.to_thread(_matches, password, encoded)
        if row is None or not right:
            return False
        if int(encoded.split("$")[1]) < ITERATIONS:
            renewed = await asyncio.to_thread(_encode, password)
            await run(
                self, "select kazsocial_renew_password(%s, %s, %s)", (user_id, encoded, renewed))
        return True

    @tenantless
    async def has_password(self, user_id: UserId) -> bool:
        return await self._current(user_id) is not None

    @tenantless
    async def strength_problems(self, password: str, policy: PasswordPolicy) -> tuple[str, ...]:
        """Length and repetition. A breach list is ``BreachedPasswordPort``'s question."""
        shortest = max(int(policy.min_length), 8)
        problems = []
        if len(password) < shortest:
            problems.append(f"At least {shortest} characters. {shortest} حرفا على الأقل.")
        if len(password) > LONGEST:
            problems.append("At most 1024 characters. 1024 حرفا على الأكثر.")
        if password and len(set(password)) < 4:
            problems.append("Too few different characters. أحرف مختلفة قليلة جدا.")
        return tuple(problems)

    @tenantless
    async def used_before(self, user_id: UserId, password: str, history: int) -> bool:
        if len(password) > LONGEST:
            return False
        for row in await self._rows(user_id, min(history, _KEPT)):
            if await asyncio.to_thread(_matches, password, str(row["verifier"])):
                return True
        return False

    @tenantless
    async def changed_at(self, user_id: UserId) -> datetime | None:
        row = await self._current(user_id)
        return None if row is None else row["set_at"]

    @tenantless
    async def remove_password(self, user_id: UserId) -> None:
        await run(self, "select kazsocial_remove_password(%s)", (user_id,))
