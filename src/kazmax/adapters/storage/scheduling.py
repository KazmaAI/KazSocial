"""Schedules, slots, calendars and campaigns, in Postgres."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.ids import WorkspaceId
from kazmax.kernel.base import Adapter
from kazmax.ports.scheduling import (
    CalendarDay,
    CalendarId,
    CampaignId,
    CampaignInfo,
    CampaignStatus,
    DueSchedule,
    ScheduleId,
    ScheduleInfo,
    ScheduleSpec,
    ScheduleStatus,
    ScheduleStorePort,
    Slot,
    SlotId,
    SlotStatus,
)


class PostgresScheduleStore(Adapter, ScheduleStorePort):
    """Schedules and campaigns in Postgres. Stub: every method raises NotWired.

    schedules, schedule_slots, calendars, calendar_days, campaigns and campaign_items; due schedules are
    claimed with FOR UPDATE SKIP LOCKED by the dispatcher role.
    """

    option_id = "schedule.store.postgres"

    async def create_schedule(self, ctx: Context, spec: ScheduleSpec) -> ScheduleId:
        self._not_wired()

    async def get_schedule(self, ctx: Context, schedule_id: ScheduleId) -> ScheduleInfo | None:
        self._not_wired()

    async def list_schedules(
        self, ctx: Context, *, status: ScheduleStatus | None = None, limit: int = 100
    ) -> list[ScheduleInfo]:
        self._not_wired()

    async def update_schedule(self, ctx: Context, schedule_id: ScheduleId, spec: ScheduleSpec) -> None:
        self._not_wired()

    async def set_status(self, ctx: Context, schedule_id: ScheduleId, status: ScheduleStatus) -> None:
        self._not_wired()

    async def claim_due(self, now: datetime, *, limit: int = 100) -> list[DueSchedule]:
        self._not_wired()

    async def record_fire(
        self, ctx: Context, schedule_id: ScheduleId, *, fired_at: datetime, next_fire_at: datetime | None
    ) -> None:
        self._not_wired()

    async def add_slots(
        self, ctx: Context, schedule_id: ScheduleId, times: Sequence[datetime]
    ) -> list[SlotId]:
        self._not_wired()

    async def list_slots(
        self, ctx: Context, schedule_id: ScheduleId, start: datetime, end: datetime
    ) -> list[Slot]:
        self._not_wired()

    async def set_slot(
        self, ctx: Context, slot_id: SlotId, status: SlotStatus, *, draft_id: UUID | None = None
    ) -> None:
        self._not_wired()

    async def calendar_days(
        self, ctx: Context, calendar_id: CalendarId, start: date, end: date
    ) -> list[CalendarDay]:
        self._not_wired()

    async def put_calendar_days(
        self, ctx: Context, calendar_id: CalendarId, days: Sequence[CalendarDay]
    ) -> int:
        self._not_wired()

    async def create_campaign(self, ctx: Context, name: str, *, workspace_id: WorkspaceId) -> CampaignId:
        self._not_wired()

    async def get_campaign(self, ctx: Context, campaign_id: CampaignId) -> CampaignInfo | None:
        self._not_wired()

    async def set_campaign_status(
        self, ctx: Context, campaign_id: CampaignId, status: CampaignStatus
    ) -> None:
        self._not_wired()

    async def set_campaign_items(
        self, ctx: Context, campaign_id: CampaignId, draft_ids: Sequence[UUID]
    ) -> None:
        self._not_wired()
