"""The audience: one person per X user id, per account, with their handle history and staff notes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.memory import (
    AudiencePerson,
    AudiencePersonId,
    AudienceStorePort,
    Episode,
    Fact,
    ForgetLedgerPort,
    HandleRecord,
    NoteId,
    PeopleQuery,
    PersonSummary,
    StaffNote,
)
from kazmax.modules.tenancy.ports import PageOf, PageRequest
from kazmax.ports.x import XAccountId


@dataclass(frozen=True, slots=True)
class PersonCard:
    """What a drafter or a reviewer sees about a person."""

    person: AudiencePerson
    summary: PersonSummary | None
    facts: tuple[Fact, ...]
    notes: tuple[StaffNote, ...]
    recent: tuple[Episode, ...]
    handles: tuple[HandleRecord, ...]


class AudienceService:
    """Keeps the account's audience, keyed by X user id, never by handle."""

    def __init__(self, audience: AudienceStorePort, ledger: ForgetLedgerPort) -> None:
        self._audience = audience
        self._ledger = ledger

    async def see_person(
        self,
        ctx: Context,
        x_account_id: XAccountId,
        x_user_id: str,
        handle: str,
        display_name: str,
        seen_at: datetime,
    ) -> AudiencePersonId | None:
        """Record that a person was seen; None when the forget ledger keeps them out.

        A new handle goes into the history; ``audience.person_seen`` is written.
        """
        not_wired("memory.audience.see")

    async def card(self, ctx: Context, person_id: AudiencePersonId) -> PersonCard:
        """What is known about a person, each memory with its source and speaker."""
        not_wired("memory.audience.card")

    async def people(
        self, ctx: Context, x_account_id: XAccountId, query: PeopleQuery, page: PageRequest
    ) -> PageOf[AudiencePerson]:
        """A page of the account's audience."""
        not_wired("memory.audience.list")

    async def handles(self, ctx: Context, person_id: AudiencePersonId) -> tuple[HandleRecord, ...]:
        """Every handle a person used."""
        not_wired("memory.audience.handles")

    async def add_note(self, ctx: Context, person_id: AudiencePersonId, text: str) -> NoteId:
        """A member's note about a person: the member's own statement, under their name."""
        not_wired("memory.notes")
