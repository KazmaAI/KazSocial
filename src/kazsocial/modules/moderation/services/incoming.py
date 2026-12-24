"""Triage of incoming mentions and messages: abuse, threats, spam, bots, crisis and self-harm.

Crisis, self-harm, threat, legal and child-safety signals go to escalation,
never to an automatic reply. ``moderation.flagged`` is written for each flag.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.moderation.ports import (
    Check,
    AccountSignals,
    BotDetectorPort,
    InjectionDetectorPort,
    ModerationClassifierPort,
    ModerationInput,
    ModerationStorePort,
    ModerationVerdict,
)
from kazsocial.modules.moderation.services.policies import ModerationPolicyService


class TriageService:
    """Sorts what arrives before the agent reads it."""

    def __init__(
        self,
        classifiers: Sequence[ModerationClassifierPort],
        injection: Sequence[InjectionDetectorPort],
        bots: BotDetectorPort,
        store: ModerationStorePort,
        policies: ModerationPolicyService,
    ) -> None:
        self._classifiers = classifiers
        self._injection = injection
        self._bots = bots
        self._store = store
        self._policies = policies

    async def triage(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """Every incoming check of the policy."""
        not_wired("moderation.incoming")

    async def triage_account(self, ctx: Context, signals: AccountSignals) -> ModerationVerdict:
        """Checks on the sender's account and profile: bot, impersonation, spam."""
        not_wired("moderation.incoming.account")

    async def escalation_triggers(
        self, ctx: Context, verdict: ModerationVerdict
    ) -> tuple[Check, ...]:
        """The checks in a verdict that call for a person (crisis, self-harm, threat, legal).

        Moderation sits below the governor, so it names checks; the governor maps them to its
        escalation triggers.
        """
        not_wired("moderation.incoming.escalation")
