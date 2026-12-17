"""Records this network stores, and the port those records belong to.

Publish, reply and delete stay on NetworkPort. This port is only the rows
this module keeps.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazmax.kernel.base import Port
from kazmax.kernel.context import Context


@dataclass(frozen=True, slots=True)
class BlueskyNote:
    """``bluesky_notes``: a stored copy of text. A direct message is not stored here."""

    id: str
    tenant_id: str
    account_id: str
    body: str
    cleared_at: str | None = None


class BlueskyPort(Port):
    """Read a stored note. The method does not call the network."""

    @abstractmethod
    async def read_note(self, ctx: Context, note_id: str) -> BlueskyNote:
        """One stored note, or NotWired until the read is implemented."""
