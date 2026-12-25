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

#: How many texts' detector answers are remembered.
_REMEMBERED = 512


def _found(check: Check, found: bool, provider: object, spans=()) -> CheckResult:
    return CheckResult(
        check, 1.0 if found else 0.0, Severity.HIGH if found else Severity.NONE,
        str(getattr(provider, "option_id", "")), tuple(spans),
    )


#: What Google's terms ask to be said beside a warning from Web Risk.
_ADVISORY = Bilingual(
    "Google Web Risk lists a link as unsafe. Google cannot guarantee that its information is "
    "complete or free of errors.",
    "تصنّف خدمة Google Web Risk أحد الروابط غير آمن، ولا تضمن Google اكتمال معلوماتها أو خلوّها "
    "من الأخطاء.")


def _refusal(provider: object, refused) -> CheckResult:
    """A refused link. CRITICAL marks it, so the policy's action cannot soften it."""
    web_risk = any(name.startswith("web_risk:") for part in refused for name in part.categories)
    return CheckResult(
        Check.LINK_SAFETY, 1.0, Severity.CRITICAL, str(getattr(provider, "option_id", "")),
        explanation=f"{_ADVISORY.en} {_ADVISORY.ar}" if web_risk else "",
    )


def _refused_links(item: ModerationInput, verdict: ModerationVerdict) -> ModerationVerdict:
    """A refused link refuses the text, whatever the rule says."""
    refused = [part for part in verdict.results
               if part.check is Check.LINK_SAFETY and part.severity is Severity.CRITICAL]
    if not refused:
        return verdict
    reasons = (*verdict.reasons, _ADVISORY) if any(p.explanation for p in refused) else verdict.reasons
    return ModerationVerdict(
        stricter(verdict.action, ModerationAction.BLOCK, item.stage),
        verdict.results, verdict.policy_id, reasons)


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
        self._answers: dict[tuple, tuple[CheckResult, ...]] = {}

    async def check_draft(self, ctx: Context, item: ModerationInput) -> ModerationVerdict:
        """Every outgoing check of the policy; the verdict is kept with the draft."""
        return await self._check(ctx, replace(item, stage=ModerationStage.OUTGOING_DRAFT))

    async def check_before_publish(
        self, ctx: Context, item: ModerationInput, *, models: bool = True,
    ) -> ModerationVerdict:
        """The same checks on the final text, after a person's edits.

        With ``models`` False no detector or model is asked: the answers last
        given for exactly this text are used, and the policy, its thresholds and
        the blocklists are read as they are now.
        """
        return await self._check(
            ctx, replace(item, stage=ModerationStage.BEFORE_PUBLISH), models=models)

    async def try_text(self, ctx: Context, text: str, language: str | None = None) -> ModerationVerdict:
        """What the outgoing checks would say of *text*. Nothing is kept or sent."""
        ctx.require("moderation.view")
        return await self._check(
            ctx, ModerationInput(ModerationStage.OUTGOING_DRAFT, text, language=language))

    async def redact_personal_data(self, ctx: Context, text: str, language: str | None) -> str:
        """*text* with personal data a reply must not repeat replaced."""
        return await self._pii.redact(ctx, text, language)

    async def _check(
        self, ctx: Context, item: ModerationInput, *, models: bool = True,
    ) -> ModerationVerdict:
        policy = await self._policies.policy_for(ctx, item.stage, item.account_id)
        checks = frozenset(rule.check for rule in policy.rules)
        key = (ctx.tenant_id, item.stage, item.text, item.language, item.context, item.links,
               item.by_agent, checks)
        if models:
            results = await self._detected(ctx, item, checks)
            if len(self._answers) >= _REMEMBERED:
                self._answers.pop(next(iter(self._answers)))
            self._answers[key] = results
        else:
            results = self._answers.get(key, ())
        verdict = await self._policies.decide(ctx, policy, results)
        if item.media and policy.rules:
            # Nothing here can look at a picture or a recording.
            verdict = ModerationVerdict(
                stricter(verdict.action, ModerationAction.REQUIRE_APPROVAL, item.stage),
                verdict.results, verdict.policy_id,
                (*verdict.reasons, Bilingual("Attachments were not checked", "لم تُفحص المرفقات")),
            )
        verdict = _refused_links(item, verdict)
        verdict = await with_blocklists(ctx, self._store, item, verdict)
        return await kept(ctx, self._store, item, verdict)

    async def _detected(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check],
    ) -> tuple[CheckResult, ...]:
        """What the classifiers and detectors can tell. One that fails tells nothing."""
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
                verdicts = await self._links.check_links(
                    ctx, urls, by_agent=item.by_agent) if urls else ()
                if len(verdicts) == len(urls):
                    refused = [part for part in verdicts if part.safe is False]
                    if refused:
                        results.append(_refusal(self._links, refused))
                    elif all(part.safe is True for part in verdicts):
                        results.append(_found(Check.LINK_SAFETY, False, self._links))
                    # Otherwise not known: with no result the rule asks a person.
            except Exception as exc:  # noqa: BLE001 - no result holds for a person
                _log.warning("The link checker gave no answer: %s", type(exc).__name__)
        return tuple(results)
