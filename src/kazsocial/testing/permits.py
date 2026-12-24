"""The module check's permit. Private, and not a governor decision.

Production permits are issued by ``GovernorService.permit`` after it loads a
stored allow decision. This function exists so the check can pass a real
``Permit`` into an adapter without putting a constructor in a module port.
``permit_problems`` allows ``Permit(...)`` only in the governor and in this
module. A public function must not return one. A module that imports this
module fails the gate.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.permit import Permit


def _end_for_check(permit: Permit) -> None:
    """End a check permit's life while the adapter is waiting, as time would."""
    object.__setattr__(permit, "expires_at", datetime.now(timezone.utc) - timedelta(seconds=1))


def _permit_for_check(
    tenant_id: TenantId, action: str, network: str, account: str,
    interaction_id: str, digest: str, *, expired: bool = False,
) -> Permit:
    """One permit object for a check call. It is not a stored decision."""
    now = datetime.now(timezone.utc)
    if expired:
        issued_at = now - timedelta(seconds=25)
        expires_at = now - timedelta(seconds=5)
    else:
        issued_at = now
        expires_at = now + timedelta(seconds=20)
    return Permit(
        id=new_id(), tenant_id=tenant_id, action=action, network=network,
        account=account, decision_id=new_id(), issued_at=issued_at,
        expires_at=expires_at, interaction_id=interaction_id,
        content_digest=digest,
    )
