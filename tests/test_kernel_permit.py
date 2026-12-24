"""The permit: the governor's leave for one outward action on a network."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.permit import Permit

T0 = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
TENANT = TenantId(UUID("01900000-0000-7000-8000-000000000001"))
OTHER = TenantId(UUID("01900000-0000-7000-8000-000000000002"))


def _permit(**changes: object) -> Permit:
    values: dict[str, object] = dict(
        id=UUID("01900000-0000-7000-8000-0000000000aa"), tenant_id=TENANT, action="conversations.reply",
        network="x.network", account="acct-1",
        decision_id=UUID("01900000-0000-7000-8000-0000000000bb"),
        issued_at=T0, expires_at=T0 + timedelta(seconds=10))
    values.update(changes)
    return Permit(**values)  # type: ignore[arg-type]


def test_a_permit_allows_exactly_its_action_while_it_lasts() -> None:
    p = _permit()
    assert p.allows(TENANT, "conversations.reply", "x.network", "acct-1", T0 + timedelta(seconds=5))
    assert not p.allows(TENANT, "conversations.reply", "x.network", "acct-1", T0 + timedelta(seconds=10))
    assert not p.allows(TENANT, "conversations.reply", "x.network", "acct-1", T0 - timedelta(seconds=1))
    assert not p.allows(OTHER, "conversations.reply", "x.network", "acct-1", T0)
    assert not p.allows(TENANT, "conversations.send_private", "x.network", "acct-1", T0)
    assert not p.allows(TENANT, "conversations.reply", "instagram.network", "acct-1", T0)
    assert not p.allows(TENANT, "conversations.reply", "x.network", "acct-2", T0)


@pytest.mark.parametrize("changes", [
    {"issued_at": datetime(2026, 12, 11, 9, 0)},
    {"expires_at": T0},
    {"expires_at": T0 - timedelta(seconds=1)},
    {"expires_at": T0 + timedelta(seconds=31)},
    {"action": ""},
    {"network": " "},
    {"account": ""},
])
def test_a_permit_that_could_be_misused_cannot_exist(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        _permit(**changes)
