"""Authenticator-app codes: RFC 6238 time-based one-time passwords (pyotp), seeds sealed in the vault."""

from __future__ import annotations

from kazmax.core.ids import UserId
from kazmax.ports.base import Adapter
from kazmax.ports.identity import TotpEnrolment, TotpPort


class BuiltinTotp(Adapter, TotpPort):
    """Authenticator-app codes: RFC 6238 time-based one-time passwords (pyotp), seeds sealed in the vault.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.mfa.totp"

    async def begin_enrolment(self, user_id: UserId, account_label: str) -> TotpEnrolment:
        self._not_wired()

    async def confirm_enrolment(self, user_id: UserId, code: str) -> bool:
        self._not_wired()

    async def verify(self, user_id: UserId, code: str) -> bool:
        self._not_wired()

    async def enrolled(self, user_id: UserId) -> bool:
        self._not_wired()

    async def remove(self, user_id: UserId) -> None:
        self._not_wired()
