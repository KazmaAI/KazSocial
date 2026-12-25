"""Blocklists: words, phrases, accounts (the never-reply list), domains and hashtags.

Entries are stored folded (``kazsocial.kernel.text.fold``) and matched as whole
words, so an Arabic entry never catches a longer word that contains it.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.text import fold
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.moderation.ports import (
    Blocklist,
    BlocklistEntry,
    BlocklistHit,
    BlocklistId,
    ModerationStorePort,
)
from kazsocial.modules.moderation.services._judge import domains_of, links_of


class BlocklistService:
    """Keeps and matches the tenant's blocklists."""

    def __init__(self, store: ModerationStorePort) -> None:
        self._store = store

    async def save_list(self, ctx: Context, blocklist: Blocklist) -> BlocklistId:
        """Add or change a blocklist."""
        ctx.require("moderation.manage")
        return await self._store.save_blocklist(ctx, blocklist)

    async def delete_list(self, ctx: Context, list_id: BlocklistId) -> None:
        """Remove a list and its words."""
        ctx.require("moderation.manage")
        await self._store.delete_blocklist(ctx, list_id)

    async def add(self, ctx: Context, entries: tuple[BlocklistEntry, ...]) -> int:
        """Add entries, folded; the count added."""
        ctx.require("moderation.manage")
        return await self._store.add_entries(ctx, entries)

    async def remove(self, ctx: Context, list_id: BlocklistId, values: tuple[str, ...]) -> int:
        """Remove entries; the count removed."""
        ctx.require("moderation.manage")
        return await self._store.remove_entries(ctx, list_id, values)

    async def entries(self, ctx: Context, list_id: BlocklistId) -> tuple[str, ...]:
        """The words of one list, as they were typed."""
        ctx.require("moderation.view")
        return await self._store.entries(ctx, list_id)

    async def import_file(self, ctx: Context, list_id: BlocklistId, file: MediaRef) -> int:
        """Import entries from a CSV or text file; the count added."""
        not_wired("moderation.blocklists.import")

    async def match(
        self, ctx: Context, text: str, external_user_id: str | None, links: tuple[str, ...]
    ) -> tuple[BlocklistHit, ...]:
        """Every entry *text*, the sender or the links match."""
        return await self._store.match_blocklists(
            ctx, fold(text), external_user_id, domains_of(links_of(links, text)))
