"""The audience as memory sees it: the conversations module's people, with what memory knows about them.

The people themselves, keyed by the network's own user id and never by handle, live in the
conversations module (``conv_people``, ``conv_handles``). Memory adds staff notes, facts, episodes
and summaries, and checks the forget ledger before it keeps anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from kazsocial.kernel.context import Context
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
    Fact,
    ForgetLedgerPort,
    NoteId,
    PersonSummary,
    StaffNote,
    StaffNoteStorePort,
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
        self, people: ConversationStorePort, notes: StaffNoteStorePort, ledger: ForgetLedgerPort
    ) -> None:
        self._people = people
        self._notes = notes
        self._ledger = ledger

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
        not_wired("memory.audience.card")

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
        not_wired("memory.notes")
