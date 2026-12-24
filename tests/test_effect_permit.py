"""Staff deliveries use the effect journal and do not need a permit."""

from __future__ import annotations

from kazsocial.modules.effects.permit import needs_permit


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


def _ctx(tenant):
    from types import SimpleNamespace

    return SimpleNamespace(tenant_id=tenant)


def _permit(tenant, account, **changes):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from kazsocial.kernel.permit import Permit

    now = datetime.now(timezone.utc)
    fields = dict(
        id=uuid4(), tenant_id=tenant, action="conversations.reply", network="x.network",
        account=str(account), decision_id=uuid4(), issued_at=now,
        expires_at=now + timedelta(seconds=20),
    )
    fields.update(changes)
    return Permit(**fields)


def test_a_permit_binds_every_field_the_intent_carries() -> None:
    """Repair 5: fields, not the shape of the idempotency key, and no empty digest.

    Every intent here has a key in another shape, which the old check skipped.
    """
    from uuid import uuid4

    from kazsocial.modules.effects.ports import EffectIntent
    from kazsocial.modules.effects.services.service import _bound_permit

    tenant, account, interaction, draft = uuid4(), uuid4(), uuid4(), uuid4()
    intent = EffectIntent(
        kind="conversations.reply", target=str(account), idempotency_key="retry",
        request_digest="digest", network="x.network", interaction_id=interaction,
        draft_id=draft, draft_version=1,
    )
    ctx = _ctx(tenant)
    bound = dict(
        content_digest="digest", interaction_id=str(interaction),
        draft_id=str(draft), draft_version=1,
    )
    assert _bound_permit(ctx, intent, _permit(tenant, account, **bound))
    assert not _bound_permit(ctx, intent, _permit(tenant, account, **{**bound, "draft_version": 2}))
    assert not _bound_permit(ctx, intent, _permit(tenant, account, **{**bound, "draft_id": str(uuid4())}))
    assert not _bound_permit(
        ctx, intent, _permit(tenant, account, **{**bound, "interaction_id": str(uuid4())}),
    )
    assert not _bound_permit(ctx, intent, _permit(tenant, account, **{**bound, "content_digest": ""}))
    assert not _bound_permit(ctx, intent, _permit(tenant, account, **{**bound, "network": "y.network"}))
    assert not _bound_permit(
        ctx, intent, _permit(tenant, account, **{k: v for k, v in bound.items() if k != "draft_id"}),
    )
    assert not _bound_permit(ctx, intent, _permit(uuid4(), account, **bound))
