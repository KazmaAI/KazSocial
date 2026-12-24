"""The permit check and the empty-secret check, taken from the starter."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.permit import Permit


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def covered(permit: object, ctx: object, account_id: object, actions: tuple[str, ...]) -> bool:
    """Whether *permit* covers this call for one of *actions*. No Permit is built here."""
    tenant = getattr(ctx, "tenant_id", None)
    if not isinstance(permit, Permit) or tenant is None or permit.action not in actions:
        return False
    return permit.allows(
        tenant, permit.action, "igdm.network", str(account_id), datetime.now(timezone.utc))
