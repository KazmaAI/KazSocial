"""Records this network stores, and the port those records belong to."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazmax.kernel.base import Port
from kazmax.kernel.context import Context


@dataclass(frozen=True, slots=True)
class LineNote:
    """``line_notes``: a note this network stores."""

    id: str
    tenant_id: str
    account_id: str
    external_id: str
    body: str
    cleared_at: str | None = None


@dataclass(frozen=True, slots=True)
class LineAccount:
    """``line_accounts``: the vault reference of one account's channel access token."""

    id: str
    tenant_id: str
    account_id: str
    access_token_ref: str


class LinePort(Port):
    """Read a stored note. The method does not call the network."""

    @abstractmethod
    async def read_note(self, ctx: Context, note_id: str) -> LineNote:
        """One stored note, or NotWired until the read is implemented."""
