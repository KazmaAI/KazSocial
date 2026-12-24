"""Records this network stores, and the port those records belong to.

Publish, reply and delete stay on NetworkPort. This port is only the rows
this module keeps.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect


class RateLimited(RefusedBeforeEffect):
    """The next request would pass a rate limit, so it does not leave.

    ``retry_at`` is when it may be tried again: the end of the window that is
    full, or the moment the platform's own headers said.
    """

    code = "bluesky_rate_limited"

    def __init__(self, retry_at: datetime) -> None:
        self.retry_at = retry_at
        when = retry_at.isoformat()
        super().__init__(
            f"Bluesky's rate limit is reached. Try again after {when}. "
            f"بلغت حد معدل بلوسكاي. أعد المحاولة بعد {when}.",
            reason="rate_limited", not_before=retry_at,
        )


@dataclass(frozen=True, slots=True)
class BlueskyNote:
    """``bluesky_notes``: a note this network stores."""

    id: str
    tenant_id: str
    account_id: str
    external_id: str
    body: str
    cleared_at: str | None = None


class BlueskyPort(Port):
    """Read a stored note. The method does not call the network."""

    @abstractmethod
    async def read_note(self, ctx: Context, note_id: str) -> BlueskyNote:
        """One stored note, or NotWired until the read is implemented."""
