"""X Spaces: found, watched and announced."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XPage, XPost, XPostRequest, XSpaceInfo, XSpaceRecord,
    XSpaceRef, XUser, XUserRef,
)
from kazsocial.modules.networks.x.services.publishing import XPublishingService


class XSpacesService:
    """Finds and watches Spaces, and announces the organisation's own in posts."""

    def __init__(self, api: XApiPort, records: XContentRecordsPort, publishing: XPublishingService) -> None:
        self._api = api
        self._records = records
        self._publishing = publishing

    async def search(
        self, ctx: Context, account_id: XAccountId, query: str, *, state: str = "all",
    ) -> tuple[XSpaceInfo, ...]:
        """Search Spaces by title."""
        not_wired("x.workflow.spaces.search")

    async def space(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XSpaceInfo:
        """One Space."""
        not_wired("x.workflow.spaces.get")

    async def watch_hosts(
        self, ctx: Context, account_id: XAccountId, hosts: Sequence[XUserRef],
    ) -> tuple[XSpaceRecord, ...]:
        """Keep live and scheduled Spaces of some hosts."""
        not_wired("x.workflow.spaces.watch")

    async def posts(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XPage[XPost]:
        """Posts shared in a Space."""
        not_wired("x.workflow.spaces.posts")

    async def announce(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, post: XPostRequest,
    ) -> EffectResult:
        """Publish a post that links the Space."""
        not_wired("x.workflow.spaces.announce")

    async def ticket_buyers(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XPage[XUser]:
        """Ticket buyers of a Space."""
        not_wired("x.workflow.spaces.buyers")
