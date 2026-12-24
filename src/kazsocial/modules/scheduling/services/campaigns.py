"""Campaigns: a planned series of posts, started, paused, resumed and finished as one."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.scheduling.ports import CampaignId, ScheduleStorePort

logger = logging.getLogger(__name__)


class CampaignService:
    """Runs campaigns; each change writes ``campaign.*`` events."""

    def __init__(self, store: ScheduleStorePort, outbox: OutboxPort) -> None:
        self._store = store
        self._outbox = outbox

    async def create(
        self, ctx: Context, name: str, *, workspace_id: UUID, account_id: UUID | None = None
    ) -> CampaignId:
        """A new campaign in draft."""
        not_wired("schedule.campaigns")

    async def plan(
        self, ctx: Context, campaign_id: CampaignId, items: Sequence[tuple[UUID, datetime]]
    ) -> None:
        """Set the campaign's drafts and their planned times."""
        not_wired("schedule.campaigns")

    async def start(self, ctx: Context, campaign_id: CampaignId) -> None:
        """Schedule every item; each still passes its approval policy."""
        not_wired("schedule.campaigns.start")

    async def pause(self, ctx: Context, campaign_id: CampaignId) -> None:
        """Hold every item not yet published (a crisis mode pauses campaigns too)."""
        not_wired("schedule.campaigns.pause")

    async def resume(self, ctx: Context, campaign_id: CampaignId) -> None:
        """Schedule the held items again from now."""
        not_wired("schedule.campaigns.resume")

    async def cancel(self, ctx: Context, campaign_id: CampaignId) -> None:
        """Withdraw every item not yet published."""
        not_wired("schedule.campaigns.cancel")

    async def finish(self, ctx: Context, campaign_id: CampaignId) -> None:
        """Close a campaign whose items are all done."""
        not_wired("schedule.campaigns.finish")
