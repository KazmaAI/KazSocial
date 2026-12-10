"""What an outward action reports: done, refused before acting, or unknown.

Every action that changes something outside KazmaX (a post, a reply, a
message, a webhook) goes through the effect journal
(``kazmax.modules.effects.ports``) and returns an :class:`EffectResult`. An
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


@dataclass(frozen=True, slots=True)
class EffectResult:
    outcome: Outcome
    effect_id: UUID
    #: The id the other side gave the result (a post id, a message id), when known.
    external_id: str | None = None
    #: A safe description for people and logs, never an exception's text.
    detail: str = ""
