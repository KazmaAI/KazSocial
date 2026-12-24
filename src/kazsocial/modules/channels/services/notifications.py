"""Notifications: from an event to the right people, by the right medium, at the right time."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.channels.notifications import (
    DigestCadence,
    Notification,
    NotificationId,
    NotificationMessage,
    NotificationPreferences,
    NotificationStore,
    NotifierPort,
    NotifyMedium,
    PushSubscription,
)
from kazsocial.modules.channels.services.service import ChannelService


class NotificationService:
    """Turns events into notifications and delivers them."""

    def __init__(
        self,
        store: NotificationStore,
        notifiers: Mapping[NotifyMedium, NotifierPort],
        channels: ChannelService,
    ) -> None:
        self.store = store
        self.notifiers = notifiers
        self.channels = channels

    async def on_event(self, ctx: Context, event_type: str, payload: Mapping[str, object]) -> int:
        """Match an event against the rules and notify whom they name; return how many were notified."""
        not_wired("notify.rules")

    async def notify(
        self,
        ctx: Context,
        member_id: MemberId,
        message: NotificationMessage,
        media: frozenset[NotifyMedium] = frozenset(),
    ) -> Notification:
        """Notify one member, by their chosen media unless *media* is given, respecting quiet hours."""
        not_wired("notify.send")

    async def send_digests(self, ctx: Context, cadence: DigestCadence, now: datetime) -> int:
        """Send the daily or weekly digests that are due, in each member's language and time zone."""
        not_wired("notify.digest")

    async def escalate_unread(self, ctx: Context, now: datetime) -> int:
        """Escalate notifications nobody read in time, as their rule says."""
        not_wired("notify.escalation")

    async def in_quiet_hours(self, ctx: Context, member_id: MemberId, at: datetime) -> bool:
        """Whether a member is in their quiet hours at *at*."""
        not_wired("notify.quiet_hours")

    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: NotificationPreferences
    ) -> None:
        """Save what a member wants to hear about, how, and when."""
        not_wired("notify.preferences")

    async def subscribe_push(self, ctx: Context, subscription: PushSubscription) -> PushSubscription:
        """Keep a browser or phone's push subscription."""
        not_wired("notify.push_subscriptions")

    async def inbox(self, ctx: Context, member_id: MemberId, page: PageRequest) -> PageOf[Notification]:
        """The bell's list."""
        not_wired("notify.inbox")

    async def mark_read(self, ctx: Context, member_id: MemberId, ids: tuple[NotificationId, ...]) -> int:
        """Mark notifications read (all when *ids* is empty)."""
        not_wired("notify.inbox")
