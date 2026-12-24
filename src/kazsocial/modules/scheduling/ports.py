"""Scheduling: the store of schedules, posting slots and campaigns.

A schedule fires jobs under its tenant. Times are stored in UTC and shown in
the member's time zone and calendar. Calendars, holidays and recurrence rules
are the jobs module's.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.base import Port, tenantless
from kazsocial.modules.conversations.ports import DraftId
from kazsocial.modules.jobs.ports import CalendarId, Recurrence

ScheduleId = NewType("ScheduleId", UUID)
SlotId = NewType("SlotId", UUID)
CampaignId = NewType("CampaignId", UUID)


class ScheduleStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class SlotStatus(StrEnum):
    FREE = "free"
    FILLED = "filled"
    SKIPPED = "skipped"
    PUBLISHED = "published"
    MISSED = "missed"


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class BlockReason(StrEnum):
    """Why a time is not allowed for posting."""

    BLACKOUT = "blackout"
    QUIET_HOURS = "quiet_hours"
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    KILL_SWITCH = "kill_switch"


@dataclass(frozen=True, slots=True)
class ScheduleSpec:
    recurrence: Recurrence
    #: What fires: ``post_draft``, ``campaign_item``, ``report``, ``job``.
    target_kind: str
    target_id: UUID | None = None
    job_kind: str | None = None
    workspace_id: WorkspaceId | None = None
    calendar_id: CalendarId | None = None
    respect_blackouts: bool = True
    skip_holidays: bool = False
    skip_weekends: bool = False


@dataclass(frozen=True, slots=True)
class ScheduleInfo:
    id: ScheduleId
    spec: ScheduleSpec
    status: ScheduleStatus
    next_fire_at: datetime | None = None
    last_fired_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Slot:
    """``schedule_slots``: a time a schedule keeps for one post."""

    id: SlotId
    schedule_id: ScheduleId
    slot_at: datetime
    status: SlotStatus
    draft_id: DraftId | None = None


@dataclass(frozen=True, slots=True)
class CampaignInfo:
    """``campaigns``: posts planned together, with a start and an end."""

    id: CampaignId
    name: str
    status: CampaignStatus
    starts_at: datetime | None = None
    ends_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DueSchedule:
    tenant_id: TenantId
    schedule_id: ScheduleId
    fire_at: datetime


class ScheduleStorePort(Port):
    """Schedules, slots and campaigns."""

    @abstractmethod
    async def create_schedule(self, ctx: Context, spec: ScheduleSpec) -> ScheduleId:
        """Store a schedule and its first fire time."""

    @abstractmethod
    async def get_schedule(self, ctx: Context, schedule_id: ScheduleId) -> ScheduleInfo | None:
        """One schedule."""

    @abstractmethod
    async def list_schedules(
        self, ctx: Context, *, status: ScheduleStatus | None = None, limit: int = 100
    ) -> list[ScheduleInfo]:
        """The tenant's schedules."""

    @abstractmethod
    async def update_schedule(self, ctx: Context, schedule_id: ScheduleId, spec: ScheduleSpec) -> None:
        """Replace a schedule's rule and target."""

    @abstractmethod
    async def set_status(self, ctx: Context, schedule_id: ScheduleId, status: ScheduleStatus) -> None:
        """Pause, resume, finish or cancel."""

    @tenantless
    @abstractmethod
    async def claim_due(self, now: datetime, *, limit: int = 100) -> list[DueSchedule]:
        """Schedules due across tenants, claimed so that only one scheduler fires each."""

    @abstractmethod
    async def record_fire(
        self, ctx: Context, schedule_id: ScheduleId, *, fired_at: datetime, next_fire_at: datetime | None
    ) -> None:
        """Record a fire and the next fire time."""

    @abstractmethod
    async def add_slots(
        self, ctx: Context, schedule_id: ScheduleId, times: Sequence[datetime]
    ) -> list[SlotId]:
        """Open posting slots."""

    @abstractmethod
    async def list_slots(
        self, ctx: Context, schedule_id: ScheduleId, start: datetime, end: datetime
    ) -> list[Slot]:
        """Slots between two times."""

    @abstractmethod
    async def set_slot(
        self, ctx: Context, slot_id: SlotId, status: SlotStatus, *, draft_id: DraftId | None = None
    ) -> None:
        """Fill, skip, release or mark a slot published."""

    @abstractmethod
    async def create_campaign(self, ctx: Context, name: str, *, workspace_id: WorkspaceId) -> CampaignId:
        """A new campaign in draft."""

    @abstractmethod
    async def get_campaign(self, ctx: Context, campaign_id: CampaignId) -> CampaignInfo | None:
        """One campaign."""

    @abstractmethod
    async def set_campaign_status(
        self, ctx: Context, campaign_id: CampaignId, status: CampaignStatus
    ) -> None:
        """Move a campaign to *status*."""

    @abstractmethod
    async def set_campaign_items(
        self, ctx: Context, campaign_id: CampaignId, draft_ids: Sequence[DraftId]
    ) -> None:
        """The campaign's drafts, in order (``campaign_items``)."""

    @abstractmethod
    async def campaign_items(self, ctx: Context, campaign_id: CampaignId) -> list[DraftId]:
        """The campaign's drafts, in order."""
