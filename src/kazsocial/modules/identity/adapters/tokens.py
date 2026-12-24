"""One-time tokens and codes, kept as digests in user_credentials with their purpose, expiry and attempt
count."""

from __future__ import annotations

from datetime import timedelta

from kazsocial.kernel.ids import UserId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import OneTimeTokenPort, TokenPurpose


class BuiltinOneTimeTokens(Adapter, OneTimeTokenPort):
    """One-time tokens and codes, kept as digests in user_credentials with their purpose, expiry and attempt
    count.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.tokens.builtin"

    async def issue_token(self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta) -> str:
        self._not_wired()

    async def redeem_token(self, purpose: TokenPurpose, token: str) -> UserId | None:
        self._not_wired()

    async def issue_code(
        self, user_id: UserId, purpose: TokenPurpose, valid_for: timedelta, digits: int = 6
    ) -> tuple[str, str]:
        self._not_wired()

    async def redeem_code(self, challenge_id: str, code: str) -> UserId | None:
        self._not_wired()

    async def revoke_all(self, user_id: UserId, purpose: TokenPurpose) -> int:
        self._not_wired()
