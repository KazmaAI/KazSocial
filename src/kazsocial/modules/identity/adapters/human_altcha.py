"""ALTCHA proof-of-work checks, served by KazSocial itself with no outside service."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import HumanCheckPort


class AltchaHumanCheck(Adapter, HumanCheckPort):
    """ALTCHA proof-of-work checks, served by KazSocial itself with no outside service.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.human_check.altcha"

    async def challenge(self) -> Mapping[str, object]:
        self._not_wired()

    async def verify(self, response: str, remote_ip: str) -> bool:
        self._not_wired()
