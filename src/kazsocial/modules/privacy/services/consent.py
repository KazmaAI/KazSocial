"""Consent: recorded with its evidence, withdrawn at any time, checked before use."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, RefusedBeforeEffect
from kazsocial.modules.privacy.ports import ConsentRecord, DataSubject, PrivacyStorePort
from kazsocial.modules.privacy.words import QUESTION_VERSION, read_answer, read_withdrawal

#: What memory asks consent for. The question names both.
PURPOSES = ("audience_memory", "store_private_text")

logger = logging.getLogger(__name__)


class ConsentService:
    """The one answer to "may this person's data be used for this purpose?" where consent is the basis."""

    def __init__(self, store: PrivacyStorePort) -> None:
        self._store = store

    async def answer(
        self, ctx: Context, subject: DataSubject, text: str, *,
        question_ref: str, answer_ref: str, private: bool,
    ) -> bool | None:
        """Read a person's message. True: consent recorded. False: refused or withdrawn.
        None: it says nothing about consent, and nothing is recorded.

        Words that withdraw count wherever they are said. A yes counts only in a
        private chat, and only as the answer to the question that was sent.
        """
        if read_withdrawal(text):
            await self.withdraw(
                ctx, subject, "", method="private_message" if private else "chat",
                evidence_ref=f"question:{question_ref};answer:{answer_ref}" if answer_ref else None)
            return False
        said = read_answer(text)
        if said is None or not private or not question_ref or not answer_ref:
            return None
        if ctx.actor.kind is not ActorKind.SYSTEM:
            return None  # only the runtime, reading the person's own message
        for purpose in PURPOSES:
            await self._store.record_consent(ctx, ConsentRecord(
                subject, purpose, said, datetime.now(timezone.utc), "private_message",
                f"question:{question_ref};answer:{answer_ref}", QUESTION_VERSION))
        return said

    async def grant(self, ctx: Context, record: ConsentRecord) -> None:
        """Record consent and its evidence; write ``consent.recorded``."""
        if not record.granted or not record.evidence_ref:
            raise RefusedBeforeEffect(
                "A consent is recorded with its evidence. تُسجَّل الموافقة مع دليلها.",
                reason="no_evidence")
        if record.method == "private_message":
            # The person's own words are read by answer(), never typed in by someone.
            if ctx.actor.kind is not ActorKind.SYSTEM:
                raise RefusedBeforeEffect(
                    "Staff record consent with their own evidence. يسجّل الموظف الموافقة بدليله.",
                    reason="not_their_words")
        else:
            ctx.require("consent.manage")
        await self._store.record_consent(ctx, record)

    async def withdraw(
        self, ctx: Context, subject: DataSubject, purpose: str, *, method: str,
        evidence_ref: str | None = None,
    ) -> None:
        """Record a withdrawal; uses that relied on it stop; write ``consent.withdrawn``."""
        failed: KazSocialError | None = None
        for name in (purpose,) if purpose else PURPOSES:
            try:
                await self._store.record_consent(ctx, ConsentRecord(
                    subject, name, False, datetime.now(timezone.utc), method, evidence_ref))
            except KazSocialError as exc:  # one purpose never holds up the other
                failed = exc
        if failed is not None:
            raise failed

    async def has_consent(self, ctx: Context, subject: DataSubject, purpose: str) -> bool:
        """Whether the latest record for *purpose* is a grant."""
        if ctx.actor.kind is not ActorKind.SYSTEM:
            ctx.require("privacy.view")
        for record in await self._store.consents(ctx, subject):
            if record.purpose == purpose:
                return record.granted
        return False
