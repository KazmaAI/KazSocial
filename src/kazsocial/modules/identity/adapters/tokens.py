"""One-time tokens and codes, kept as digests in user_credentials with their purpose, expiry and attempt
count."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import UUID

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import UserId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.identity.adapters.calls import run, value
from kazsocial.modules.identity.ports import OneTimeTokenPort, TokenPurpose
from kazsocial.modules.security.ports import pbkdf2_sha256

#: Wrong answers before a code's challenge is dead.
_CODE_TRIES = 5


def _digest(token: str) -> str:
    """A token holds 256 random bits, so one hash is enough."""
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def _code_digest(challenge: UUID, code: str) -> str:
    """A code is short, so its hash is slow and salted with its challenge."""
    return pbkdf2_sha256(
        code.encode("utf-8", "surrogatepass"), challenge.bytes, 600_000).hex()


def _seconds(valid_for: timedelta) -> int:
    seconds = int(valid_for.total_seconds())
    if not 0 < seconds <= 7 * 86400:
        raise ConfigError("A token lasts at most seven days. مدة الرمز سبعة أيام على الأكثر.")
    return seconds


class BuiltinOneTimeTokens(Adapter, OneTimeTokenPort):
    """One-time tokens and codes, kept as digests in user_credentials with their purpose, expiry and attempt
    count.
    """

    option_id = "identity.tokens.builtin"

    async def _store(self, credential: UUID, user_id, purpose, digest: str, seconds: int) -> None:
        await run(
            self, "select kazsocial_issue_token(%s, %s, %s, %s, %s)",
            (credential, user_id, purpose.value, digest, seconds),
        )

    @tenantless
    async def issue_token(self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta) -> str:
        token = secrets.token_urlsafe(32)
        await self._store(new_id(), user_id, purpose, _digest(token), _seconds(valid_for))
        return token

    @tenantless
    async def redeem_token(self, purpose: TokenPurpose, token: str) -> UserId | None:
        found = await value(
            self, "select kazsocial_redeem_token(%s, %s)", (purpose.value, _digest(token)))
        return None if found is None else UserId(found)

    @tenantless
    async def issue_code(
        self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta, digits: int = 6
    ) -> tuple[str, str]:
        if not 6 <= digits <= 10:
            raise ConfigError("A code has 6 to 10 digits. الرمز من 6 إلى 10 أرقام.")
        challenge = new_id()
        code = f"{secrets.randbelow(10 ** digits):0{digits}d}"
        digest = await asyncio.to_thread(_code_digest, challenge, code)
        await self._store(challenge, user_id, purpose, digest, _seconds(valid_for))
        return str(challenge), code

    @tenantless
    async def redeem_code(self, challenge_id: str, code: str) -> UserId | None:
        """The attempt is counted first; of two right answers one wins."""
        try:
            challenge = UUID(challenge_id)
        except ValueError:
            return None
        held = await value(self, "select kazsocial_try_code(%s, %s)", (challenge, _CODE_TRIES))
        if held is None:
            return None
        digest = await asyncio.to_thread(_code_digest, challenge, code[:32])
        if not hmac.compare_digest(digest, str(held)):
            return None
        found = await value(self, "select kazsocial_spend_code(%s)", (challenge,))
        return None if found is None else UserId(found)

    @tenantless
    async def revoke_all(self, user_id: UserId, purpose: TokenPurpose) -> int:
        return int(await value(
            self, "select kazsocial_revoke_tokens(%s, %s)", (user_id, purpose.value)))
