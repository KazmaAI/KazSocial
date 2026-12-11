"""Triage of incoming mentions and messages: abuse, threats, spam, bots, crisis and self-harm.

Crisis, self-harm, threat, legal and child-safety signals go to escalation,
never to an automatic reply. ``moderation.flagged`` is written for each flag.
"""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.behaviour import EscalationTrigger
from kazmax.modules.moderation.ports import (
    AccountSignals,
    BotDetectorPort,
    InjectionDetectorPort,
    ModerationClassifierPort,
    ModerationInput,
    ModerationStorePort,
    ModerationVerdict,
)
from kazmax.modules.moderation.services.policies import ModerationPolicyService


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
    ) -> tuple[EscalationTrigger, ...]:
        """The escalation triggers a verdict raises (crisis, self-harm, threat, legal)."""
        not_wired("moderation.incoming.escalation")
