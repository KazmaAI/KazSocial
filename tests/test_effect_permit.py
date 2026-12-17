"""Staff deliveries use the effect journal and do not need a permit."""

from __future__ import annotations

from kazmax.modules.effects.permit import needs_permit


def test_network_actions_need_a_permit_and_staff_deliveries_do_not() -> None:
    assert needs_permit("x.post")
    assert needs_permit("x.reply")
    assert needs_permit("instagram.reply")
    assert needs_permit("whatsapp.send")
    assert needs_permit("messenger.send")
    assert not needs_permit("channel.card")
    assert not needs_permit("channel.message")
    assert not needs_permit("notify.alert")
    assert not needs_permit("notification.alert")
    assert not needs_permit("webhook.deliver")
