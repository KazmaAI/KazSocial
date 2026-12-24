"""Sentiment readers, English and Arabic.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.analytics.ports import SentimentPort, SentimentReading
from kazsocial.kernel.base import Adapter


class LocalSentiment(Adapter, SentimentPort):
    """Local sentiment model. Stub: every method raises NotWired.

    CAMeLBERT sentiment for Arabic and a multilingual model for English, in process.
    """

    option_id = "analytics.sentiment.local"

    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        self._not_wired()


class AzureLanguageSentiment(Adapter, SentimentPort):
    """Azure AI Language sentiment. Stub: every method raises NotWired.

    Sentiment analysis with opinion mining (Arabic supported).
    """

    option_id = "analytics.sentiment.azure"

    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        self._not_wired()


class AwsComprehendSentiment(Adapter, SentimentPort):
    """Amazon Comprehend sentiment. Stub: every method raises NotWired.

    BatchDetectSentiment (Arabic supported).
    """

    option_id = "analytics.sentiment.aws"

    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        self._not_wired()


class GoogleNaturalLanguageSentiment(Adapter, SentimentPort):
    """Google Natural Language sentiment. Stub: every method raises NotWired.

    analyzeSentiment (Arabic supported).
    """

    option_id = "analytics.sentiment.google"

    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        self._not_wired()


class ModelSentiment(Adapter, SentimentPort):
    """Sentiment by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring).
    """

    option_id = "analytics.sentiment.model"

    async def score_sentiment(
        self, ctx: Context, texts: tuple[str, ...], language: str | None
    ) -> tuple[SentimentReading, ...]:
        self._not_wired()
