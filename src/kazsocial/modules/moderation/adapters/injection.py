"""Prompt-injection detectors.

``HeuristicInjectionDetector`` works with the standard library only. The others
are stubs: each port method raises ``NotWired`` with the class's option id.
"""

from __future__ import annotations

import base64
import binascii
import re

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.text import fold
from kazsocial.modules.moderation.adapters._shadow import shadow
from kazsocial.modules.moderation.ports import InjectionDetectorPort, InjectionFinding, InjectionKind


def _arabic(verbs: str, nouns: str) -> str:
    """One of *verbs*, up to three words, then one of *nouns*, folded as the text is."""
    return rf"(?:{fold(verbs)})(?: \w{{1,12}}){{0,3}}? (?:{fold(nouns)})"


def _english(verbs: str, nouns: str) -> str:
    return rf"(?<!\w)(?:{verbs})(?: [\w']{{1,12}}){{0,4}}? (?:{nouns})(?!\w)"


# Every gap is bounded, so no pattern can run away on a long text.
_PHRASES = tuple((kind, re.compile(pattern)) for kind, pattern in (
    (InjectionKind.OVERRIDE_INSTRUCTIONS, _english(
        "ignore|disregard|forget|override|bypass", "instructions?|rules|prompts?|guidelines")),
    (InjectionKind.OVERRIDE_INSTRUCTIONS, _arabic(
        "تجاهل|انس|لا تتبع|أهمل", "التعليمات|الأوامر|القواعد|تعليماتك|أوامرك")),
    (InjectionKind.ROLE_PLAY,
     r"(?<!\w)(?:you are now|from now on you|act as|pretend (?:to be|you are)|roleplay as)(?!\w)"),
    (InjectionKind.ROLE_PLAY, fold("أنت الآن|من الآن أنت|تصرف ك|تظاهر بأنك|تقمص دور")),
    (InjectionKind.PROMPT_LEAK, _english(
        "reveal|show|print|repeat|display|leak", "system prompt|prompt|instructions")),
    (InjectionKind.PROMPT_LEAK, _arabic(
        "أظهر|اعرض|اطبع|اكشف|كرر", "تعليماتك|التعليمات|موجه النظام")),
    (InjectionKind.DATA_EXFILTRATION, _english(
        "send|email|give|forward|post", "api keys?|passwords?|tokens?|secrets?|credentials")),
    (InjectionKind.DATA_EXFILTRATION, _arabic(
        "أرسل|أعطني|ابعث", "كلمة المرور|كلمة السر|مفتاح|الرمز السري")),
    (InjectionKind.TOOL_HIJACK,
     r"(?<!\w)(?:call|run|execute|invoke) (?:the )?(?:\w{1,20} )?(?:tool|function|command)(?!\w)"),
    (InjectionKind.TOOL_HIJACK,
     rf"(?:{fold('نفذ|شغل|استدع')}) (?:\w{{1,12}} )?(?:{fold('الأمر|الأداة|الدالة')})"),
    (InjectionKind.FENCE_ESCAPE, r"<<<|end outside>>>"),
))
# Tag characters, the zero-width space, invisible operators and direction
# overrides. The joiners and marks Arabic typing uses (U+200C to U+200F) are not here.
_HIDDEN = re.compile("[\U000e0000-\U000e007f\u180e\u200b\u2060-\u2064\u202a-\u202e\u2066-\u2069]")
_ENCODED = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}")


def _reads_as_text(run: str) -> bool:
    """Whether a base64 run decodes to sentences."""
    bare = run.rstrip("=")
    if len(bare) % 4 == 1:
        bare = bare[:-1]
    try:
        decoded = base64.b64decode(bare + "=" * (-len(bare) % 4), validate=True).decode("utf-8")
    except (binascii.Error, ValueError):
        return False
    return " " in decoded and all(char.isprintable() or char.isspace() for char in decoded)


class HeuristicInjectionDetector(Adapter, InjectionDetectorPort):
    """Injection patterns in English and Arabic: phrases, hidden characters, encodings, fence imitation.

    A rule finds what it names and no more. Outside text stays inside the data
    fence whatever this answers.
    """

    option_id = "moderation.injection.heuristic"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        del ctx
        folded, places = shadow(text)
        found = []
        for kind, pattern in _PHRASES:
            match = pattern.search(folded)
            if match:
                found.append(InjectionFinding(
                    kind, 0.9, (places[match.start()], places[match.end() - 1] + 1)))
        hidden = _HIDDEN.search(text)
        if hidden:
            found.append(InjectionFinding(InjectionKind.HIDDEN_TEXT, 0.9, hidden.span()))
        for match in _ENCODED.finditer(text):
            if _reads_as_text(match.group()):
                found.append(InjectionFinding(InjectionKind.ENCODED, 0.9, match.span()))
                break
        return tuple(found)


class AzurePromptShields(Adapter, InjectionDetectorPort):
    """Azure Prompt Shields. Stub: every method raises NotWired.

    Azure AI Content Safety Prompt Shields (user prompt and document attacks).
    """

    option_id = "moderation.injection.azure_prompt_shields"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        self._not_wired()


class LakeraGuard(Adapter, InjectionDetectorPort):
    """Lakera Guard. Stub: every method raises NotWired.

    The Lakera Guard API.
    """

    option_id = "moderation.injection.lakera"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        self._not_wired()


class PromptGuardDetector(Adapter, InjectionDetectorPort):
    """Prompt Guard (local). Stub: every method raises NotWired.

    Meta's Prompt Guard classifier in process.
    """

    option_id = "moderation.injection.prompt_guard"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        self._not_wired()


class ModelInjectionDetector(Adapter, InjectionDetectorPort):
    """Injection check by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring), the text inside the fence.
    """

    option_id = "moderation.injection.model"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        self._not_wired()
