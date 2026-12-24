"""Breached passwords from a local list of digests, for installs with no internet."""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import BreachedPasswordPort


class OfflineBreachList(Adapter, BreachedPasswordPort):
    """Breached passwords from a local list of digests, for installs with no internet.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.password.breach.offline"

    async def is_breached(self, password: str) -> bool:
        self._not_wired()
