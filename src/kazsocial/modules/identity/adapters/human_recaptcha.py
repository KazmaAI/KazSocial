"""Google reCAPTCHA (v3 or Enterprise), verified on the server."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import HumanCheckPort


class RecaptchaHumanCheck(Adapter, HumanCheckPort):
    """Google reCAPTCHA (v3 or Enterprise), verified on the server.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.human_check.recaptcha"

    async def challenge(self) -> Mapping[str, object]:
        self._not_wired()

    async def verify(self, response: str, remote_ip: str) -> bool:
        self._not_wired()
