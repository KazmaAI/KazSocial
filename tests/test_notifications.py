"""Notifications: quiet hours, digests, once per member and event."""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.channels.notifications import (
    DigestCadence, NotificationMessage, NotificationPreferences, NotificationState, NotifyMedium,
    QuietHours, Urgency,
)
from kazsocial.modules.channels.services.notifications import NotificationService

run = asyncio.run
CTX = Context(tenant_id=uuid4(), actor=Actor(ActorKind.MEMBER, uuid4()), trace_id="t")
CHAT = frozenset({NotifyMedium.CHAT})
NIGHT = NotificationPreferences(quiet_hours=QuietHours(time(0, 0), time(23, 59), "UTC"))


class _Store:
    def __init__(self, preferences=NotificationPreferences()):
        self.preferences, self.rows, self.states = preferences, {}, []

    async def get_preferences(self, ctx, member_id):
        return self.preferences

    async def create(self, ctx, notification):
        key = (notification.member_id, notification.message.data["dedupe_key"])
        return self.rows.setdefault(key, notification)

    async def set_state(self, ctx, notification_id, state):
        self.states.append(state)

    async def hold(self, ctx, notification_id, until):
        self.states.append(NotificationState.HELD)


class _Chat:
    def __init__(self):
        self.sent = []

    async def send_to_member(self, ctx, member_id, message, *, once=None):
        self.sent.append((member_id, once, message.text))
        return EffectResult(Outcome.DONE, uuid4())


def _message(**extra) -> NotificationMessage:
    return NotificationMessage("title", "body", event_type="x", data={"event_id": "e1"}, **extra)


def _notify(store, message=None):
    chat = _Chat()
    service = NotificationService(store, {}, chat)
    member = uuid4()
    run(service.notify(CTX, member, message or _message(), CHAT))
    return service, chat, member


def test_sent_once_for_one_member_and_event() -> None:
    store = _Store()
    service, chat, member = _notify(store)
    assert store.states == [NotificationState.SENT] and len(chat.sent) == 1
    first = chat.sent[0][1]
    store.rows = {key: SimpleNamespace(**{"id": uuid4(), "state": NotificationState.SENT})
                  for key in store.rows}
    run(service.notify(CTX, member, _message(), CHAT))
    assert len(chat.sent) == 1 and first is not None


def test_quiet_hours_hold_all_but_critical() -> None:
    store = _Store(NIGHT)
    _, chat, _ = _notify(store)
    assert store.states == [NotificationState.HELD] and chat.sent == []
    urgent = _Store(NIGHT)
    _, chat, _ = _notify(urgent, _message(urgency=Urgency.CRITICAL))
    assert urgent.states == [NotificationState.SENT] and len(chat.sent) == 1


def test_a_digest_member_gets_nothing_at_once() -> None:
    store = _Store(NotificationPreferences(digest=DigestCadence.DAILY))
    _, chat, _ = _notify(store)
    assert store.states == [NotificationState.IN_DIGEST] and chat.sent == []


def test_a_zone_that_cannot_be_read_holds() -> None:
    bad = NotificationPreferences(quiet_hours=QuietHours(time(1), time(2), "Nowhere/None"))
    service = NotificationService(_Store(bad), {}, _Chat())
    assert run(service.in_quiet_hours(CTX, uuid4(), datetime.now(timezone.utc))) is True


def test_another_members_preferences_and_inbox_are_refused() -> None:
    service = NotificationService(_Store(), {}, _Chat())
    with pytest.raises(PolicyRefused):
        run(service.set_preferences(CTX, uuid4(), NotificationPreferences()))
    with pytest.raises(PolicyRefused):
        run(service.mark_read(CTX, uuid4(), ()))
