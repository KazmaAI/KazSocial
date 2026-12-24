"""X Communities: found, tracked and posted in."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XCommunityInfo, XCommunityRecord, XCommunityRef, XContentRecordsPort, XPage,
    XPostRef, XPostRequest,
)
from kazsocial.modules.networks.x.services.publishing import XPublishingService


class XCommunityService:
    """Finds Communities and posts in them through the publishing service."""

    def __init__(self, api: XApiPort, records: XContentRecordsPort, publishing: XPublishingService) -> None:
        self._api = api
        self._records = records
        self._publishing = publishing

    async def search(self, ctx: Context, account_id: XAccountId, query: str) -> XPage[XCommunityInfo]:
        """Search Communities."""
        not_wired("x.workflow.communities.search")

    async def community(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef,
    ) -> XCommunityInfo:
        """One Community."""
        not_wired("x.workflow.communities.get")

    async def track(self, ctx: Context, account_id: XAccountId, community: XCommunityRef) -> XCommunityRecord:
        """Keep a Community for the account."""
        not_wired("x.workflow.communities.track")

    async def post(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef, post: XPostRequest,
    ) -> EffectResult:
        """Publish in a Community."""
        not_wired("x.workflow.communities.post")

    async def reply(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef, in_reply_to: XPostRef,
        post: XPostRequest,
    ) -> EffectResult:
        """Reply inside a Community."""
        not_wired("x.workflow.communities.reply")

    async def communities(self, ctx: Context, account_id: XAccountId) -> tuple[XCommunityRecord, ...]:
        """Communities kept for the account."""
        not_wired("x.workflow.communities.list")
