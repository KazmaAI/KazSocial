"""Writing memory: every writer asks the forget ledger first.

The order of every write: the forget ledger, the sensitive-trait guard, the
speaker and provenance checks, then the store and the index. Outside text
is never filed as the organisation's statement; the organisation's own
posts are. ``memory.fact_added`` and ``memory.fact_changed`` are written.
"""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    ChangeReason,
    Episode,
    EpisodeId,
    EpisodeStorePort,
    Fact,
    FactCandidate,
    FactId,
    FactStorePort,
    ForgetLedgerPort,
    IndexItem,
    MemoryIndexPort,
)
from kazsocial.modules.models.ports import EmbeddingPort
from kazsocial.modules.memory.services.sensitive import SensitiveTraitGuard


class MemoryWriter:
    """Stores interactions and facts, behind the ledger and the guards."""

    def __init__(
        self,
        episodes: EpisodeStorePort,
        facts: FactStorePort,
        index: MemoryIndexPort,
        ledger: ForgetLedgerPort,
        guard: SensitiveTraitGuard,
        embeddings: EmbeddingPort,
    ) -> None:
        self._episodes = episodes
        self._facts = facts
        self._index = index
        self._ledger = ledger
        self._guard = guard
        self._embeddings = embeddings

    async def record_episode(self, ctx: Context, episode: Episode) -> EpisodeId | None:
        """Store an interaction; None when the ledger refuses it. Sensitive spans are removed first."""
        not_wired("memory.write.episode")

    async def record_org_post(
        self, ctx: Context, account_id: ConnectedAccountId, content_id: str, text: str, at: datetime
    ) -> EpisodeId | None:
        """Store one of the organisation's own posts: its own statement."""
        not_wired("memory.write.org_post")

    async def file_fact(
        self, ctx: Context, candidate: FactCandidate, person_id: NetworkPersonId
    ) -> FactId | None:
        """File a fact with its provenance and speaker; None when refused (ledger, sensitive, speaker)."""
        not_wired("memory.write.fact")

    async def apply_change(
        self, ctx: Context, old: Fact, candidate: FactCandidate, reason: ChangeReason
    ) -> FactId:
        """Replace a fact with a newer one, keeping the history (changes over time)."""
        not_wired("memory.changes")

    async def end_fact(self, ctx: Context, fact_id: FactId, reason: ChangeReason) -> None:
        """Close a fact that stopped being true, keeping the history."""
        not_wired("memory.changes.end")

    async def index(self, ctx: Context, items: tuple[IndexItem, ...]) -> None:
        """Add memories to the word and meaning indexes, with folded text and vectors."""
        not_wired("memory.index")
