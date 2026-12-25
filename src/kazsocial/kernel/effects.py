"""What an outward action reports: done, refused before acting, or unknown.

Every action that changes something outside KazSocial (a post, a reply, a
message, a webhook) goes through the effect journal
(``kazsocial.modules.effects.ports``) and returns an :class:`EffectResult`. An
``UNKNOWN`` outcome is never retried blindly (docs/03-lessons.md, lesson 3).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Outcome(StrEnum):
    DONE = "done"
    REFUSED = "refused"  # refused before anything was done
    UNKNOWN = "unknown"  # may or may not have happened


#: A pending or running delivery at least this old is stale, not a live send.
#: Every adapter request is shorter, so a request still open is not reconciled
#: as absent and sent again.
IN_FLIGHT_S = 60

#: The longest a send may wait for a platform that names a later time, counted
#: from its first attempt. A module cannot keep a reply for ever.
MAX_DEFER_S = 24 * 60 * 60


def request_exceeds_delivery(timeout_s: float) -> bool:
    """True when *timeout_s* can still be open after a delivery is stale."""
    return timeout_s >= IN_FLIGHT_S


@dataclass(frozen=True, slots=True)
class EffectResult:
    outcome: Outcome
    effect_id: UUID
    #: The id the other side gave the result (a post id, a message id), when known.
    external_id: str | None = None
    #: A safe description for people and logs, never an exception's text.
    detail: str = ""
    #: What the platform said of the account or the message, when the send's own
    #: record could not be stored: ``withdrawn`` or ``gone``. The journal keeps
    #: it with the outcome until it is applied.
    platform_said: str = ""

    def __post_init__(self) -> None:
        # An id that is empty or only spaces is no id, for every send and every
        # reconciliation. The database says the same (conversations 0043,
        # effects 0014).
        if isinstance(self.external_id, str) and not self.external_id.strip():
            object.__setattr__(self, "external_id", None)
