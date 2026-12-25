"""Notifications: telling the right people about events, by the right medium, at the right time.

Rules (``notification_rules``) say which event types notify whom, by which
medium, how urgently, and whether they are gathered into a digest. Every
notification is kept (``notifications``) so the web app's bell can show it
and a digest can gather it. Chat, email and SMS go out through the channels
area; :class:`NotifierPort` covers the media that are not chat apps (web push,
mobile push, signed webhooks, voice calls, on-call tools).

A member's quiet hours hold everything but what is marked critical.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, time
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Port, tenantless

NotificationRuleId = NewType("NotificationRuleId", UUID)
NotificationId = NewType("NotificationId", UUID)
PushSubscriptionId = NewType("PushSubscriptionId", UUID)


class NotifyMedium(StrEnum):
    """How a notification reaches a person; each is its own option."""

    IN_APP = "in_app"  # the bell in the web app
    CHAT = "chat"  # the member's linked chat app
    EMAIL = "email"
    SMS = "sms"
    WEB_PUSH = "web_push"
    MOBILE_PUSH = "mobile_push"
    WEBHOOK = "webhook"
    VOICE_CALL = "voice_call"
    ON_CALL = "on_call"  # an on-call tool, for a crisis on an account


class Urgency(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"  # passes quiet hours


class DigestCadence(StrEnum):
    NONE = "none"  # send each one at once
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"


class NotificationState(StrEnum):
    PENDING = "pending"
    HELD = "held"  # waiting for quiet hours to end
    IN_DIGEST = "in_digest"
    SENT = "sent"
    FAILED = "failed"
    READ = "read"


class RecipientKind(StrEnum):
    MEMBER = "member"
    ROLE = "role"
    APPROVERS = "approvers"  # whoever may decide the request the event is about
    ACCOUNT_OWNERS = "account_owners"
    PERMISSION = "permission"  # whoever holds this permission, such as escalation.view
    WEBHOOK = "webhook"


@dataclass(frozen=True, slots=True)
class RecipientRef:
    kind: RecipientKind
    ref: str = ""


@dataclass(frozen=True, slots=True)
class NotificationRule:
    id: NotificationRuleId
    name: str
    event_types: frozenset[str]  # from the event catalogue, e.g. "approval.requested"
    recipients: tuple[RecipientRef, ...]
    media: frozenset[NotifyMedium]
    urgency: Urgency = Urgency.NORMAL
    digest: DigestCadence = DigestCadence.NONE
    workspace_id: WorkspaceId | None = None
    account_id: UUID | None = None
    #: Escalate to *escalate_to* when nobody has read it within this many minutes (0: never).
    escalate_after_minutes: int = 0
    escalate_to: tuple[RecipientRef, ...] = ()
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class NotificationMessage:
    """What a person reads; written in their language by the service."""

    title: str
    body: str
    locale: Locale = Locale.EN
    link: str = ""
    urgency: Urgency = Urgency.NORMAL
    event_type: str = ""
    data: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Notification:
    id: NotificationId
    member_id: MemberId
    message: NotificationMessage
    state: NotificationState
    created_at: datetime
    rule_id: NotificationRuleId | None = None
    read_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Recipient:
    """One delivery target: a member at an address of one medium."""

    medium: NotifyMedium
    address: str  # a push endpoint, a device token, a URL, a phone number
    member_id: MemberId | None = None
    secret_ref: str = ""


@dataclass(frozen=True, slots=True)
class QuietHours:
    start: time
    end: time
    time_zone: str
    #: ISO weekdays it applies on (1 Monday ... 7 Sunday).
    days: frozenset[int] = frozenset(range(1, 8))
    allow_critical: bool = True


@dataclass(frozen=True, slots=True)
class PushSubscription:
    id: PushSubscriptionId
    member_id: MemberId
    medium: NotifyMedium
    endpoint: str
    key_refs: Mapping[str, str] = field(default_factory=dict)
    device_label: str = ""
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class NotificationPreferences:
    """What a member chose: per event type, which media; digest; quiet hours."""

    media_by_event: Mapping[str, frozenset[NotifyMedium]] = field(default_factory=dict)
    muted_events: frozenset[str] = frozenset()
    digest: DigestCadence = DigestCadence.NONE
    digest_hour: int = 8
    quiet_hours: QuietHours | None = None


@dataclass(frozen=True, slots=True)
class DeliveryStatus:
    external_id: str
    delivered: bool
    detail: str = ""


class NotifierPort(Port):
    """One delivery medium that is not a chat app."""

    @abstractmethod
    async def send(self, ctx: Context, recipient: Recipient, message: NotificationMessage) -> str:
        """Deliver one notification; return the medium's id for it. Raises ``UnknownOutcome`` when unsure."""

    @abstractmethod
    async def send_batch(
        self, ctx: Context, recipients: tuple[Recipient, ...], message: NotificationMessage
    ) -> tuple[str, ...]:
        """Deliver the same notification to several recipients."""

    @abstractmethod
    async def validate_recipient(self, ctx: Context, recipient: Recipient) -> tuple[str, ...]:
        """What is wrong with an address or subscription; empty when it is usable."""

    @tenantless
    @abstractmethod
    async def parse_status_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[DeliveryStatus, ...]:
        """Delivery reports pushed by the medium, before the organisation is known."""


class NotificationStore(Port):
    """Rules, notifications, preferences and push subscriptions.

    Tables ``notification_rules`` and ``notifications``.
    """

    @abstractmethod
    async def list_rules(self, ctx: Context) -> tuple[NotificationRule, ...]:
        """Every rule."""

    @abstractmethod
    async def save_rule(self, ctx: Context, rule: NotificationRule) -> NotificationRule:
        """Create or change a rule."""

    @abstractmethod
    async def delete_rule(self, ctx: Context, rule_id: NotificationRuleId) -> None:
        """Delete a rule."""

    @abstractmethod
    async def rules_for(
        self, ctx: Context, event_type: str, *, workspace_id: WorkspaceId | None, account_id: UUID | None
    ) -> tuple[NotificationRule, ...]:
        """The rules an event matches."""

    @abstractmethod
    async def create(self, ctx: Context, notification: Notification) -> Notification:
        """Keep one notification for one member."""

    @abstractmethod
    async def set_state(
        self, ctx: Context, notification_id: NotificationId, state: NotificationState
    ) -> None:
        """Move a notification on (held, in a digest, sent, failed)."""

    @abstractmethod
    async def list_for_member(
        self, ctx: Context, member_id: MemberId, page: PageRequest, unread_only: bool = False
    ) -> PageOf[Notification]:
        """A member's notifications, newest first."""

    @abstractmethod
    async def mark_read(self, ctx: Context, member_id: MemberId, ids: tuple[NotificationId, ...]) -> int:
        """Mark notifications read; an empty tuple marks them all."""

    @abstractmethod
    async def unread_count(self, ctx: Context, member_id: MemberId) -> int:
        """The number on the bell."""

    @abstractmethod
    async def pending_digest(
        self, ctx: Context, member_id: MemberId, cadence: DigestCadence
    ) -> tuple[Notification, ...]:
        """What a member's next digest holds."""

    @abstractmethod
    async def unread_older_than(self, ctx: Context, minutes: int) -> tuple[Notification, ...]:
        """Unread notifications older than *minutes*, for escalation."""

    @abstractmethod
    async def get_preferences(self, ctx: Context, member_id: MemberId) -> NotificationPreferences:
        """A member's notification preferences."""

    @abstractmethod
    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: NotificationPreferences
    ) -> None:
        """Save a member's notification preferences."""

    @abstractmethod
    async def save_subscription(self, ctx: Context, subscription: PushSubscription) -> PushSubscription:
        """Keep a browser or device push subscription."""

    @abstractmethod
    async def remove_subscription(self, ctx: Context, subscription_id: PushSubscriptionId) -> None:
        """Forget a push subscription (also when the push service says it is gone)."""

    @abstractmethod
    async def subscriptions_of(self, ctx: Context, member_id: MemberId) -> tuple[PushSubscription, ...]:
        """A member's push subscriptions."""

    async def recipients(
        self, ctx: Context, ref: RecipientRef, *, request_id, workspace_id, account_id,
    ) -> tuple[MemberId, ...]:
        """The active members one recipient names."""
        self._not_wired()

    async def hold(self, ctx: Context, notification_id: NotificationId, until: datetime) -> None:
        """Keep a notice until *until*."""
        self._not_wired()

    async def held_due(self, ctx: Context, now: datetime) -> tuple[Notification, ...]:
        """Held notices whose time has come."""
        self._not_wired()

    async def digest_members(self, ctx: Context, cadence: DigestCadence) -> tuple[MemberId, ...]:
        """Who has notices waiting for a digest of this cadence."""
        self._not_wired()
