"""The entity graph with Apache AGE, inside the same Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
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


class ApacheAgeGraph(Adapter, EntityGraphPort):
    """Entity graph with Apache AGE. Stub: every method raises NotWired.

    Apache AGE (openCypher in Postgres) over memory_entities and memory_entity_links: no second copy
    to forget.
    """

    option_id = "memory.graph.apache_age"

    async def upsert_entity(self, ctx: Context, entity: Entity) -> EntityId:
        self._not_wired()

    async def find_entities(
        self, ctx: Context, folded_name: str, kind: EntityKind | None
    ) -> tuple[Entity, ...]:
        self._not_wired()

    async def link_entities(self, ctx: Context, link: EntityLink) -> None:
        self._not_wired()

    async def neighbours(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        self._not_wired()

    async def propose_merge(self, ctx: Context, proposal: MergeProposal) -> MergeProposalId:
        self._not_wired()

    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        self._not_wired()

    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        self._not_wired()
