"""The model gateway: one door to every model, per tenant.

It speaks the model ports itself, so anything that needs a model takes a
:class:`~kazsocial.modules.models.ports.ChatModelPort` and gets the gateway. For each
call it picks the route of the request's role (per tenant, or per workspace),
checks the local-only and region rules, hides personal data from an outside
model when the tenant asks, reserves the spend against the budgets, tries the
fallbacks in order when a model fails (and tells people when a fallback
answered), and records the tokens and cost of every call.

A model call has no outward effect, so retrying it is safe; the retry policy
belongs to each provider connection.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.models.ports import (
    ChatChunk,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelProviderConfig,
    ModelProviderId,
    ModelProviderPort,
    ModelRole,
    ModelRoute,
    ModelStorePort,
    ModelTarget,
    ProviderHealth,
    RerankPort,
    RerankRequest,
    RerankScore,
    RetryPolicy,
    SpeechAudio,
    SpeechRequest,
    SpeechToTextPort,
    SpendReservationId,
    TextToSpeechPort,
    TokenUsage,
    Transcription,
    TranscriptionRequest,
    UsageGrouping,
    UsageTotal,
    Voice,
)


class ModelGateway(
    ChatModelPort, EmbeddingPort, RerankPort, SpeechToTextPort, TextToSpeechPort, ImageGenerationPort
):
    """Routes every model call of a tenant: roles, fallbacks, policies, budgets and accounting."""

    def __init__(self, store: ModelStorePort, providers: Mapping[ModelProviderId, ModelProviderPort]) -> None:
        self._store = store
        self._providers = providers

    # -- the model ports, routed -------------------------------------------

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        """One answer from the role's route, with fallbacks, budgets and accounting."""
        not_wired("model.gateway.complete")

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        """The answer piece by piece; a fallback is tried only before the first piece."""
        not_wired("model.streaming")

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        """Input tokens, from the provider or a local tokenizer."""
        not_wired("model.token_counting")

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        """Vectors from the embeddings route."""
        not_wired("model.gateway.embed")

    async def rerank(self, ctx: Context, request: RerankRequest) -> tuple[RerankScore, ...]:
        """Scores from the reranking route."""
        not_wired("model.gateway.rerank")

    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        """Text from the speech-to-text route."""
        not_wired("model.gateway.transcribe")

    async def synthesise(self, ctx: Context, request: SpeechRequest) -> SpeechAudio:
        """Speech from the text-to-speech route."""
        not_wired("model.gateway.speech")

    async def list_voices(self, ctx: Context, language: str | None) -> tuple[Voice, ...]:
        """The voices of the text-to-speech route."""
        not_wired("model.gateway.speech")

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        """Pictures from the image-generation route."""
        not_wired("model.gateway.images")

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        """An edited picture from the image-generation route."""
        not_wired("model.gateway.images")

    # -- routing ------------------------------------------------------------

    async def resolve_route(
        self, ctx: Context, role: ModelRole, workspace_id: WorkspaceId | None
    ) -> ModelRoute:
        """The route for *role*: the workspace's own, else the tenant's."""
        not_wired("model.routing")

    async def call_with_fallbacks(
        self, ctx: Context, route: ModelRoute, request: ChatRequest
    ) -> ChatResponse:
        """Try the primary target, then each fallback in order, on a failure the policy allows."""
        not_wired("model.routing.fallbacks")

    async def notify_fallback(self, ctx: Context, route: ModelRoute, used: ModelTarget, reason: str) -> None:
        """Write ``model.fallback_used`` and tell the people who watch the tenant's models."""
        not_wired("model.routing.fallback_notice")

    async def test_route(self, ctx: Context, role: ModelRole) -> ChatResponse:
        """A short call down a route, for the settings page's test button."""
        not_wired("model.routing.test")

    # -- policies -----------------------------------------------------------

    async def local_only(self, ctx: Context) -> bool:
        """Whether the tenant allows only models on its own servers (no outside model at all)."""
        not_wired("model.policy.local_only")

    async def enforce_residency(self, ctx: Context, provider: ModelProviderConfig) -> None:
        """Refuse, before any call, a provider outside the tenant's processing regions."""
        not_wired("model.policy.residency")

    async def redact_for_outside(self, ctx: Context, request: ChatRequest) -> ChatRequest:
        """*request* with personal data hidden, when it goes to a hosted provider and the tenant asks."""
        not_wired("model.policy.pii_redaction")

    async def apply_cache_hints(self, ctx: Context, request: ChatRequest) -> ChatRequest:
        """Mark the stable head of the prompt for the provider's prompt cache."""
        not_wired("model.prompt_caching")

    async def validate_structured(
        self, ctx: Context, request: ChatRequest, response: ChatResponse
    ) -> ChatResponse:
        """Check an answer against the asked JSON schema; ask once more on a mismatch."""
        not_wired("model.structured_output")

    async def retry_policy(self, ctx: Context, provider_id: ModelProviderId) -> RetryPolicy:
        """How calls to one provider connection are retried."""
        not_wired("model.retry_policy")

    async def breaker_open(self, ctx: Context, provider_id: ModelProviderId) -> bool:
        """Whether a failing provider is skipped for now (the circuit breaker)."""
        not_wired("model.circuit_breaker")

    async def provider_health(self, ctx: Context) -> Mapping[ModelProviderId, ProviderHealth]:
        """The health of every provider connection of the tenant."""
        not_wired("model.health")

    # -- budgets and accounting -------------------------------------------

    async def reserve_budget(
        self, ctx: Context, role: ModelRole | None, estimate_micros: int
    ) -> SpendReservationId:
        """Hold the estimated spend against every budget that applies, or refuse before the call."""
        not_wired("model.budgets")

    async def price(self, ctx: Context, target: ModelTarget, usage: TokenUsage) -> int:
        """What *usage* on *target* cost, in micro-units of the tenant's currency."""
        not_wired("model.pricing")

    async def settle(
        self,
        ctx: Context,
        reservation_id: SpendReservationId,
        target: ModelTarget,
        usage: TokenUsage,
        role: ModelRole | None,
    ) -> None:
        """Record the call's tokens and cost (``model_usage``) and release the reservation."""
        not_wired("model.accounting")

    async def usage_report(
        self, ctx: Context, start: datetime, end: datetime, group_by: UsageGrouping
    ) -> tuple[UsageTotal, ...]:
        """Tokens and cost between *start* and *end*."""
        not_wired("model.usage_report")
