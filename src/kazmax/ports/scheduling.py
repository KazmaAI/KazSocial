"""Scheduling: calendars, holidays, recurrence rules, and the store of schedules and campaigns.

A schedule fires jobs under its tenant. Times are stored in UTC and shown in
the member's time zone and calendar. The Gregorian calendar and the Hijri
calendar (Umm al-Qura) are equals, and holidays come per country, the Gulf
states first.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual, CalendarSystem  # CalendarSystem: the core's one list
from kazmax.kernel.ids import TenantId, WorkspaceId
from kazmax.kernel.base import Port, tenantless

ScheduleId = NewType("ScheduleId", UUID)
SlotId = NewType("SlotId", UUID)
CampaignId = NewType("CampaignId", UUID)
CalendarId = NewType("CalendarId", UUID)


# CalendarSystem is the core's one list (kazmax.kernel.i18n), re-exported here.

class RecurrenceKind(StrEnum):
    ONCE = "once"
    CRON = "cron"
    RRULE = "rrule"  # RFC 5545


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


class DayKind(StrEnum):
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    WORKING_OVERRIDE = "working_override"  # a weekend day declared a working day
    OBSERVANCE = "observance"  # marked, but not a day off


class BlockReason(StrEnum):
    """Why a time is not allowed for posting."""

    BLACKOUT = "blackout"
    QUIET_HOURS = "quiet_hours"
    HOLIDAY = "holiday"
    WEEKEND = "weekend"
    KILL_SWITCH = "kill_switch"


@dataclass(frozen=True, slots=True)
class CalendarDate:
    """A date in a calendar system."""

    system: CalendarSystem
    year: int
    month: int
    day: int


@dataclass(frozen=True, slots=True)
class CalendarDay:
    day: date
    kind: DayKind
    name: Bilingual | None = None
    hijri: CalendarDate | None = None


@dataclass(frozen=True, slots=True)
class Recurrence:
    kind: RecurrenceKind
    #: A cron expression, an RRULE, or empty for ``ONCE``.
    expression: str
    #: An IANA time zone, such as ``Asia/Kuwait``.
    timezone: str
    starts_at: datetime
    ends_at: datetime | None = None
    count: int | None = None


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
    id: SlotId
    schedule_id: ScheduleId
    slot_at: datetime
    status: SlotStatus
    draft_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CampaignInfo:
    id: CampaignId
    name: str
    status: CampaignStatus
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    item_ids: tuple[UUID, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class DueSchedule:
    tenant_id: TenantId
    schedule_id: ScheduleId
    fire_at: datetime


class CalendarSystemPort(Port):
    """One calendar system: conversion, month lengths and formatting."""

    @abstractmethod
    async def from_gregorian(self, ctx: Context, day: date) -> CalendarDate:
        """*day* in this calendar."""

    @abstractmethod
    async def to_gregorian(self, ctx: Context, value: CalendarDate) -> date:
        """The Gregorian date of *value*."""

    @abstractmethod
    async def month_length(self, ctx: Context, year: int, month: int) -> int:
        """Days in a month of this calendar."""

    @abstractmethod
    async def month_names(self, ctx: Context) -> list[Bilingual]:
        """The month names in English and Arabic."""

    @tenantless
    @abstractmethod
    async def supported_range(self) -> tuple[date, date]:
        """The Gregorian range this calendar converts reliably."""


class HolidaySourcePort(Port):
    """Where a country's holidays come from."""

    @abstractmethod
    async def days(self, ctx: Context, country: str, start: date, end: date) -> list[CalendarDay]:
        """Holidays and weekend overrides of *country* (ISO 3166-1 alpha-2) between two dates."""

    @abstractmethod
    async def refresh(self, ctx: Context, calendar_id: CalendarId) -> int:
        """Reload a calendar from its source into ``calendar_days``; return the days written."""

    @tenantless
    @abstractmethod
    async def countries(self) -> list[str]:
        """The countries this source covers."""


class RecurrencePort(Port):
    """Expands recurrence rules into times."""

    @abstractmethod
    async def validate(self, ctx: Context, recurrence: Recurrence) -> list[str]:
        """Problems with the rule; empty when it is valid."""

    @abstractmethod
    async def next_times(
        self, ctx: Context, recurrence: Recurrence, *, after: datetime, count: int = 10
    ) -> list[datetime]:
        """The next *count* times after *after*, in UTC, across daylight-saving changes."""

    @abstractmethod
    async def describe(self, ctx: Context, recurrence: Recurrence) -> Bilingual:
        """The rule in plain English and Arabic."""


class ScheduleStorePort(Port):
    """Schedules, slots, calendars and campaigns."""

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
        self, ctx: Context, slot_id: SlotId, status: SlotStatus, *, draft_id: UUID | None = None
    ) -> None:
        """Fill, skip, release or mark a slot published."""

    @abstractmethod
    async def calendar_days(
        self, ctx: Context, calendar_id: CalendarId, start: date, end: date
    ) -> list[CalendarDay]:
        """The stored days of a calendar."""

    @abstractmethod
    async def put_calendar_days(
        self, ctx: Context, calendar_id: CalendarId, days: Sequence[CalendarDay]
    ) -> int:
        """Store days of a calendar, replacing those on the same dates."""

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
        self, ctx: Context, campaign_id: CampaignId, draft_ids: Sequence[UUID]
    ) -> None:
        """The campaign's drafts, in order."""
