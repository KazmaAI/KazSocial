"""Notifications: from an event to the right people, by the right medium, at the right time.

Every notice is stored once for each member and event, and shows in the bell.
Anything that leaves goes through the effect journal; chat goes through the
channel service and its outbox. Nothing here retries an unknown outcome.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError,
    KillSwitchEngaged,
    NotWired,
    PolicyRefused,
    RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.channels.notifications import (
    DigestCadence,
    Notification,
    NotificationId,
    NotificationMessage,
    NotificationPreferences,
    NotificationRule,
    NotificationState,
    NotificationStore,
    NotifierPort,
    NotifyMedium,
    PushSubscription,
    Recipient,
    RecipientKind,
    RecipientRef,
    Urgency,
)
from kazsocial.modules.channels.ports import OutgoingMessage
from kazsocial.modules.channels.services.service import ChannelService
from kazsocial.modules.effects.ports import EffectIntent


logger = logging.getLogger(__name__)

_PUSH = (NotifyMedium.WEB_PUSH, NotifyMedium.MOBILE_PUSH)
_RANK = {Urgency.LOW: 0, Urgency.NORMAL: 1, Urgency.HIGH: 2, Urgency.CRITICAL: 3}
#: How long a stopped send waits before it is looked at again.
_STOPPED = timedelta(minutes=5)
_DIGEST_LINES = 30


def _line(message: NotificationMessage) -> str:
    return message.event_type if message.data.get("request_id") else message.title


def _default(event_type: str, kind: RecipientKind, ref: str = "") -> NotificationRule:
    return NotificationRule(
        id=None, name=event_type, event_types=frozenset({event_type}),  # type: ignore[arg-type]
        recipients=(RecipientRef(kind, ref),),
        media=frozenset({NotifyMedium.IN_APP, NotifyMedium.CHAT}), urgency=Urgency.HIGH,
    )


#: Who is told when the organisation has saved no rule of its own for the event.
_WITHOUT_A_RULE = {
    rule.name: rule for rule in (
        _default("approvals.requested", RecipientKind.APPROVERS),
        _default("governor.escalation_raised", RecipientKind.PERMISSION, "escalation.view"),
        _default("governor.crisis_changed", RecipientKind.PERMISSION, "escalation.view"),
    )
}
_WORDS = {
    "approvals.requested": {
        "title_en": "A reply is waiting for approval", "title_ar": "رد ينتظر الموافقة"},
    "governor.escalation_raised": {
        "title_en": "A case needs a person", "title_ar": "حالة تحتاج إلى شخص"},
    "governor.crisis_changed": {
        "title_en": "The crisis level changed", "title_ar": "تغيّر مستوى الأزمة"},
}


class NotificationService:
    """Turns events into notifications and delivers them."""

    def __init__(
        self,
        store: NotificationStore,
        notifiers: Mapping[NotifyMedium, NotifierPort],
        channels: ChannelService,
        effects: object | None = None,
    ) -> None:
        self.store = store
        self.notifiers = notifiers
        self.channels = channels
        self.effects = effects

    async def on_event(self, ctx: Context, event_type: str, payload: Mapping[str, object]) -> int:
        """Match an event against the rules and notify whom they name; return how many were notified.

        ``payload`` needs ``event_id``. A member named by several rules is told once.
        """
        event_id = str(payload.get("event_id") or "")
        if not event_id:
            raise ConfigError("The event has no id. الحدث بلا معرّف.")
        workspace_id, account_id, request_id = (
            _uuid(payload.get(name)) for name in ("workspace_id", "account_id", "request_id")
        )
        told: dict[MemberId, list] = {}
        rules = await self.store.rules_for(
            ctx, event_type, workspace_id=workspace_id, account_id=account_id,
        )
        # With no rule of the organisation's own, what waits for a person is still told.
        if not rules and event_type in _WITHOUT_A_RULE:
            rules = (_WITHOUT_A_RULE[event_type],)
        for rule in rules:
            if not rule.enabled:
                continue
            for ref in rule.recipients:
                for member in await self.store.recipients(
                    ctx, ref, request_id=request_id, workspace_id=rule.workspace_id or workspace_id,
                    account_id=rule.account_id or account_id,
                ):
                    held = told.setdefault(member, [rule.id, set(), rule.urgency, rule.digest])
                    held[1] |= rule.media
                    if _RANK[rule.urgency] > _RANK[held[2]]:
                        held[2] = rule.urgency
                    if rule.digest is DigestCadence.NONE:  # the sooner one wins
                        held[3] = rule.digest
        # The member whose own send this was is told, whatever the rules say.
        writer = _uuid(payload.get("writer_id"))
        if writer is not None:
            told.setdefault(MemberId(writer), [None, set(), Urgency.NORMAL, DigestCadence.NONE])
            payload = {
                "title_en": "A post or reply was not sent", "title_ar": "لم يُرسل منشور أو رد",
                "body_en": payload.get("reason_en"), "body_ar": payload.get("reason_ar"),
                **payload,
            }
        fixed = _WORDS.get(event_type, {})
        payload = {**fixed, **{key: value for key, value in payload.items() if value}}
        title = str(payload.get("title_en") or event_type)
        data = {
            "event_id": event_id,
            **({} if request_id is None else {"request_id": str(request_id)}),
            **{key: str(payload[key]) for key in ("title_ar", "body_ar") if payload.get(key)},
        }
        count = 0
        for member, (rule_id, media, urgency, digest) in told.items():
            message = NotificationMessage(
                title=title, body=str(payload.get("body_en") or ""), urgency=urgency,
                event_type=event_type, data={**data, "digest": str(digest)},
            )
            _, new = await self._notify(ctx, member, message, frozenset(media), rule_id)
            count += new
        return count

    async def notify(
        self,
        ctx: Context,
        member_id: MemberId,
        message: NotificationMessage,
        media: frozenset[NotifyMedium] = frozenset(),
    ) -> Notification:
        """Notify one member, by their chosen media unless *media* is given, respecting quiet hours."""
        return (await self._notify(ctx, member_id, message, media, None))[0]

    async def _notify(self, ctx, member_id, message, media, rule_id):
        """The stored notice, and whether this call stored it."""
        preferences = await self.store.get_preferences(ctx, member_id)
        critical = message.urgency is Urgency.CRITICAL
        chosen = preferences.media_by_event.get(message.event_type, media) or frozenset()
        if message.event_type in preferences.muted_events and not critical:
            chosen = frozenset()  # the bell only
        notice_id = NotificationId(new_id())
        data = dict(message.data)
        data["dedupe_key"] = data.get("dedupe_key") or data.get("event_id") or str(notice_id)
        data["media"] = ",".join(sorted(str(item) for item in chosen))
        if data.get("digest", "none") == "none":
            data["digest"] = str(preferences.digest)
        stored = await self.store.create(ctx, Notification(
            notice_id, member_id, replace(message, data=data), NotificationState.PENDING,
            datetime.now(timezone.utc), rule_id,
        ))
        new = stored.id == notice_id
        # A repeat of one already dealt with sends nothing.
        if stored.state is not NotificationState.PENDING:
            return stored, new
        return await self._deliver(ctx, stored, preferences, datetime.now(timezone.utc)), new

    async def _deliver(self, ctx, notice, preferences, now) -> Notification:
        media = _media(notice)
        critical = notice.message.urgency is Urgency.CRITICAL
        if not media:
            return await self._state(ctx, notice, NotificationState.SENT)
        digest = DigestCadence(notice.message.data.get("digest", "none"))
        if digest is not DigestCadence.NONE and not critical:
            return await self._state(ctx, notice, NotificationState.IN_DIGEST)
        quiet = preferences.quiet_hours
        if quiet is not None and not (critical and quiet.allow_critical) and _quiet(quiet, now):
            await self.store.hold(ctx, notice.id, _quiet_end(quiet, now))
            return replace(notice, state=NotificationState.HELD)
        try:
            outcomes = [
                await self._send(ctx, notice.member_id, medium, notice.message, notice.id)
                for medium in media
            ]
        except KillSwitchEngaged:
            await self.store.hold(ctx, notice.id, now + _STOPPED)
            return replace(notice, state=NotificationState.HELD)
        if Outcome.DONE in outcomes:
            return await self._state(ctx, notice, NotificationState.SENT)
        if Outcome.UNKNOWN in outcomes:
            return notice  # may have arrived: left as it is, never sent again
        return await self._state(ctx, notice, NotificationState.FAILED)

    async def _state(self, ctx, notice, state) -> Notification:
        await self.store.set_state(ctx, notice.id, state)
        return replace(notice, state=state)

    async def _send(self, ctx, member_id, medium, message, once: UUID) -> Outcome:
        """One medium. A medium with no way to reach the member is refused."""
        if medium is NotifyMedium.CHAT:
            request_id = _uuid(message.data.get("request_id"))
            about = {} if request_id is None else {"request_id": request_id}
            try:
                result = await self.channels.send_to_member(
                    ctx, member_id,
                    OutgoingMessage(text=_text(message), locale=message.locale),
                    once=uuid5(NAMESPACE_URL, f"notify:{once}:chat"), **about,
                )
            except PolicyRefused:
                return Outcome.REFUSED
            return result.outcome
        notifier = self.notifiers.get(medium)
        if notifier is None or self.effects is None or medium not in _PUSH:
            return Outcome.REFUSED
        outcomes = []
        for item in await self.store.subscriptions_of(ctx, member_id):
            if item.medium is medium:
                outcomes.append(await self._push(ctx, notifier, item, message, once))
        for outcome in (Outcome.DONE, Outcome.UNKNOWN):
            if outcome in outcomes:
                return outcome
        return Outcome.REFUSED

    async def _push(self, ctx, notifier, subscription, message, once: UUID) -> Outcome:
        key = f"notify:{once}:{subscription.id}"

        async def act(record):
            try:
                sent = await notifier.send(ctx, Recipient(
                    subscription.medium, subscription.endpoint, subscription.member_id,
                ), message)
            except NotWired as exc:
                raise RefusedBeforeEffect(
                    "This medium is not available. هذه الوسيلة غير متاحة.", reason="not_wired",
                ) from exc
            return EffectResult(Outcome.DONE, record.id, sent)

        result = await self.effects.perform(ctx, EffectIntent(
            kind="notify.send", target=str(subscription.id), idempotency_key=key,
            request_digest=hashlib.sha256(key.encode()).hexdigest(), summary="A notification.",
        ), act, autonomous=True, retry_refused=True)
        return result.outcome

    async def _release_held(self, ctx: Context, now: datetime) -> int:
        count = 0
        for notice in await self.store.held_due(ctx, now):
            preferences = await self.store.get_preferences(ctx, notice.member_id)
            count += (await self._deliver(ctx, notice, preferences, now)).state is NotificationState.SENT
        return count

    async def send_digests(self, ctx: Context, cadence: DigestCadence, now: datetime) -> int:
        """Send what quiet hours held and is due, then the digests of this cadence.

        Call it once an hour. A daily digest goes in the member's digest hour, a
        weekly one on Monday in that hour. The zone is that of their quiet
        hours, else UTC. Returns how many members got a digest.
        """
        await self._release_held(ctx, now)
        count = 0
        for member in await self.store.digest_members(ctx, cadence):
            preferences = await self.store.get_preferences(ctx, member)
            quiet = preferences.quiet_hours
            if not _due(preferences, cadence, now) or (quiet is not None and _quiet(quiet, now)):
                continue
            items = await self.store.pending_digest(ctx, member, cadence)
            if not items:
                continue
            # A digest names no one request, so it quotes nothing that may have to go.
            lines = [f"• {_line(item.message)}" for item in items[:_DIGEST_LINES]]
            if len(items) > _DIGEST_LINES:
                lines.append(f"+{len(items) - _DIGEST_LINES}")
            once = uuid5(NAMESPACE_URL, ",".join(sorted(str(item.id) for item in items)))
            message = NotificationMessage(
                title="Your notifications — إشعاراتك", body="\n".join(lines),
            )
            media = sorted({medium for item in items for medium in _media(item)})
            try:
                outcomes = [await self._send(ctx, member, m, message, once) for m in media]
            except KillSwitchEngaged:
                break  # they wait in the digest
            if Outcome.DONE not in outcomes:
                continue
            for item in items:
                await self.store.set_state(ctx, item.id, NotificationState.SENT)
            count += 1
        return count

    async def escalate_unread(self, ctx: Context, now: datetime) -> int:
        """Escalate notifications nobody read in time, as their rule says. Once each."""
        await self._release_held(ctx, now)
        count = 0
        for rule in await self.store.list_rules(ctx):
            if not rule.enabled or rule.escalate_after_minutes <= 0:
                continue
            for notice in await self.store.unread_older_than(ctx, rule.escalate_after_minutes):
                if notice.rule_id != rule.id or "escalated_from" in notice.message.data:
                    continue
                message = replace(notice.message, urgency=Urgency.HIGH, data={
                    **notice.message.data, "dedupe_key": f"escalate:{notice.id}",
                    "escalated_from": str(notice.id), "digest": "none",
                })
                for ref in rule.escalate_to:
                    for member in await self.store.recipients(
                        ctx, ref, request_id=_uuid(notice.message.data.get("request_id")),
                        workspace_id=rule.workspace_id, account_id=rule.account_id,
                    ):
                        _, new = await self._notify(ctx, member, message, rule.media, rule.id)
                        count += new
        return count

    async def tell_approval(self, ctx: Context, rows) -> None:
        """Tell the people a chain move or a closure names, once each.

        The words are the reason, in the member's language. They are not the
        request's message. Chat cards are the desk's; this is the bell.
        """
        for row in rows:
            member = row.get("member_id")
            if member is None:
                continue
            kind = str(row.get("kind") or "")
            locale = Locale.AR if row.get("locale") == "ar" else Locale.EN
            if kind == "ask":
                title_en, title_ar = "A request is waiting for you", "طلب ينتظرك"
                body_en, body_ar = title_en, title_ar
                event = "approvals.requested"
                dedupe = f"approval-ask:{row['request_id']}:{row['step_index']}:{member}"
            else:
                title_en, title_ar = "A request was not approved", "لم يُعتمد طلب"
                body_en = str(row.get("reason_en") or "")
                body_ar = str(row.get("reason_ar") or "")
                event = "approvals.expired" if kind == "expired" else "approvals.decided"
                dedupe = f"approval-closed:{row['request_id']}:{kind}"
            title = title_ar if locale is Locale.AR else title_en
            body = body_ar if locale is Locale.AR else body_en
            await self.notify(ctx, MemberId(member), NotificationMessage(
                title=title, body=body, locale=locale, event_type=event,
                data={
                    "title_en": title_en, "title_ar": title_ar,
                    "body_en": body_en, "body_ar": body_ar,
                    "dedupe_key": dedupe, "request_id": str(row["request_id"]),
                },
            ))

    async def in_quiet_hours(self, ctx: Context, member_id: MemberId, at: datetime) -> bool:
        """Whether a member is in their quiet hours at *at*."""
        quiet = (await self.store.get_preferences(ctx, member_id)).quiet_hours
        return quiet is not None and _quiet(quiet, at)

    async def set_preferences(
        self, ctx: Context, member_id: MemberId, preferences: NotificationPreferences
    ) -> None:
        """Save what a member wants to hear about, how, and when."""
        _require_own(ctx, member_id)
        quiet = preferences.quiet_hours
        if not 0 <= preferences.digest_hour <= 23 or (
            quiet is not None and _zone(quiet.time_zone) is None
        ):
            raise PolicyRefused(
                "The digest hour or the time zone is not valid. "
                "ساعة الملخص أو المنطقة الزمنية غير صالحة.",
                policy_id="notify.preferences",
            )
        await self.store.set_preferences(ctx, member_id, preferences)

    async def subscribe_push(self, ctx: Context, subscription: PushSubscription) -> PushSubscription:
        """Keep a browser or phone's push subscription."""
        _require_own(ctx, subscription.member_id)
        if subscription.medium not in _PUSH or not subscription.endpoint:
            raise PolicyRefused(
                "That is not a push subscription. هذا ليس اشتراك تنبيهات.",
                policy_id="notify.subscriptions",
            )
        return await self.store.save_subscription(ctx, subscription)

    async def inbox(self, ctx: Context, member_id: MemberId, page: PageRequest) -> PageOf[Notification]:
        """The bell's list."""
        _require_own(ctx, member_id)
        return await self.store.list_for_member(ctx, member_id, page)

    async def mark_read(self, ctx: Context, member_id: MemberId, ids: tuple[NotificationId, ...]) -> int:
        """Mark notifications read (all when *ids* is empty)."""
        _require_own(ctx, member_id)
        return await self.store.mark_read(ctx, member_id, ids)


def _require_own(ctx: Context, member_id) -> None:
    if ctx.actor.kind is not ActorKind.MEMBER or str(ctx.actor.id) != str(member_id):
        raise PolicyRefused(
            "Only the member may do this. لا يقوم بهذا إلا العضو نفسه.",
            policy_id="notify.own",
        )


def _uuid(value) -> UUID | None:
    return None if not value else UUID(str(value))


def _media(notice: Notification) -> tuple[NotifyMedium, ...]:
    """The media that leave: the bell is the stored row itself."""
    names = str(notice.message.data.get("media", "")).split(",")
    return tuple(NotifyMedium(n) for n in names if n and n != NotifyMedium.IN_APP)


def _text(message: NotificationMessage) -> str:
    return "\n".join(part for part in (message.title, message.body, message.link) if part)


def _zone(name: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(name)
    except Exception:
        logger.warning("A time zone could not be read.")
        return None


def _quiet(quiet, at: datetime) -> bool:
    """A zone that cannot be read holds: better late than in the night."""
    zone = _zone(quiet.time_zone)
    if zone is None:
        return True
    local = at.astimezone(zone)
    now, day = local.time(), local.isoweekday()
    if quiet.start <= quiet.end:
        return day in quiet.days and quiet.start <= now < quiet.end
    if now >= quiet.start:
        return day in quiet.days
    return now < quiet.end and (day - 2) % 7 + 1 in quiet.days  # began yesterday


def _quiet_end(quiet, at: datetime) -> datetime:
    zone = _zone(quiet.time_zone)
    if zone is None:
        return at + timedelta(hours=1)
    local = at.astimezone(zone)
    end = local.replace(
        hour=quiet.end.hour, minute=quiet.end.minute, second=0, microsecond=0,
    )
    return end if end > local else end + timedelta(days=1)


def _due(preferences: NotificationPreferences, cadence: DigestCadence, now: datetime) -> bool:
    if cadence is DigestCadence.HOURLY:
        return True
    quiet = preferences.quiet_hours
    local = now.astimezone((quiet and _zone(quiet.time_zone)) or timezone.utc)
    if local.hour != preferences.digest_hour:
        return False
    return cadence is DigestCadence.DAILY or local.isoweekday() == 1
