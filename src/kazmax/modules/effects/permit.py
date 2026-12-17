"""Which effect kinds need a governor permit.

A network action needs one. An approval card, a staff alert and an outgoing
webhook do not, so people can still be reached when public posting is stopped.
The stop switch is a separate check and still runs first.
"""

from __future__ import annotations

_WITHOUT_PERMIT = ("channel.", "channels.", "notify.", "notification.", "webhook.")


def needs_permit(kind: str) -> bool:
    """True when the journal must hold a permit before this kind runs."""
    return not kind.startswith(_WITHOUT_PERMIT)
