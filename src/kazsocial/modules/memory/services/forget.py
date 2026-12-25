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

import dataclasses
import hashlib
from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.memory.words import MAX_PHRASE_WORDS, keyed, ledger_digest, variants, words
from kazsocial.modules.memory.ports import (
    StaffNoteStorePort,
    EpisodeId,
    FactId,
    ForgetEntry,
    ForgetKey,
    ForgetLedgerPort,
    ForgetReason,
    ForgetScope,
    FormMatch,
    MatchForm,
    MemoryLifecyclePort,
    NoteId,
)
from kazsocial.modules.privacy.ports import DataClass, DeletionReceipt, ErasureReport, PrivacyStorePort
from kazsocial.modules.security.ports import CipherPort

#: The ledger's name for what each scope's key digests.
_KINDS = {
    ForgetScope.PERSON: "person", ForgetScope.FACT: "fact", ForgetScope.EPISODE: "episode",
    ForgetScope.NOTE: "note", ForgetScope.ENTITY: "entity",
    ForgetScope.NETWORK_CONTENT: "network_post", ForgetScope.NETWORK_PERSON: "network_person",
}


class ForgetService:
    """Forgets for good, through the ledger."""

    def __init__(
        self,
        ledger: ForgetLedgerPort,
        lifecycle: MemoryLifecyclePort,
        audience: StaffNoteStorePort,
        privacy: PrivacyStorePort,
        *,
        cipher: CipherPort | None = None,
    ) -> None:
        self._ledger = ledger
        self._lifecycle = lifecycle
        self._audience = audience
        self._privacy = privacy
        self._cipher = cipher

    async def _phrase_key(self, ctx: Context) -> bytes:
        if self._cipher is None:
            raise ConfigError(
                "The key for forgetting words is not configured. مفتاح نسيان الكلمات غير مهيأ.")
        return await self._cipher.blind_index(ctx, "forget_ledger", "keys", "phrase")

    async def _forget(
        self, ctx: Context, scope: ForgetScope, keys: tuple[ForgetKey, ...], reason: ForgetReason,
        *, person_id: NetworkPersonId | None = None, forms: frozenset[MatchForm] = frozenset(),
    ) -> int:
        """Ledger first, then removal, then the receipt. An entry not applied stays pending."""
        entry = ForgetEntry(
            seq=0, scope=scope, reason=reason, keys=keys, forms=forms,
            requested_at=datetime.now(timezone.utc), person_id=person_id)
        seq = await self._ledger.append_forget(ctx, entry)
        counts = await self._lifecycle.apply_forget(ctx, dataclasses.replace(entry, seq=seq))
        await self._receipt(ctx, counts)
        return seq

    async def _receipt(self, ctx: Context, counts) -> None:
        reports = tuple(
            ErasureReport(DataClass.AUDIENCE_MEMORY, name, value)
            for name, value in dataclasses.asdict(counts).items() if value)
        proof = hashlib.sha256(repr(reports).encode()).hexdigest()
        try:
            await self._privacy.write_receipt(
                ctx, DeletionReceipt(None, reports, datetime.now(timezone.utc), proof))
        except NotWired:
            pass  # no receipt store yet: the ledger entry still records the forget

    async def keys_for(self, ctx: Context, scope: ForgetScope, value: str) -> tuple[ForgetKey, ...]:
        """The ledger keys of *value*: keyed digests of its folded forms, never the text."""
        if scope is not ForgetScope.TEXT:
            digest = ledger_digest(ctx.tenant_id, _KINDS[scope], value).hex()
            return (ForgetKey(scope, digest),)
        key = await self._phrase_key(ctx)
        return (ForgetKey(scope, keyed(key, " ".join(words(value))).hex()),)

    async def ledger_refuses(self, ctx: Context, keys: tuple[ForgetKey, ...]) -> bool:
        """What every writer asks before it writes."""
        return await self._ledger.refuses(ctx, keys)

    async def preview_text(
        self, ctx: Context, text: str, account_id: ConnectedAccountId | None
    ) -> tuple[FormMatch, ...]:
        """What forgetting *text* would reach, form by form, for the approval card."""
        return await self._lifecycle.preview_text_forget(ctx, text, account_id)

    async def forget_person(
        self, ctx: Context, person_id: NetworkPersonId, reason: ForgetReason
    ) -> int:
        """Forget everything about a person; the ledger sequence number."""
        keys = await self.keys_for(ctx, ForgetScope.PERSON, str(person_id))
        return await self._forget(ctx, ForgetScope.PERSON, keys, reason, person_id=person_id)

    async def forget_fact(self, ctx: Context, fact_id: FactId, reason: ForgetReason) -> int:
        """Forget one fact and its history."""
        keys = await self.keys_for(ctx, ForgetScope.FACT, str(fact_id))
        return await self._forget(ctx, ForgetScope.FACT, keys, reason)

    async def forget_text(
        self,
        ctx: Context,
        text: str,
        forms: frozenset[MatchForm],
        account_id: ConnectedAccountId | None,
        reason: ForgetReason,
    ) -> int:
        """Forget everything that mentions *text*, in the chosen forms only (exact by default)."""
        said = words(text)
        if not said or len(said) > MAX_PHRASE_WORDS:
            raise RefusedBeforeEffect(
                "Give between one and eight words to forget. أعطِ من كلمة إلى ثماني كلمات لنسيانها.",
                reason="bad_phrase")
        key = await self._phrase_key(ctx)
        forms = forms or frozenset({MatchForm.EXACT})
        wanted = {phrase for form in forms for phrase in variants(text, form)}
        # The first key names this forget. It holds a "|", so no phrase of a text matches it.
        keys = [keyed(key, f"subject|{account_id}|{' '.join(said)}")]
        keys += sorted(keyed(key, phrase) for phrase in wanted)
        if account_id is not None:
            keys.append(account_id.bytes)  # sixteen bytes: the forget stays inside this account
        return await self._forget(
            ctx, ForgetScope.TEXT,
            tuple(ForgetKey(ForgetScope.TEXT, item.hex()) for item in keys), reason, forms=forms)

    async def forget_episode(self, ctx: Context, episode_id: EpisodeId, reason: ForgetReason) -> int:
        """Forget one interaction and what was learnt from it."""
        keys = await self.keys_for(ctx, ForgetScope.EPISODE, str(episode_id))
        return await self._forget(ctx, ForgetScope.EPISODE, keys, reason)

    async def forget_note(self, ctx: Context, note_id: NoteId, reason: ForgetReason) -> int:
        """Forget a member's note."""
        keys = await self.keys_for(ctx, ForgetScope.NOTE, str(note_id))
        return await self._forget(ctx, ForgetScope.NOTE, keys, reason)

    async def apply_network_deletions(
        self, ctx: Context, content_ids: tuple[str, ...], network_user_ids: tuple[str, ...]
    ) -> int:
        """Forget content and accounts a network reports deleted (compliance jobs, deletion events)."""
        done = 0
        for scope, values in ((ForgetScope.NETWORK_CONTENT, content_ids),
                              (ForgetScope.NETWORK_PERSON, network_user_ids)):
            for value in values:
                keys = await self.keys_for(ctx, scope, value)
                await self._forget(ctx, scope, keys, ForgetReason.NETWORK_DELETION)
                done += 1
        return done

    async def converge(self, ctx: Context, *, after: int = 0, limit: int = 100) -> int:
        """Apply the next *limit* ledger entries past number *after*, pending or not, so
        no row the ledger refuses stays. Returns the number reached, or 0 at the end,
        where a repair pass removes orphans and what a withdrawn consent left.
        """
        entries = [
            entry for entry in await self._ledger.forget_entries(ctx, None, None)
            if entry.seq > after
        ][:limit]
        for entry in entries:
            await self._lifecycle.apply_forget(ctx, entry)
        if len(entries) == limit:
            return entries[-1].seq
        await self._lifecycle.apply_forget(ctx, ForgetEntry(
            seq=0, scope=ForgetScope.PERSON, reason=ForgetReason.QUALITY, keys=(),
            forms=frozenset(), requested_at=datetime.now(timezone.utc)))
        return 0


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """Handler for a deletion on a network. The payload has no content.

    Nothing is left to do here: the trigger ``conv_network_deletions_memory``
    removes the memory in the deletion's own transaction.
    """
    del ctx, network, account, external_id, kind, when
