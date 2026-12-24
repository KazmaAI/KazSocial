"""Checking outgoing drafts: before a person sees them, and again before they are published."""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.moderation.ports import (
    LinkSafetyPort,
    ModerationClassifierPort,
    ModerationInput,
    ModerationStorePort,
    ModerationVerdict,
    PiiDetectorPort,
)
from kazsocial.modules.moderation.services.policies import ModerationPolicyService


class DraftModeration:
    """Runs the outgoing checks of the policy on a draft."""

    def __init__(
        self,
        classifiers: Sequence[ModerationClassifierPort],
        pii: PiiDetectorPort,
        links: LinkSafetyPort,
        store: ModerationStorePort,
        policies: ModerationPolicyService,
    ) -> None:
        self._classifiers = classifiers
        self._pii = pii
        self._links = links
        self._store = store
        self._policies = policies

    async def check_draft(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """Every outgoing check of the policy; the verdict is kept with the draft."""
        not_wired("moderation.outgoing")

    async def check_before_publish(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """The same checks on the final text, after a person's edits."""
        not_wired("moderation.outgoing.before_publish")

    async def redact_personal_data(self, ctx: Context, text: str, language: str | None) -> str:
        """*text* with personal data a reply must not repeat replaced."""
        not_wired("moderation.outgoing.redact")
