"""Link safety checks.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import LinkSafetyPort, LinkVerdict


class GoogleWebRiskLinks(Adapter, LinkSafetyPort):
    """Google Web Risk. Stub: every method raises NotWired.

    The Web Risk API (the commercial Safe Browsing).
    """

    option_id = "moderation.links.google_web_risk"

    async def check_links(self, ctx: Context, urls: tuple[str, ...]) -> tuple[LinkVerdict, ...]:
        self._not_wired()


class VirusTotalLinks(Adapter, LinkSafetyPort):
    """VirusTotal. Stub: every method raises NotWired.

    The VirusTotal API v3 URL reports.
    """

    option_id = "moderation.links.virustotal"

    async def check_links(self, ctx: Context, urls: tuple[str, ...]) -> tuple[LinkVerdict, ...]:
        self._not_wired()


class UrlhausLinks(Adapter, LinkSafetyPort):
    """URLhaus. Stub: every method raises NotWired.

    abuse.ch URLhaus, downloaded list or API.
    """

    option_id = "moderation.links.urlhaus"

    async def check_links(self, ctx: Context, urls: tuple[str, ...]) -> tuple[LinkVerdict, ...]:
        self._not_wired()
