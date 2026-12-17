"""Blocklists: words, phrases, accounts (the never-reply list), domains and hashtags.

Entries are stored folded (``kazmax.kernel.text.fold``) and matched as whole
words, so an Arabic entry never catches a longer word that contains it.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.models.ports import MediaRef
from kazmax.modules.moderation.ports import (
    Blocklist,
    BlocklistEntry,
    BlocklistHit,
    BlocklistId,
    ModerationStorePort,
)


class BlocklistService:
    """Keeps and matches the tenant's blocklists."""

    def __init__(self, store: ModerationStorePort) -> None:
        self._store = store

    async def save_list(self, ctx: Context, blocklist: Blocklist) -> BlocklistId:
        """Add or change a blocklist."""
        not_wired("moderation.blocklists")

    async def add(self, ctx: Context, entries: tuple[BlocklistEntry, ...]) -> int:
        """Add entries, folded; the count added."""
        not_wired("moderation.blocklists.edit")

    async def remove(self, ctx: Context, list_id: BlocklistId, values: tuple[str, ...]) -> int:
        """Remove entries; the count removed."""
        not_wired("moderation.blocklists.edit")

    async def import_file(self, ctx: Context, list_id: BlocklistId, file: MediaRef) -> int:
        """Import entries from a CSV or text file; the count added."""
        not_wired("moderation.blocklists.import")

    async def match(
        self, ctx: Context, text: str, external_user_id: str | None, links: tuple[str, ...]
    ) -> tuple[BlocklistHit, ...]:
        """Every entry *text*, the sender or the links match."""
        not_wired("moderation.blocklists.match")
