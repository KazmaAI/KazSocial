"""Moderation classifiers.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import Check, CheckResult, ModerationClassifierPort, ModerationInput


class OpenAIModeration(Adapter, ModerationClassifierPort):
    """OpenAI moderation. Stub: every method raises NotWired.

    The OpenAI Moderations endpoint (omni-moderation, text and images).
    """

    option_id = "moderation.provider.openai"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class AzureContentSafety(Adapter, ModerationClassifierPort):
    """Azure AI Content Safety. Stub: every method raises NotWired.

    Azure AI Content Safety text and image analysis, blocklists, protected material.
    """

    option_id = "moderation.provider.azure_content_safety"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class LocalClassifier(Adapter, ModerationClassifierPort):
    """Local moderation classifier. Stub: every method raises NotWired.

    Multilingual toxicity models (Detoxify multilingual and an Arabic offensive-language model) in
    process; offline images ship the weights.
    """

    option_id = "moderation.provider.local"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class PerspectiveClassifier(Adapter, ModerationClassifierPort):
    """Perspective API. Stub: every method raises NotWired.

    Jigsaw's Perspective API (Arabic supported).
    """

    option_id = "moderation.provider.perspective"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class AwsComprehendClassifier(Adapter, ModerationClassifierPort):
    """Amazon Comprehend toxicity. Stub: every method raises NotWired.

    DetectToxicContent (check its language list).
    """

    option_id = "moderation.provider.aws_comprehend"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class LlamaGuardClassifier(Adapter, ModerationClassifierPort):
    """Llama Guard. Stub: every method raises NotWired.

    Meta's Llama Guard on a self-hosted model server (vLLM or Ollama).
    """

    option_id = "moderation.provider.llama_guard"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class LexiconClassifier(Adapter, ModerationClassifierPort):
    """Profanity word lists. Stub: every method raises NotWired.

    English and Arabic profanity lists (Gulf terms included), compared on folded text, no model.
    """

    option_id = "moderation.provider.lexicon"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()


class ModelClassifier(Adapter, ModerationClassifierPort):
    """Moderation by a model. Stub: every method raises NotWired.

    The tenant's moderation route (a ChatModelPort given by wiring), with structured output and the
    text inside the data fence.
    """

    option_id = "moderation.provider.model"

    async def classify(
        self, ctx: Context, item: ModerationInput, checks: frozenset[Check]
    ) -> tuple[CheckResult, ...]:
        self._not_wired()

    async def supported_checks(self, ctx: Context) -> frozenset[Check]:
        self._not_wired()
