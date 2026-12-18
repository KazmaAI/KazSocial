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

from kazmax.kernel.ids import TenantId, new_id
from kazmax.kernel.permit import Permit


def _permit_for_check(
    tenant_id: TenantId, action: str, network: str, account: str,
    interaction_id: str, digest: str,
) -> Permit:
    """One permit object for a check call. It is not a stored decision."""
    now = datetime.now(timezone.utc)
    return Permit(
        id=new_id(), tenant_id=tenant_id, action=action, network=network,
        account=account, decision_id=new_id(), issued_at=now,
        expires_at=now + timedelta(seconds=20), interaction_id=interaction_id,
        content_digest=digest,
    )
