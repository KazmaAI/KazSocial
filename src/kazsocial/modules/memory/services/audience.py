"""The audience as memory sees it: the conversations module's people, with what memory knows about them.

The people themselves, keyed by the network's own user id and never by handle, live in the
conversations module (``conv_people``, ``conv_handles``). Memory adds staff notes, facts, episodes
and summaries, and checks the forget ledger before it keeps anything.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    ConversationStorePort,
    HandleRecord,
    NetworkPerson,
    NetworkPersonId,
)
from kazsocial.modules.memory.ports import (
    Episode,
    MAX_LIMIT,
    EpisodeStorePort,
    Fact,
    FactStorePort,
    ForgetLedgerPort,
    NoteId,
    PersonSummary,
    StaffNote,
    StaffNoteStorePort,
    SummaryStorePort,
)
from kazsocial.modules.tenancy.ports import PageOf, PageRequest


@dataclass(frozen=True, slots=True)
class PersonCard:
    """What a drafter or a reviewer sees about a person."""

    person: NetworkPerson
    summary: PersonSummary | None
    facts: tuple[Fact, ...]
    notes: tuple[StaffNote, ...]
    recent: tuple[Episode, ...]
    handles: tuple[HandleRecord, ...]
    #: How many times the person engaged the account, by kind ("you summoned me 11 times").
    counts: dict[str, int]


class AudienceService:
    """Memory's view of the people a connected account talks to."""

    def __init__(
        self,
        people: ConversationStorePort,
        notes: StaffNoteStorePort,
        ledger: ForgetLedgerPort,
        *,
        facts: FactStorePort | None = None,
        episodes: EpisodeStorePort | None = None,
        summaries: SummaryStorePort | None = None,
    ) -> None:
        self._people = people
        self._notes = notes
        self._ledger = ledger
        self._facts = facts
        self._episodes = episodes
        self._summaries = summaries

    async def see_person(
        self,
        ctx: Context,
        account_id: ConnectedAccountId,
        network_user_id: str,
        handle: str,
        display_name: str,
        seen_at: datetime,
    ) -> NetworkPersonId | None:
        """Record that a person was seen; None when the forget ledger keeps them out.

        The person is kept by the conversations module; a new handle goes into its history.
        """
        not_wired("memory.audience.see")

    async def card(self, ctx: Context, person_id: NetworkPersonId) -> PersonCard:
        """What is known about a person, each memory with its source and speaker."""
        if self._facts is None or self._episodes is None or self._summaries is None:
            raise ConfigError("The memory store is not configured. مخزن الذاكرة غير مهيأ.")
        person = await self._people.get_person(ctx, person_id)
        try:
            handles = await self._people.handles(ctx, person_id)
        except NotWired:
            handles = ()
        history = await self._episodes.episodes(ctx, person_id, None, MAX_LIMIT)
        return PersonCard(
            person=person,
            summary=await self._summaries.get_summary(ctx, person_id),
            facts=await self._facts.facts(ctx, person_id, None, False),
            notes=await self._notes.notes(ctx, person_id),
            recent=history[:10],
            handles=handles,
            counts=dict(Counter(item.kind.value for item in history)),
        )

    async def people(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest
    ) -> PageOf[NetworkPerson]:
        """A page of the account's audience."""
        not_wired("memory.audience.list")

    async def handles(self, ctx: Context, person_id: NetworkPersonId) -> tuple[HandleRecord, ...]:
        """Every handle a person used."""
        not_wired("memory.audience.handles")

    async def add_note(self, ctx: Context, person_id: NetworkPersonId, text: str) -> NoteId:
        """A member's note about a person: the member's own statement, under their name."""
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise RefusedBeforeEffect(
                "Only a member writes a note. لا يكتب الملاحظة إلا عضو.", reason="not_a_member")
        now = datetime.now(timezone.utc)
        return await self._notes.add_note(
            ctx, StaffNote(NoteId(new_id()), person_id, ctx.actor.id, text, now, now))
