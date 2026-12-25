"""Entities and their graph: exact folded names; people are never merged alone.

Design from Kazma (same author): ``kazma-core/kazma_core/memory/entity_resolution.py``.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.memory.ports import (
    Entity,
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
        """The entity *name* means, by exact folded name or alias; a new one when none has it.

        A person's name that matches nobody, or more than one, is refused.
        """
        found = await self._graph.find_entities(ctx, fold(name), kind)
        if len(found) == 1 or (found and kind is not EntityKind.PERSON):
            return found[0].id
        if kind is EntityKind.PERSON:
            # A name alone never says which person, and people are never made or joined by name.
            raise RefusedBeforeEffect(
                "A name alone does not say which person. الاسم وحده لا يحدد الشخص.",
                reason="ambiguous_person")
        return await self._graph.upsert_entity(ctx, Entity(EntityId(new_id()), kind, name))

    async def link(self, ctx: Context, link: EntityLink) -> None:
        """Add a link, with its provenance."""
        await self._graph.link_entities(ctx, link)

    async def graph(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        """The graph around an entity."""
        return await self._graph.neighbours(ctx, entity_id, depth)

    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        """Possible duplicates waiting for a person."""
        not_wired("memory.entities.merge_review")

    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        """A person merges two entities or keeps them apart."""
        not_wired("memory.entities.merge_review")
