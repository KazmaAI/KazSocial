"""Single-use recovery codes, kept as digests."""

from __future__ import annotations

from kazmax.kernel.ids import UserId
from kazmax.kernel.base import Adapter
from kazmax.modules.identity.ports import RecoveryCodePort


class BuiltinRecoveryCodes(Adapter, RecoveryCodePort):
    """Single-use recovery codes, kept as digests.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.mfa.recovery_codes"

    async def generate(self, user_id: UserId, count: int = 10) -> tuple[str, ...]:
        self._not_wired()

    async def redeem(self, user_id: UserId, code: str) -> bool:
        self._not_wired()

    async def remaining(self, user_id: UserId) -> int:
        self._not_wired()
