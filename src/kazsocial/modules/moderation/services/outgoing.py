"""Checking outgoing drafts: before a person sees them, and again before they are published."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.moderation.ports import (
    Check,
    CheckResult,
    LinkSafetyPort,
    ModerationAction,
    ModerationClassifierPort,
    ModerationInput,
    ModerationStage,
    ModerationStorePort,
    ModerationVerdict,
    PiiDetectorPort,
    Severity,
)
from kazsocial.modules.moderation.services._judge import (
    OWN_CHECKERS, classified, kept, links_of, with_blocklists,
)
from kazsocial.modules.moderation.services.policies import ModerationPolicyService, stricter

_log = logging.getLogger(__name__)


def _found(check: Check, found: bool, provider: object, spans=()) -> CheckResult:
    return CheckResult(
        check, 1.0 if found else 0.0, Severity.HIGH if found else Severity.NONE,
        str(getattr(provider, "option_id", "")), tuple(spans),
    )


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
        return await self._check(ctx, replace(item, stage=ModerationStage.OUTGOING_DRAFT))

    async def check_before_publish(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """The same checks on the final text, after a person's edits."""
        return await self._check(ctx, replace(item, stage=ModerationStage.BEFORE_PUBLISH))

    async def redact_personal_data(self, ctx: Context, text: str, language: str | None) -> str:
        """*text* with personal data a reply must not repeat replaced."""
        return await self._pii.redact(ctx, text, language)

    async def _check(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        policy = await self._policies.policy_for(ctx, item.stage, item.account_id)
        checks = frozenset(rule.check for rule in policy.rules)
        results = await classified(ctx, self._classifiers, item, checks - OWN_CHECKERS)
        if Check.PII_LEAK in checks:
            try:
                found = await self._pii.find_pii(ctx, item.text, item.language)
                results.append(_found(
                    Check.PII_LEAK, bool(found), self._pii, (part.span for part in found)))
            except Exception as exc:  # noqa: BLE001 - no result holds for a person
                _log.warning("The personal data detector gave no answer: %s", type(exc).__name__)
        if Check.LINK_SAFETY in checks:
            urls = links_of(item.links, item.text)
            try:
                verdicts = await self._links.check_links(ctx, urls) if urls else ()
                if len(verdicts) == len(urls):
                    results.append(_found(
                        Check.LINK_SAFETY, any(part.safe is not True for part in verdicts),
                        self._links))
            except Exception as exc:  # noqa: BLE001 - no result holds for a person
                _log.warning("The link checker gave no answer: %s", type(exc).__name__)
        verdict = await self._policies.decide(ctx, policy, tuple(results))
        if item.media and policy.rules:
            # Nothing here can look at a picture or a recording.
            verdict = ModerationVerdict(
                stricter(verdict.action, ModerationAction.REQUIRE_APPROVAL), verdict.results,
                verdict.policy_id,
                (*verdict.reasons, Bilingual("Attachments were not checked", "لم تُفحص المرفقات")),
            )
        verdict = await with_blocklists(ctx, self._store, item, verdict)
        return await kept(ctx, self._store, item, verdict)
