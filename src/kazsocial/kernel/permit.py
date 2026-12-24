"""The permit: the governor's leave for one outward action on a network.

Only the ``governor`` module creates a production permit
(``tests/test_kernel_gates.py`` checks this). The module check's private
factory in ``kazsocial.testing.permits`` is the only other constructor, and a
module that imports it fails the gate. No public function outside the
governor returns a new permit. The effect journal refuses to begin an action
on a network without a permit, so the stop-all switch and every other check
cannot be skipped by a module that forgets to ask (docs/08-modules.md,
"How modules talk").
A permit lives for seconds. Deliveries to staff, such as notifications,
approval cards and outgoing webhooks, need no permit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from kazsocial.kernel.ids import TenantId

#: The longest a permit may last.
MAX_LIFETIME: Final = timedelta(seconds=30)


@dataclass(frozen=True, slots=True)
class Permit:
    """Leave for one action, by one organisation, on one account of one network."""

    id: UUID
    tenant_id: TenantId
    #: A registered action kind, such as ``conversations.reply``.
    action: str
    #: A registered network id, such as ``x.network``. A bare ``x`` is not an id.
    network: str
    #: The connected account, as the network module names it.
    account: str
    #: The governor's decision behind it.
    decision_id: UUID
    issued_at: datetime
    expires_at: datetime
    #: The interaction, draft, version and text this leave is for. Empty when the action has no draft.
    interaction_id: str = ""
    draft_id: str = ""
    draft_version: int = 0
    content_digest: str = ""

    def __post_init__(self) -> None:
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("A permit's times must carry a time zone.")
        if self.expires_at <= self.issued_at:
            raise ValueError("A permit must expire after it is issued.")
        if self.expires_at - self.issued_at > MAX_LIFETIME:
            raise ValueError(f"A permit may last at most {MAX_LIFETIME.total_seconds():.0f} seconds.")
        for name in ("action", "network", "account"):
            if not getattr(self, name).strip():
                raise ValueError(f"A permit needs its {name}.")

    def allows(self, tenant_id: TenantId, action: str, network: str, account: str, at: datetime) -> bool:
        """Whether this permit covers *action* on *account* of *network* for *tenant_id* at *at*."""
        return (self.tenant_id == tenant_id and self.action == action and self.network == network
                and self.account == account and self.issued_at <= at < self.expires_at)
