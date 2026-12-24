"""Entities and their graph: exact names, then meaning, then a model; people are never merged alone.

Design from Kazma (same author): ``kazma-core/kazma_core/memory/entity_resolution.py``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.memory.ports import (
    EntityGraph,
    EntityGraphPort,
    EntityId,
    EntityKind,
    EntityLink,
    MergeProposal,
    MergeProposalId,
)
from kazsocial.modules.models.ports import ChatModelPort, EmbeddingPort


class EntityService:
    """Resolves names to entities and keeps their links."""

    def __init__(self, graph: EntityGraphPort, embeddings: EmbeddingPort, models: ChatModelPort) -> None:
        self._graph = graph
        self._embeddings = embeddings
        self._models = models

    async def resolve(self, ctx: Context, name: str, kind: EntityKind) -> EntityId:
        """The entity *name* means: exact folded match, then nearest by meaning, then a model."""
        not_wired("memory.entities.resolve")

    async def link(self, ctx: Context, link: EntityLink) -> None:
        """Add a link, with its provenance."""
        not_wired("memory.entities.link")

    async def graph(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        """The graph around an entity."""
        not_wired("memory.entities.graph")

    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        """Possible duplicates waiting for a person."""
        not_wired("memory.entities.merge_review")

    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        """A person merges two entities or keeps them apart."""
        not_wired("memory.entities.merge_review")
