"""Notification rules, the inbox, preferences and push subscriptions, in Postgres."""

from __future__ import annotations

import json
from datetime import datetime, time
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.notifications import (
    DigestCadence,
    Notification,
    NotificationId,
    NotificationMessage,
    NotificationPreferences,
    NotificationRule,
    NotificationRuleId,
    NotificationState,
    NotificationStore,
    NotifyMedium,
    PushSubscription,
    PushSubscriptionId,
    QuietHours,
    RecipientKind,
    RecipientRef,
    Urgency,
)


class PostgresNotificationStore(Adapter, NotificationStore):
    """Notification rules, the inbox, preferences and push subscriptions, in Postgres."""

    option_id = "notify.store.postgres"

    def _db(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("Notifications need a database. الإشعارات تحتاج قاعدة بيانات.")
        return database

    async def _rows(self, ctx: Context, sql: str, values: tuple) -> list:
        async def work(session):
            return await session.fetch_all(sql, values)

        return list(await self._db().transaction(ctx, work))

    async def _run(self, ctx: Context, sql: str, values: tuple) -> None:
        async def work(session):
            await session.execute(sql, values)

        await self._db().transaction(ctx, work)

    async def list_rules(self, ctx: Context) -> tuple[NotificationRule, ...]:
        rows = await self._rows(
            ctx, "select * from notification_rules where tenant_id = %s order by created_at, id",
            (ctx.tenant_id,),
        )
        return tuple(_rule(row) for row in rows)

    async def save_rule(self, ctx: Context, rule: NotificationRule) -> NotificationRule:
        rows = await self._rows(
            ctx,
            "insert into notification_rules (id, tenant_id, workspace_id, account_id, name, "
            "event_types, recipients, media, urgency, digest, escalate_after_minutes, "
            "escalate_to, active) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (id) do update set workspace_id = excluded.workspace_id, "
            "account_id = excluded.account_id, name = excluded.name, "
            "event_types = excluded.event_types, recipients = excluded.recipients, "
            "media = excluded.media, urgency = excluded.urgency, digest = excluded.digest, "
            "escalate_after_minutes = excluded.escalate_after_minutes, "
            "escalate_to = excluded.escalate_to, active = excluded.active "
            "where notification_rules.tenant_id = excluded.tenant_id returning *",
            (rule.id, ctx.tenant_id, rule.workspace_id, rule.account_id, rule.name,
             sorted(rule.event_types), _refs(rule.recipients),
             sorted(str(item) for item in rule.media), str(rule.urgency), str(rule.digest),
             rule.escalate_after_minutes, _refs(rule.escalate_to), rule.enabled),
        )
        return _rule(rows[0])

    async def delete_rule(self, ctx: Context, rule_id: NotificationRuleId) -> None:
        await self._run(
            ctx, "delete from notification_rules where tenant_id = %s and id = %s",
            (ctx.tenant_id, rule_id),
        )

    async def rules_for(
        self, ctx: Context, event_type: str, *, workspace_id: WorkspaceId | None, account_id: UUID | None
    ) -> tuple[NotificationRule, ...]:
        rows = await self._rows(
            ctx,
            "select * from notification_rules where tenant_id = %s and active "
            "and %s = any (event_types) and (workspace_id is null or workspace_id = %s) "
            "and (account_id is null or account_id = %s) order by created_at, id",
            (ctx.tenant_id, event_type, workspace_id, account_id),
        )
        return tuple(_rule(row) for row in rows)

    async def recipients(
        self, ctx: Context, ref: RecipientRef, *, request_id, workspace_id, account_id,
    ) -> tuple[MemberId, ...]:
        """The active members one recipient names; a kind with no members here names none."""
        if ref.kind is RecipientKind.MEMBER:
            where, values = "m.id = %s", (UUID(ref.ref),)
        elif ref.kind is RecipientKind.ROLE:
            where = "kazsocial_member_holds_role(m.tenant_id, m.id, %s, %s, %s, null)"
            values = (UUID(ref.ref), workspace_id, account_id)
        elif ref.kind is RecipientKind.PERMISSION:
            where = "kazsocial_member_may(m.tenant_id, m.id, %s, %s, %s)"
            values = (ref.ref, workspace_id, account_id)
        elif ref.kind is RecipientKind.APPROVERS and request_id is not None:
            where = "kazsocial_approval_block(m.tenant_id, m.id, %s) is null"
            values = (request_id,)
        else:
            return ()
        rows = await self._rows(
            ctx,
            "select m.id from kazsocial_member_ids(%s) as m "
            f"where kazsocial_member_active(m.tenant_id, m.id) and {where}",
            (ctx.tenant_id, *values),
        )
        return tuple(MemberId(row["id"]) for row in rows)

    async def create(self, ctx: Context, notification: Notification) -> Notification:
        """Once for each member and ``data["dedupe_key"]``: a repeat returns the first."""
        message = notification.message
        data = dict(message.data)
        key = data.get("dedupe_key") or str(notification.id)
        column = "ar" if message.locale is Locale.AR else "en"
        titles = {"en": data.get("title_en"), "ar": data.get("title_ar")}
        bodies = {"en": data.get("body_en"), "ar": data.get("body_ar")}
        titles[column], bodies[column] = message.title, message.body

        async def work(session):
            await session.execute(
                "insert into notifications (id, tenant_id, rule_id, member_id, event_type, "
                "title_en, title_ar, body_en, body_ar, status, urgency, locale, link, data, "
                "digest, dedupe_key, approval_request_id) values (%s, %s, %s, %s, %s, %s, %s, "
                "%s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "kazsocial_existing_request(%s, cast(%s as uuid))) "
                "on conflict (tenant_id, member_id, dedupe_key) do nothing",
                (notification.id, ctx.tenant_id, notification.rule_id, notification.member_id,
                 message.event_type, titles["en"], titles["ar"], bodies["en"], bodies["ar"],
                 str(notification.state), str(message.urgency), str(message.locale),
                 message.link, json.dumps(data), data.get("digest") or "none", key,
                 ctx.tenant_id, data.get("request_id")),
            )
            return await session.fetch_one(
                "select * from notifications where tenant_id = %s and member_id = %s "
                "and dedupe_key = %s",
                (ctx.tenant_id, notification.member_id, key),
            )

        return _notification(await self._db().transaction(ctx, work))

    async def set_state(
        self, ctx: Context, notification_id: NotificationId, state: NotificationState
    ) -> None:
        """A notice already read stays read."""
        await self._run(
            ctx,
            "update notifications set status = %s, not_before = null, "
            "sent_at = case when %s = 'sent' then now() else sent_at end "
            "where tenant_id = %s and id = %s and status <> 'read'",
            (str(state), str(state), ctx.tenant_id, notification_id),
        )

    async def hold(self, ctx: Context, notification_id: NotificationId, until: datetime) -> None:
        await self._run(
            ctx,
            "update notifications set status = 'held', not_before = %s "
            "where tenant_id = %s and id = %s and status <> 'read'",
            (until, ctx.tenant_id, notification_id),
        )

    async def held_due(self, ctx: Context, now: datetime) -> tuple[Notification, ...]:
        rows = await self._rows(
            ctx,
            "select * from notifications where tenant_id = %s and status = 'held' "
            "and not_before <= %s order by not_before, id limit 200",
            (ctx.tenant_id, now),
        )
        return tuple(_notification(row) for row in rows)

    async def digest_members(self, ctx: Context, cadence: DigestCadence) -> tuple[MemberId, ...]:
        rows = await self._rows(
            ctx,
            "select distinct member_id from notifications where tenant_id = %s "
            "and status = 'in_digest' and digest = %s",
            (ctx.tenant_id, str(cadence)),
        )
        return tuple(MemberId(row["member_id"]) for row in rows)

    async def list_for_member(
        self, ctx: Context, member_id: MemberId, page: PageRequest, unread_only: bool = False
    ) -> PageOf[Notification]:
        values: list = [ctx.tenant_id, member_id]
        more = "and read_at is null " if unread_only else ""
        if page.cursor:
            at, _, last = page.cursor.partition("|")
            more += "and (created_at, id) < (%s, %s) "
            values += [datetime.fromisoformat(at), UUID(last)]
        rows = await self._rows(
            ctx,
            f"select * from notifications where tenant_id = %s and member_id = %s {more}"
            "order by created_at desc, id desc limit %s",
            (*values, page.limit),
        )
        items = tuple(_notification(row) for row in rows)
        cursor = None
        if items and len(items) == page.limit:
            cursor = f"{items[-1].created_at.isoformat()}|{items[-1].id}"
        return PageOf(items, cursor)

    async def mark_read(self, ctx: Context, member_id: MemberId, ids: tuple[NotificationId, ...]) -> int:
        only = "and id = any (%s) " if ids else ""
        rows = await self._rows(
            ctx,
            "update notifications set status = 'read', read_at = now() where tenant_id = %s "
            f"and member_id = %s and read_at is null {only}returning id",
            (ctx.tenant_id, member_id, *((list(ids),) if ids else ())),
        )
        return len(rows)

    async def unread_count(self, ctx: Context, member_id: MemberId) -> int:
        rows = await self._rows(
            ctx,
            "select count(*) as n from notifications where tenant_id = %s "
            "and member_id = %s and read_at is null",
            (ctx.tenant_id, member_id),
        )
        return int(rows[0]["n"])

    async def pending_digest(
        self, ctx: Context, member_id: MemberId, cadence: DigestCadence
    ) -> tuple[Notification, ...]:
        rows = await self._rows(
            ctx,
            "select * from notifications where tenant_id = %s and member_id = %s "
            "and status = 'in_digest' and digest = %s order by created_at, id",
            (ctx.tenant_id, member_id, str(cadence)),
        )
        return tuple(_notification(row) for row in rows)

    async def unread_older_than(self, ctx: Context, minutes: int) -> tuple[Notification, ...]:
        """Only notices a rule made: a rule is what says to escalate."""
        rows = await self._rows(
            ctx,
            "select * from notifications where tenant_id = %s and read_at is null "
            "and rule_id is not null and created_at < now() - make_interval(mins => %s) "
            "order by created_at, id",
            (ctx.tenant_id, minutes),
        )
        return tuple(_notification(row) for row in rows)

    async def get_preferences(self, ctx: Context, member_id: MemberId) -> NotificationPreferences:
        rows = await self._rows(
            ctx,
            "select preferences from notification_preferences "
            "where tenant_id = %s and member_id = %s",
            (ctx.tenant_id, member_id),
        )
        return _preferences(rows[0]["preferences"]) if rows else NotificationPreferences()

    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: NotificationPreferences
    ) -> None:
        quiet = preferences.quiet_hours
        value = {
            "media_by_event": {
                event: sorted(str(m) for m in media)
                for event, media in preferences.media_by_event.items()
            },
            "muted_events": sorted(preferences.muted_events),
            "digest": str(preferences.digest),
            "digest_hour": preferences.digest_hour,
            "quiet_hours": None if quiet is None else {
                "start": quiet.start.isoformat(), "end": quiet.end.isoformat(),
                "time_zone": quiet.time_zone, "days": sorted(quiet.days),
                "allow_critical": quiet.allow_critical,
            },
        }
        await self._run(
            ctx,
            "insert into notification_preferences (id, tenant_id, member_id, preferences) "
            "values (%s, %s, %s, %s) on conflict (tenant_id, member_id) "
            "do update set preferences = excluded.preferences, updated_at = now()",
            (new_id(), ctx.tenant_id, member_id, json.dumps(value)),
        )

    async def save_subscription(self, ctx: Context, subscription: PushSubscription) -> PushSubscription:
        """An endpoint another member holds is not taken over."""
        rows = await self._rows(
            ctx,
            "insert into push_subscriptions (id, tenant_id, member_id, medium, endpoint, "
            "key_refs, device_label) values (%s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, endpoint) do update set key_refs = excluded.key_refs, "
            "device_label = excluded.device_label, medium = excluded.medium, revoked_at = null "
            "where push_subscriptions.member_id = excluded.member_id returning *",
            (subscription.id, ctx.tenant_id, subscription.member_id, str(subscription.medium),
             subscription.endpoint, json.dumps(dict(subscription.key_refs)),
             subscription.device_label),
        )
        if not rows:
            raise PolicyRefused(
                "That address belongs to another member. هذا العنوان لعضو آخر.",
                policy_id="notify.subscriptions",
            )
        return _subscription(rows[0])

    async def remove_subscription(self, ctx: Context, subscription_id: PushSubscriptionId) -> None:
        await self._run(
            ctx,
            "update push_subscriptions set revoked_at = now() where tenant_id = %s and id = %s",
            (ctx.tenant_id, subscription_id),
        )

    async def subscriptions_of(self, ctx: Context, member_id: MemberId) -> tuple[PushSubscription, ...]:
        rows = await self._rows(
            ctx,
            "select * from push_subscriptions where tenant_id = %s and member_id = %s "
            "and revoked_at is null order by created_at, id",
            (ctx.tenant_id, member_id),
        )
        return tuple(_subscription(row) for row in rows)


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def _refs(refs: tuple[RecipientRef, ...]) -> str:
    return json.dumps([[str(item.kind), item.ref] for item in refs])


def _read_refs(value) -> tuple[RecipientRef, ...]:
    return tuple(RecipientRef(RecipientKind(kind), ref) for kind, ref in _json(value) or ())


def _rule(row) -> NotificationRule:
    return NotificationRule(
        id=row["id"], name=str(row["name"]), event_types=frozenset(row["event_types"]),
        recipients=_read_refs(row["recipients"]),
        media=frozenset(NotifyMedium(item) for item in row["media"]),
        urgency=Urgency(row["urgency"]), digest=DigestCadence(row["digest"]),
        workspace_id=row["workspace_id"], account_id=row["account_id"],
        escalate_after_minutes=int(row["escalate_after_minutes"]),
        escalate_to=_read_refs(row["escalate_to"]), enabled=bool(row["active"]),
    )


def _notification(row) -> Notification:
    locale = Locale(str(row["locale"]))
    column = "ar" if locale is Locale.AR else "en"
    return Notification(
        id=row["id"], member_id=row["member_id"],
        message=NotificationMessage(
            title=str(row[f"title_{column}"] or ""), body=str(row[f"body_{column}"] or ""),
            locale=locale, link=str(row["link"]), urgency=Urgency(row["urgency"]),
            event_type=str(row["event_type"]), data=_json(row["data"]) or {},
        ),
        state=NotificationState(row["status"]), created_at=row["created_at"],
        rule_id=row["rule_id"], read_at=row["read_at"],
    )


def _preferences(value) -> NotificationPreferences:
    value = _json(value) or {}
    quiet = value.get("quiet_hours")
    return NotificationPreferences(
        media_by_event={
            event: frozenset(NotifyMedium(m) for m in media)
            for event, media in value.get("media_by_event", {}).items()
        },
        muted_events=frozenset(value.get("muted_events", ())),
        digest=DigestCadence(value.get("digest", "none")),
        digest_hour=int(value.get("digest_hour", 8)),
        quiet_hours=None if quiet is None else QuietHours(
            start=time.fromisoformat(quiet["start"]), end=time.fromisoformat(quiet["end"]),
            time_zone=quiet["time_zone"], days=frozenset(quiet["days"]),
            allow_critical=bool(quiet["allow_critical"]),
        ),
    )


def _subscription(row) -> PushSubscription:
    return PushSubscription(
        id=row["id"], member_id=row["member_id"], medium=NotifyMedium(row["medium"]),
        endpoint=str(row["endpoint"]), key_refs=_json(row["key_refs"]) or {},
        device_label=str(row["device_label"]), created_at=row["created_at"],
    )
