"""The model gateway: one door to every model, per tenant.

It speaks the model ports itself, so anything that needs a model takes a
:class:`~kazsocial.modules.models.ports.ChatModelPort` and gets the gateway. For each
call it picks the route of the request's role (per tenant, or per workspace),
checks the local-only and region rules, hides personal data from an outside
model when the tenant asks, reserves the spend against the budgets, tries the
fallbacks in order when a model fails (and tells people when a fallback
answered), and records the tokens and cost of every call.

A model call publishes nothing, so it may be made again, within the caller's
time (``timeout_s``, else 60 seconds) and the budgets: each attempt holds its own
estimate, and one whose answer was lost is counted at that estimate. The retry
policy belongs to each provider connection. A refusal or a cut-off answer is an
answer: it is not sent to another model.

The organisation's rules on where its text may go come from ``policy``. With no
reader, only local models are asked. Hiding personal data is not wired, so an
organisation that asks for it has no outside model asked. A price is the
organisation's own, in a provider's ``extra["price:<model>"]``: a JSON object
of ``currency``, ``input_per_mtok``, ``output_per_mtok`` and, optionally,
``cached_input_per_mtok`` and ``cache_write_per_mtok``, in micro-units.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError,
    DeliveryNotStarted,
    DeliveryUnknown,
    NotWired,
    QuotaExceeded,
    RefusedBeforeEffect,
    not_wired,
)
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.models.ports import (
    BudgetAction,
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
    ProviderKind,
    ModelUsageRecord,
    ModelRoute,
    ModelStorePort,
    ModelTarget,
    ProviderHealth,
    RerankPort,
    RerankRequest,
    RerankScore,
    ReasoningLevel,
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

_LOG = logging.getLogger("kazsocial.models")
_TIME_BUDGET_S = 60.0


@dataclass(frozen=True, slots=True)
class ModelPolicy:
    """Where one organisation lets its text go."""

    local_only: bool = False
    #: Processing regions an outside model may be in; empty means any.
    regions: frozenset[str] = frozenset()
    redact_pii: bool = False


@dataclass(frozen=True, slots=True)
class _Rates:
    currency: str
    input: int
    output: int
    cached: int
    cache_write: int

    def cost(self, usage: TokenUsage) -> int:
        plain = max(usage.input_tokens - usage.cached_input_tokens - usage.cache_write_tokens, 0)
        total = (plain * self.input + usage.cached_input_tokens * self.cached
                 + usage.cache_write_tokens * self.cache_write + usage.output_tokens * self.output)
        return (total + 999_999) // 1_000_000


def _rates(config: ModelProviderConfig, model: str) -> _Rates | None:
    """The organisation's price of *model* on this connection, or None."""
    given = config.extra.get(f"price:{model}")
    if given is None:
        return None
    try:
        found = json.loads(given)
        currency = found["currency"]
        inp = found["input_per_mtok"]
        rates = (inp, found["output_per_mtok"], found.get("cached_input_per_mtok", inp),
                 found.get("cache_write_per_mtok", inp))
        if not isinstance(currency, str) or any(type(r) is not int or r < 0 for r in rates):
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ConfigError("A model's price is not valid. سعر أحد النماذج غير صحيح.") from None
    return _Rates(currency, *rates)


def _refuse(english: str, arabic: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{english} {arabic}", reason=reason)


def _input_bound(request: ChatRequest) -> int:
    """No fewer than the input tokens: a token is at least one byte of UTF-8."""
    texts = [part.text for message in request.messages for part in message.parts]
    texts += [call.arguments_json + call.name for m in request.messages for call in m.tool_calls]
    texts += [t.name + t.description + json.dumps(dict(t.parameters)) for t in request.tools]
    if request.response_format.schema:
        texts.append(json.dumps(dict(request.response_format.schema)))
    return sum(len(text.encode("utf-8")) for text in texts) + 16 * len(request.messages)


def _delay(policy: RetryPolicy, failure: Exception, attempt: int) -> float | None:
    """Seconds to wait before this connection is asked again, or None for never."""
    if attempt >= policy.max_attempts:
        return None
    wait = min(policy.max_delay_s, policy.base_delay_s * 2 ** (attempt - 1))
    if isinstance(failure, DeliveryUnknown):
        return wait if policy.retry_on_timeout and policy.retry_on_server_error else None
    if isinstance(failure, DeliveryNotStarted):
        return wait if policy.retry_on_server_error else None
    reason = getattr(failure, "reason", None)
    if not ((reason == "rate_limited" and policy.retry_on_rate_limit)
            or (reason == "server_error" and policy.retry_on_server_error)):
        return None
    not_before = getattr(failure, "not_before", None)
    if not_before is not None:  # never earlier than the provider said
        wait = max(wait, (not_before - datetime.now(timezone.utc)).total_seconds())
    return wait


class ModelGateway(
    ChatModelPort, EmbeddingPort, RerankPort, SpeechToTextPort, TextToSpeechPort, ImageGenerationPort
):
    """Routes every model call of a tenant: roles, fallbacks, policies, budgets and accounting."""

    def __init__(
        self,
        store: ModelStorePort,
        providers: Mapping[ModelProviderId, ModelProviderPort],
        *,
        policy: Callable[[Context], Awaitable[ModelPolicy]] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._store = store
        self._providers = providers
        self._policy = policy
        self._clock = clock
        self._sleep = sleep

    # -- the model ports, routed -------------------------------------------

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        """One answer from the role's route, with fallbacks, budgets and accounting."""
        if request.role is None:
            raise _refuse("A model request names its role.", "يحدّد طلب النموذج دوره.", "no_role")
        route = await self.resolve_route(ctx, request.role, ctx.workspace_id)
        return await self.call_with_fallbacks(ctx, route, request)

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        """The answer piece by piece; a fallback is tried only before the first piece."""
        not_wired("model.streaming")

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        """Input tokens, from the provider or a local tokenizer."""
        not_wired("model.token_counting")

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        """Vectors from the embeddings route."""
        route = await self.resolve_route(ctx, ModelRole.EMBEDDINGS, ctx.workspace_id)
        primary = replace(route.primary, model=request.model or route.primary.model)
        # Another model's vectors cannot be compared, so only the same model stands in.
        same = tuple(t for t in route.fallbacks if t.model == primary.model)

        async def call(adapter, model: str, left: float):
            # The port gives an embedding no timeout; the adapter's own applies.
            return await asyncio.wait_for(adapter.embed(ctx, replace(request, model=model)), left)

        tokens = sum(len(text.encode("utf-8")) for text in request.texts)
        return await self._ask(
            ctx, replace(route, primary=primary, fallbacks=same), None, tokens, 0, call,
        )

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
        for scope in (workspace_id, None) if workspace_id else (None,):
            for route in await self._store.routes(ctx, scope):
                if route.role is role:
                    return route
        raise _refuse("No model is set for this job.", "لم يُضبط نموذج لهذه المهمة.", "no_route")

    async def call_with_fallbacks(
        self, ctx: Context, route: ModelRoute, request: ChatRequest
    ) -> ChatResponse:
        """Try the primary target, then each fallback in order, on a failure the policy allows."""
        asked = replace(
            request,
            temperature=route.temperature if request.temperature is None else request.temperature,
            max_output_tokens=request.max_output_tokens or route.max_output_tokens,
            reasoning=route.reasoning if request.reasoning is ReasoningLevel.OFF else request.reasoning,
        )
        if request.model:
            route = replace(route, primary=replace(route.primary, model=request.model))

        async def call(adapter, model: str, left: float):
            return await adapter.complete(ctx, replace(asked, model=model, timeout_s=left))

        return await self._ask(
            ctx, route, request.timeout_s, _input_bound(asked), asked.max_output_tokens, call,
        )

    async def notify_fallback(self, ctx: Context, route: ModelRoute, used: ModelTarget, reason: str) -> None:
        """Write ``model.fallback_used`` and tell the people who watch the tenant's models."""
        await self._store.write_event(  # type: ignore[attr-defined]
            ctx, "model.fallback_used", "model_route", str(route.id),
            {"role": route.role.value, "provider_id": str(used.provider_id), "model": used.model,
             "reason": reason},
        )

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
        return (await self._connection(ctx, provider_id)).retry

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
        return await self._store.reserve_spend(ctx, role, estimate_micros)

    async def price(self, ctx: Context, target: ModelTarget, usage: TokenUsage) -> int | None:
        """What *usage* on *target* cost, in micro-units of the tenant's currency; None if unknown."""
        rates = _rates(await self._connection(ctx, target.provider_id), target.model)
        return None if rates is None else rates.cost(usage)

    async def settle(
        self,
        ctx: Context,
        reservation_id: SpendReservationId,
        target: ModelTarget,
        usage: TokenUsage,
        role: ModelRole | None,
        *,
        fallback_from: ModelTarget | None = None,
        latency_ms: int | None = None,
    ) -> None:
        """Record the call's tokens and cost (``model_usage``) and release the reservation."""
        rates = _rates(await self._connection(ctx, target.provider_id), target.model)
        cost = None if rates is None else rates.cost(usage)  # unknown, never free
        await self._store.settle_spend(ctx, reservation_id, cost or 0)
        await self._store.record_usage(ctx, ModelUsageRecord(
            provider_id=target.provider_id, model=target.model, usage=usage, cost_micros=cost,
            currency=rates.currency if rates else "USD", at=datetime.now(timezone.utc), role=role,
            fallback_from=fallback_from, latency_ms=latency_ms,
        ))

    async def usage_report(
        self, ctx: Context, start: datetime, end: datetime, group_by: UsageGrouping
    ) -> tuple[UsageTotal, ...]:
        """Tokens and cost between *start* and *end*."""
        if start >= end:
            raise _refuse("The period is not valid.", "الفترة غير صحيحة.", "report_period")
        return await self._store.usage_totals(ctx, start, end, group_by)

    # -- one routed call ------------------------------------------------------

    async def _connection(self, ctx: Context, provider_id: ModelProviderId) -> ModelProviderConfig:
        for config in await self._store.providers(ctx):
            if config.id == provider_id:
                return config
        raise _refuse("There is no such model provider.", "لا يوجد هذا المزوّد.", "no_provider")

    def _reach(self, config: ModelProviderConfig, adapter: object, policy: ModelPolicy) -> None:
        """Refuse, before any call, a connection this organisation's text may not reach."""
        if not config.enabled:
            raise _refuse("The model provider is switched off.", "مزوّد النموذج متوقف.",
                          "provider_disabled")
        if adapter is None:
            raise ConfigError("The model provider is not connected. مزوّد النموذج غير موصول.")
        # Local is proven by the adapter refusing public addresses, not by a label.
        local = (config.kind is not ProviderKind.HOSTED
                 and bool(getattr(adapter, "config", {}).get("local_only")))
        if local:
            return
        if policy.local_only:
            raise _refuse("Only local models are allowed.", "لا يُسمح إلا بالنماذج المحلية.",
                          "local_only")
        if policy.redact_pii:
            raise _refuse("Personal data cannot yet be hidden from an outside model.",
                          "لا يمكن بعد إخفاء البيانات الشخصية عن نموذج خارجي.", "pii_redaction")
        if policy.regions and config.region not in policy.regions:
            raise _refuse("The model is outside the processing regions.",
                          "النموذج خارج مناطق المعالجة.", "residency")

    async def _estimate(
        self, ctx: Context, config: ModelProviderConfig, model: str, role: ModelRole,
        input_tokens: int, output_tokens: int | None,
    ) -> tuple[int, str]:
        """What to hold for one attempt, and its currency. No price under a limit refuses."""
        rates = _rates(config, model)
        limits = [
            b for b in await self._store.budgets(ctx)
            if b.action is not BudgetAction.WARN
            and b.workspace_id in (None, ctx.workspace_id) and b.role in (None, role)
        ]
        if rates is None:
            if limits and config.kind is ProviderKind.HOSTED:
                raise _refuse("The model has no price, so the budget cannot hold.",
                              "لا سعر للنموذج، فلا يمكن ضبط الميزانية.", "model_price")
            return 0, "USD"
        if any(b.currency != rates.currency for b in limits):
            raise _refuse("The price and the budget differ in currency.",
                          "عملة السعر تخالف عملة الميزانية.", "model_currency")
        if limits and rates.output and output_tokens is None:
            raise _refuse("Set the most tokens an answer may have.",
                          "حدّد الحد الأقصى لرموز الإجابة.", "model_max_tokens")
        usage = TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens or 0)
        return rates.cost(usage), rates.currency

    async def _ask(
        self, ctx: Context, route: ModelRoute, timeout_s: float | None, input_tokens: int,
        output_tokens: int | None, call: Callable[[object, str, float], Awaitable],
    ):
        """The route's targets in order, each with its retries, inside one deadline."""
        deadline = self._clock() + (timeout_s or _TIME_BUDGET_S)
        policy = await self._policy(ctx) if self._policy else ModelPolicy(local_only=True)
        connections = {c.id: c for c in await self._store.providers(ctx)}
        last: Exception = _refuse("No model could be asked.", "تعذّر سؤال أي نموذج.", "no_provider")
        for index, target in enumerate((route.primary, *route.fallbacks)):
            config = connections.get(target.provider_id)
            adapter = self._providers.get(target.provider_id)
            if config is None:
                continue
            try:
                self._reach(config, adapter, policy)
                estimate, currency = await self._estimate(
                    ctx, config, target.model, route.role, input_tokens, output_tokens,
                )
            except (RefusedBeforeEffect, ConfigError) as exc:
                last = exc
                continue
            attempt = 0
            while True:
                attempt += 1
                left = deadline - self._clock()
                if left <= 0:
                    raise last
                try:
                    held = await self.reserve_budget(ctx, route.role, estimate)
                except QuotaExceeded as exc:
                    if exc.quota != "model_budget.fallback_cheaper":
                        raise
                    last = exc
                    break  # a cheaper target may still fit
                started = self._clock()
                try:
                    result = await call(adapter, target.model, left)
                except (DeliveryUnknown, TimeoutError) as exc:
                    await self._lost(ctx, held, config, target, route.role, estimate, currency)
                    last = exc if isinstance(exc, DeliveryUnknown) else DeliveryUnknown(
                        "The model did not answer in time. لم يجب النموذج في الوقت.")
                except (RefusedBeforeEffect, ConfigError, NotWired) as exc:
                    await self._book(self._store.settle_spend(ctx, held, 0))
                    last = exc
                except BaseException:
                    # What the provider did is not known, so the estimate counts.
                    await self._lost(ctx, held, config, target, route.role, estimate, currency)
                    raise
                else:
                    used_fallback = index > 0
                    used = result.usage
                    if estimate and not (used.input_tokens or used.output_tokens):
                        # A priced answer with no count is not free.
                        await self._lost(ctx, held, config, target, route.role, estimate, currency)
                    else:
                        await self._book(self.settle(
                            ctx, held, target, used, route.role,
                            fallback_from=route.primary if used_fallback else None,
                            latency_ms=int((self._clock() - started) * 1000),
                        ))
                    if used_fallback and route.notify_on_fallback:
                        reason = getattr(last, "reason", None) or getattr(last, "code", "failed")
                        await self._book(self.notify_fallback(ctx, route, target, str(reason)))
                    return result
                wait = _delay(config.retry, last, attempt)
                if wait is None or wait >= deadline - self._clock():
                    break
                await self._sleep(wait)
        raise last

    async def _lost(
        self, ctx: Context, held: SpendReservationId, config: ModelProviderConfig,
        target: ModelTarget, role: ModelRole, estimate: int, currency: str,
    ) -> None:
        """A call that may have been billed: the estimate is spent and recorded."""
        await self._book(self._store.settle_spend(ctx, held, estimate))
        await self._book(self._store.record_usage(ctx, ModelUsageRecord(
            provider_id=target.provider_id, model=target.model, usage=TokenUsage(),
            cost_micros=estimate if _rates(config, target.model) else None, currency=currency,
            at=datetime.now(timezone.utc), role=role,
        )))

    async def _book(self, write: Awaitable[None]) -> None:
        """Bookkeeping after a call. A failed write does not lose the answer already paid for;

        its reservation stays held and keeps counting against the budget.
        """
        try:
            await write
        except Exception as exc:  # noqa: BLE001 - named in the log, never its text
            _LOG.error("model bookkeeping failed: %s", type(exc).__name__)
