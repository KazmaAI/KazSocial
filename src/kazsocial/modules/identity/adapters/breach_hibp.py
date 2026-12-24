"""Breached passwords through the Pwned Passwords range API: only the first five characters of a SHA-1 digest
leave (k-anonymity)."""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import BreachedPasswordPort


class HibpBreachCheck(Adapter, BreachedPasswordPort):
    """Breached passwords through the Pwned Passwords range API: only the first five characters of a SHA-1
    digest leave (k-anonymity).

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.password.breach.hibp"

    async def is_breached(self, password: str) -> bool:
        self._not_wired()
