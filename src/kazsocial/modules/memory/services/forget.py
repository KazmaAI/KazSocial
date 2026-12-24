"""Forgetting: by person, by fact, by text, by interaction, and when X deletes.

Every forget follows one path (docs/06-architecture.md, "A forget"):

1. legal holds and retention are checked, through the privacy area (one answer);
2. the forget is written to the ledger, as keyed digests, never the text;
3. it is applied to facts, history, episodes, notes, summaries, vectors and entities;
4. a deletion receipt is written and ``memory.forgotten`` is raised.

Every writer asks the ledger first, so nothing forgotten comes back. A
forget by text reaches only the exact form unless the person chooses more
forms (the Arabic prefix trap: "سام" must not forget "بسام").

Designs from Kazma (same author, docs/01-from-kazma.md):
``kazma-core/kazma_core/memory/forget.py``, ``forget_journal.py``, ``mention_match.py``.
"""

from __future__ import annotations

from typing import NoReturn

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.ports import (
    StaffNoteStorePort,
    EpisodeId,
    FactId,
    ForgetKey,
    ForgetLedgerPort,
    ForgetReason,
    ForgetScope,
    FormMatch,
    MatchForm,
    MemoryLifecyclePort,
    NoteId,
)
from kazsocial.modules.privacy.ports import PrivacyStorePort


class ForgetService:
    """Forgets for good, through the ledger."""

    def __init__(
        self,
        ledger: ForgetLedgerPort,
        lifecycle: MemoryLifecyclePort,
        audience: StaffNoteStorePort,
        privacy: PrivacyStorePort,
    ) -> None:
        self._ledger = ledger
        self._lifecycle = lifecycle
        self._audience = audience
        self._privacy = privacy

    async def keys_for(self, ctx: Context, scope: ForgetScope, value: str) -> tuple[ForgetKey, ...]:
        """The ledger keys of *value*: keyed digests of its folded forms, never the text."""
        not_wired("memory.forget.keys")

    async def ledger_refuses(self, ctx: Context, keys: tuple[ForgetKey, ...]) -> bool:
        """What every writer asks before it writes."""
        not_wired("memory.forget.ledger")

    async def preview_text(
        self, ctx: Context, text: str, account_id: ConnectedAccountId | None
    ) -> tuple[FormMatch, ...]:
        """What forgetting *text* would reach, form by form, for the approval card."""
        not_wired("memory.forget.preview")

    async def forget_person(
        self, ctx: Context, person_id: NetworkPersonId, reason: ForgetReason
    ) -> int:
        """Forget everything about a person; the ledger sequence number."""
        not_wired("memory.forget.person")

    async def forget_fact(self, ctx: Context, fact_id: FactId, reason: ForgetReason) -> int:
        """Forget one fact and its history."""
        not_wired("memory.forget.fact")

    async def forget_text(
        self,
        ctx: Context,
        text: str,
        forms: frozenset[MatchForm],
        account_id: ConnectedAccountId | None,
        reason: ForgetReason,
    ) -> int:
        """Forget everything that mentions *text*, in the chosen forms only (exact by default)."""
        not_wired("memory.forget.text")

    async def forget_episode(self, ctx: Context, episode_id: EpisodeId, reason: ForgetReason) -> int:
        """Forget one interaction and what was learnt from it."""
        not_wired("memory.forget.episode")

    async def forget_note(self, ctx: Context, note_id: NoteId, reason: ForgetReason) -> int:
        """Forget a member's note."""
        not_wired("memory.forget.note")

    async def apply_network_deletions(
        self, ctx: Context, content_ids: tuple[str, ...], network_user_ids: tuple[str, ...]
    ) -> int:
        """Forget content and accounts a network reports deleted (compliance jobs, deletion events)."""
        not_wired("memory.forget.x_deletion_sync")

    async def converge(self, ctx: Context) -> int:
        """Apply every ledger entry not yet applied, and remove any row the ledger refuses."""
        not_wired("memory.forget.converge")


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> NoReturn:
    """Handler for a deletion on a network. The payload has no content.

    The row change is the trigger ``conv_network_deletions_memory``.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("memory.forget.x_deletion_sync")
