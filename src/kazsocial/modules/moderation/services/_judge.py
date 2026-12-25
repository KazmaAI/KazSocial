"""What the outgoing and incoming services share: asking, blocklists and keeping."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import datetime, timezone
from urllib.parse import urlsplit

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.moderation.ports import (
    Check,
    CheckResult,
    ModerationAction,
    ModerationClassifierPort,
    ModerationInput,
    ModerationRecord,
    ModerationResultId,
    ModerationStorePort,
    ModerationVerdict,
)
from kazsocial.modules.moderation.services.policies import stricter

_log = logging.getLogger(__name__)
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']{1,2048}", re.IGNORECASE)
#: An address written without a scheme: an app links it all the same.
_BARE = re.compile(
    r"(?<![\w@./:-])(?:[\w-]{1,63}\.){1,10}"
    r"(?:xn--[a-z0-9-]{2,59}|[a-z]{2,24}|السعودية|مصر|[اإ]مارات|قطر|عمان|البحرين|الاردن|فلسطين"
    r"|المغرب|تونس|الجزائر|سوريا|عراق|السودان|شبكة|موقع|عرب)"
    r"(?![\w@-])(?:[/?#][^\s<>\"']{0,2048})?", re.IGNORECASE)
#: Punctuation that ends a sentence, not the address.
_ENDING = ".,;:!?)]،؛؟"

#: Checks answered by their own detector, never by a classifier.
OWN_CHECKERS = frozenset({Check.PII_LEAK, Check.LINK_SAFETY, Check.PROMPT_INJECTION, Check.BOT,
                          Check.TURN_LIMIT})


def links_of(item_links: tuple[str, ...], text: str) -> tuple[str, ...]:
    """The links given and those written in *text*."""
    whole = [found.rstrip(_ENDING) for found in _URL.findall(text)]
    bare = [found.rstrip(_ENDING) for found in _BARE.findall(_URL.sub(" ", text))]
    return tuple(dict.fromkeys((*item_links, *whole, *bare)))


def domains_of(links: tuple[str, ...]) -> tuple[str, ...]:
    """Each link's host and the domains above it, so an entry covers its subdomains."""
    found: list[str] = []
    for link in links:
        try:
            host = urlsplit(link if "://" in link else f"//{link}").hostname or ""
        except ValueError:
            continue
        labels = host.rstrip(".").split(".")
        found.extend(".".join(labels[start:]) for start in range(len(labels) - 1))
    return tuple(dict.fromkeys(found))


async def classified(
    ctx: Context, classifiers: Sequence[ModerationClassifierPort], item: ModerationInput,
    checks: frozenset[Check],
) -> list[CheckResult]:
    """What the classifiers can tell of *checks*. One that fails tells nothing."""
    results: list[CheckResult] = []
    for classifier in classifiers:
        try:
            wanted = checks & await classifier.supported_checks(ctx)
            if wanted:
                results.extend(await classifier.classify(ctx, item, wanted))
        except Exception as exc:  # noqa: BLE001 - a missing result holds for a person
            _log.warning("A moderation classifier gave no answer: %s", type(exc).__name__)
    return results


async def with_blocklists(
    ctx: Context, store: ModerationStorePort, item: ModerationInput, verdict: ModerationVerdict,
) -> ModerationVerdict:
    """*verdict* made as strict as the lists that the text, the person or a link is on."""
    links = links_of(item.links, item.text)
    hits = await store.match_blocklists(ctx, fold(item.text), item.external_user_id, domains_of(links))
    if not hits:
        return verdict
    actions = {found.id: found.action for found in await store.blocklists(ctx)}
    found = [actions.get(hit.list_id, ModerationAction.BLOCK) for hit in hits]
    # A list of allowed sites is not a hit against anything.
    found = [one for one in found if one is not ModerationAction.ALLOW]
    if not found:
        return verdict
    action = verdict.action
    for one in found:
        action = stricter(action, one, item.stage)
    reason = Bilingual("On a blocklist", "ضمن قائمة حظر")
    return ModerationVerdict(action, verdict.results, verdict.policy_id, (*verdict.reasons, reason))


async def kept(
    ctx: Context, store: ModerationStorePort, item: ModerationInput, verdict: ModerationVerdict,
) -> ModerationVerdict:
    """Keep *verdict* when the input names its subject. A write that fails raises."""
    if item.subject_ref:
        await store.record_result(ctx, ModerationRecord(
            id=ModerationResultId(new_id()), stage=item.stage, verdict=verdict,
            at=datetime.now(timezone.utc), subject_ref=item.subject_ref,
        ))
    return verdict
