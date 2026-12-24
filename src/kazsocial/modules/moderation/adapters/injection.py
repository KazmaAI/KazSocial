"""Prompt-injection detectors.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import InjectionDetectorPort, InjectionFinding


class HeuristicInjectionDetector(Adapter, InjectionDetectorPort):
    """Injection patterns. Stub: every method raises NotWired.

    Override phrases in English and Arabic, hidden and tag characters, encodings, fence imitation;
    port from Kazma's safety/prompt_fence.py (is_override_delta, filter_injection).
    """

    option_id = "moderation.injection.heuristic"

    async def detect_injection(self, ctx: Context, text: str) -> tuple[InjectionFinding, ...]:
        self._not_wired()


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
