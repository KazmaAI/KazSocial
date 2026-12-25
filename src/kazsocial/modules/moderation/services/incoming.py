"""Triage of incoming mentions and messages: abuse, threats, spam, bots, crisis and self-harm.

Crisis, self-harm, threat, legal and child-safety signals go to escalation,
never to an automatic reply, and no policy loosens that. The store writes
``moderation.flagged`` when it keeps a verdict that needs attention.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import replace
from typing import Final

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
    CheckResult,
    CheckRule,
    ModerationAction,
    ModerationStage,
    Severity,
)
from kazsocial.modules.moderation.services._judge import (
    OWN_CHECKERS, classified, kept, with_blocklists,
)
from kazsocial.modules.moderation.services.policies import ModerationPolicyService

_log = logging.getLogger(__name__)

#: The signals that call for a person, whatever the policy says.
ESCALATIONS: Final[tuple[Check, ...]] = (
    Check.CRISIS_SIGNAL, Check.SELF_HARM, Check.THREAT, Check.LEGAL_THREAT, Check.CHILD_SAFETY,
)
_ALWAYS: Final[tuple[CheckRule, ...]] = (
    *(CheckRule(check, 0.5, ModerationAction.ESCALATE) for check in ESCALATIONS),
    CheckRule(Check.PROMPT_INJECTION, 0.5, ModerationAction.REQUIRE_APPROVAL),
)
_BOT: Final = CheckRule(Check.BOT, 0.5, ModerationAction.REQUIRE_APPROVAL)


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
        """Every incoming check of the policy, and always the escalation and injection checks."""
        item = replace(item, stage=ModerationStage.INCOMING)
        policy = await self._policies.policy_for(ctx, item.stage, item.account_id)
        # A message to an account is always checked for an automated sender.
        sent = () if item.account_id is None else (_BOT,)
        policy = replace(policy, rules=(*policy.rules, *_ALWAYS, *sent))
        checks = frozenset(rule.check for rule in policy.rules)
        results = await classified(ctx, self._classifiers, item, checks - OWN_CHECKERS)
        results.extend(await self._injected(ctx, item.text))
        if Check.BOT in checks and item.account_id is not None:
            results.extend(await self._automated(ctx, item))
        verdict = await self._policies.decide(ctx, policy, tuple(results))
        verdict = await with_blocklists(ctx, self._store, item, verdict)
        return await kept(ctx, self._store, item, verdict)

    async def _injected(self, ctx: Context, text: str) -> list[CheckResult]:
        """Each detector's answer. One that fails gives none, so the rule holds for a person."""
        results = []
        for detector in self._injection:
            try:
                found = await detector.detect_injection(ctx, text)
            except Exception as exc:  # noqa: BLE001 - no result holds for a person
                _log.warning("An injection detector gave no answer: %s", type(exc).__name__)
                continue
            score = max((item.score for item in found), default=0.0)
            results.append(CheckResult(
                Check.PROMPT_INJECTION, score, Severity.HIGH if found else Severity.NONE,
                str(getattr(detector, "option_id", "")),
                tuple(item.span for item in found if item.span is not None),
            ))
        return results

    async def _automated(self, ctx: Context, item: ModerationInput) -> list[CheckResult]:
        """The bot check over what the database counts. No answer holds for a person."""
        if not item.external_user_id:
            return []
        try:
            counts = await self._store.bot_signals(ctx, item.account_id, item.external_user_id)
            found = await self._bots.score_account(ctx, AccountSignals(
                item.external_user_id, None, 0, 0, 0, False, False,
                extra={name: str(value) for name, value in counts.as_extra().items()},
            ))
        except Exception as exc:  # noqa: BLE001 - no result holds for a person
            _log.warning("The bot check gave no answer: %s", type(exc).__name__)
            return []
        return [CheckResult(
            Check.BOT, found.score, Severity.HIGH if found.score else Severity.NONE,
            str(getattr(self._bots, "option_id", "")),
        )]

    async def triage_account(self, ctx: Context, signals: AccountSignals) -> ModerationVerdict:
        """Checks on the sender's account and profile: bot, impersonation, spam."""
        not_wired("moderation.incoming.account")

    async def escalation_triggers(
        self, ctx: Context, verdict: ModerationVerdict
    ) -> tuple[Check, ...]:
        """The checks in a verdict that call for a person (crisis, self-harm, threat, legal, child).

        Moderation sits below the governor, so it names checks; the governor maps them to its
        escalation triggers. A check that could not be told is not named here: the verdict's
        own action already holds it for a person.
        """
        hit = {item.check for item in verdict.results if item.severity is not Severity.NONE}
        return tuple(check for check in ESCALATIONS if check in hit)
