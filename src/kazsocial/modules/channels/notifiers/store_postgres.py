"""Notification rules, the inbox, preferences and push subscriptions, in Postgres."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.notifications import (
    DigestCadence,
    Notification,
    NotificationId,
    NotificationPreferences,
    NotificationRule,
    NotificationRuleId,
    NotificationState,
    NotificationStore,
    PushSubscription,
    PushSubscriptionId,
)


class PostgresNotificationStore(Adapter, NotificationStore):
    """Notification rules, the inbox, preferences and push subscriptions, in Postgres.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "notify.store.postgres"

    async def list_rules(self, ctx: Context) -> tuple[NotificationRule, ...]:
        self._not_wired()

    async def save_rule(self, ctx: Context, rule: NotificationRule) -> NotificationRule:
        self._not_wired()

    async def delete_rule(self, ctx: Context, rule_id: NotificationRuleId) -> None:
        self._not_wired()

    async def rules_for(
        self, ctx: Context, event_type: str, *, workspace_id: WorkspaceId | None, account_id: UUID | None
    ) -> tuple[NotificationRule, ...]:
        self._not_wired()

    async def create(self, ctx: Context, notification: Notification) -> Notification:
        self._not_wired()

    async def set_state(
        self, ctx: Context, notification_id: NotificationId, state: NotificationState
    ) -> None:
        self._not_wired()

    async def list_for_member(
        self, ctx: Context, member_id: MemberId, page: PageRequest, unread_only: bool = False
    ) -> PageOf[Notification]:
        self._not_wired()

    async def mark_read(self, ctx: Context, member_id: MemberId, ids: tuple[NotificationId, ...]) -> int:
        self._not_wired()

    async def unread_count(self, ctx: Context, member_id: MemberId) -> int:
        self._not_wired()

    async def pending_digest(
        self, ctx: Context, member_id: MemberId, cadence: DigestCadence
    ) -> tuple[Notification, ...]:
        self._not_wired()

    async def unread_older_than(self, ctx: Context, minutes: int) -> tuple[Notification, ...]:
        self._not_wired()

    async def get_preferences(self, ctx: Context, member_id: MemberId) -> NotificationPreferences:
        self._not_wired()

    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: NotificationPreferences
    ) -> None:
        self._not_wired()

    async def save_subscription(self, ctx: Context, subscription: PushSubscription) -> PushSubscription:
        self._not_wired()

    async def remove_subscription(self, ctx: Context, subscription_id: PushSubscriptionId) -> None:
        self._not_wired()

    async def subscriptions_of(self, ctx: Context, member_id: MemberId) -> tuple[PushSubscription, ...]:
        self._not_wired()
