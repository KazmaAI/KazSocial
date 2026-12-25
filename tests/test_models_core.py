"""The first model providers, the model store and the gateway.

No network, no database, no outside service: a recorded HTTP client, a made-up
vault, a store in memory and a session that records SQL.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import (
    ConfigError,
    DeliveryNotStarted,
    DeliveryUnknown,
    QuotaExceeded,
    RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.models.adapters.anthropic import AnthropicProvider
from kazsocial.modules.models.adapters.google_gemini import GeminiProvider
from kazsocial.modules.models.adapters.openai_compatible import OpenAICompatibleProvider
from kazsocial.modules.models.adapters.store import PostgresModelStore
from kazsocial.modules.models.ports import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ContentPart,
    EmbeddingRequest,
    FinishReason,
    MessageRole,
    ModelBudget,
    ModelBudgetId,
    BudgetAction,
    BudgetPeriod,
    ModelProviderConfig,
    ModelProviderId,
    ModelRole,
    ModelRoute,
    ModelRouteId,
    ModelTarget,
    PartKind,
    ProviderKind,
    ResponseFormat,
    ResponseFormatKind,
    RetryPolicy,
    SpendReservationId,
    TokenUsage,
    ToolCallRequest,
    ToolSchema,
)
from kazsocial.modules.models.services.model_gateway import ModelGateway, ModelPolicy
from kazsocial.modules.security.ports import OutboundResponse, SecretValue

KEY = "made-up-model-key-0001"
REF = "secret://00000000-0000-7000-8000-000000000001"
SCHEMA = {
    "type": "object", "properties": {"mood": {"type": "string"}},
    "required": ["mood"], "additionalProperties": False,
}


def run(work):
    return asyncio.run(work)


def context() -> Context:
    return Context(
        tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="t",
    )


def message(role: MessageRole, text: str, **more) -> ChatMessage:
    return ChatMessage(role=role, parts=(ContentPart(kind=PartKind.TEXT, text=text),), **more)


def request(**more) -> ChatRequest:
    base = {
        "messages": (message(MessageRole.SYSTEM, "Be brief."), message(MessageRole.USER, "مرحبا")),
        "model": "made-up-model", "max_output_tokens": 100,
    }
    return ChatRequest(**{**base, **more})


class Http:
    def __init__(self, body: object, status: int = 200, headers: dict | None = None) -> None:
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.status, self.headers, self.sent = status, headers or {}, []

    async def request(self, ctx, outbound):
        self.sent.append(outbound)
        return OutboundResponse(status=self.status, headers=self.headers, body=self.body)


class Vault:
    async def resolve(self, ctx, ref):
        return SecretValue(KEY)


def provider(cls, http: Http, **config):
    return cls({"http": http, "secrets": Vault(), "secret_ref": REF,
                "base_url": "https://models.example.test/v1", **config})


def sent(http: Http) -> dict:
    return json.loads(http.sent[-1].body)


OPENAI_ANSWER = {
    "id": "r1", "model": "made-up-model",
    "choices": [{"finish_reason": "stop", "message": {"content": '{"mood": "calm"}'}}],
    "usage": {"prompt_tokens": 9, "completion_tokens": 4,
              "prompt_tokens_details": {"cached_tokens": 2}},
}
ANTHROPIC_ANSWER = {
    "id": "m1", "model": "made-up-model", "stop_reason": "tool_use",
    "content": [{"type": "tool_use", "id": "t1", "name": "look", "input": {"q": "x"}}],
    "usage": {"input_tokens": 5, "output_tokens": 7, "cache_read_input_tokens": 3,
              "cache_creation_input_tokens": 2},
}
GEMINI_ANSWER = {
    "responseId": "g1", "modelVersion": "made-up-model",
    "candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"functionCall": {"id": "c1", "name": "look", "args": {"q": "x"}}, "thoughtSignature": "sig"},
    ]}}],
    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 3, "thoughtsTokenCount": 2},
}


def test_openai_compatible_completes_with_a_structured_answer() -> None:
    http = Http(OPENAI_ANSWER)
    asked = request(response_format=ResponseFormat(kind=ResponseFormatKind.JSON_SCHEMA, schema=SCHEMA))
    answer = run(provider(OpenAICompatibleProvider, http).complete(context(), asked))
    assert answer.finish_reason is FinishReason.STOP
    assert answer.structured == {"mood": "calm"}
    assert answer.usage == TokenUsage(input_tokens=9, output_tokens=4, cached_input_tokens=2)
    out = http.sent[0]
    assert out.url == "https://models.example.test/v1/chat/completions"
    assert out.headers["authorization"] == f"Bearer {KEY}"
    assert out.timeout_s > 0 and out.delivers_nothing
    assert KEY not in repr(out)
    assert sent(http)["max_tokens"] == 100


def test_a_refusal_and_a_cut_off_answer_are_not_a_normal_end() -> None:
    for choice, expected in (
        ({"finish_reason": "length", "message": {"content": "half"}}, FinishReason.LENGTH),
        ({"finish_reason": "stop", "message": {"content": None, "refusal": "no"}}, FinishReason.REFUSAL),
    ):
        http = Http({"choices": [choice], "usage": {}})
        answer = run(provider(OpenAICompatibleProvider, http).complete(context(), request()))
        assert answer.finish_reason is expected


@pytest.mark.parametrize(("status", "error", "reason"), [
    (429, RefusedBeforeEffect, "rate_limited"),
    (503, RefusedBeforeEffect, "server_error"),
    (401, RefusedBeforeEffect, "model_credentials"),
    (400, RefusedBeforeEffect, "model_request"),
    (500, DeliveryUnknown, None),
])
def test_a_failure_says_nothing_of_the_provider_body_or_key(status, error, reason) -> None:
    http = Http({"error": {"message": f"echo {KEY} and the prompt"}}, status, {"retry-after": "7"})
    with pytest.raises(error) as caught:
        run(provider(OpenAICompatibleProvider, http).complete(context(), request()))
    assert KEY not in str(caught.value) and "prompt" not in str(caught.value)
    if reason:
        assert caught.value.reason == reason
    if status == 429:
        assert caught.value.not_before > datetime.now(timezone.utc) + timedelta(seconds=5)


def test_no_model_name_sends_nothing() -> None:
    for cls in (OpenAICompatibleProvider, AnthropicProvider, GeminiProvider):
        http = Http({})
        with pytest.raises(RefusedBeforeEffect):
            run(provider(cls, http).complete(context(), request(model="")))
        assert http.sent == []


def test_a_base_address_may_not_carry_a_key() -> None:
    http = Http({})
    adapter = provider(OpenAICompatibleProvider, http, base_url="https://u:p@models.example.test/v1")
    with pytest.raises(ConfigError):
        run(adapter.complete(context(), request()))
    assert http.sent == []


def test_openai_compatible_embeds_in_order() -> None:
    http = Http({"data": [{"index": 1, "embedding": [2.0]}, {"index": 0, "embedding": [1.0]}],
                 "usage": {"prompt_tokens": 3}})
    result = run(provider(OpenAICompatibleProvider, http).embed(
        context(), EmbeddingRequest(texts=("a", "b"), model="made-up-embed")))
    assert result.vectors == ((1.0,), (2.0,))
    assert result.usage.input_tokens == 3


def test_anthropic_reads_a_tool_call_and_all_input_tokens() -> None:
    http = Http(ANTHROPIC_ANSWER)
    tool = ToolSchema(name="look", description="Look.", parameters=SCHEMA)
    turns = (
        message(MessageRole.SYSTEM, "Be brief."),
        message(MessageRole.USER, "hi"),
        ChatMessage(role=MessageRole.ASSISTANT, parts=(),
                    tool_calls=(ToolCallRequest("t0", "look", '{"q": "y"}'),)),
        message(MessageRole.TOOL, "found", tool_call_id="t0"),
    )
    answer = run(provider(AnthropicProvider, http).complete(
        context(), request(messages=turns, tools=(tool,))))
    assert answer.finish_reason is FinishReason.TOOL_CALLS
    assert answer.tool_calls == (ToolCallRequest("t1", "look", '{"q": "x"}'),)
    assert answer.usage.input_tokens == 10 and answer.usage.cached_input_tokens == 3
    body = sent(http)
    assert body["system"] == [{"type": "text", "text": "Be brief."}]
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert body["messages"][2]["content"][0]["type"] == "tool_result"
    assert http.sent[0].headers["anthropic-version"] == "2026-10-21"
    assert http.sent[0].url.endswith("/v1/messages")


def test_anthropic_needs_a_length_limit_and_takes_no_temperature() -> None:
    for asked in (request(max_output_tokens=None), request(temperature=0.5)):
        http = Http({})
        with pytest.raises(RefusedBeforeEffect):
            run(provider(AnthropicProvider, http).complete(context(), asked))
        assert http.sent == []


def test_gemini_carries_the_thought_signature_back() -> None:
    http = Http(GEMINI_ANSWER)
    adapter = provider(GeminiProvider, http)
    answer = run(adapter.complete(context(), request()))
    assert answer.finish_reason is FinishReason.TOOL_CALLS
    assert answer.usage.output_tokens == 5 and answer.usage.reasoning_tokens == 2
    turns = (
        message(MessageRole.USER, "hi"),
        ChatMessage(role=MessageRole.ASSISTANT, parts=(), tool_calls=answer.tool_calls),
        message(MessageRole.TOOL, "found", tool_call_id=answer.tool_calls[0].id, name="look"),
    )
    run(adapter.complete(context(), request(messages=turns)))
    part = sent(http)["contents"][1]["parts"][0]
    assert part["thoughtSignature"] == "sig" and part["functionCall"]["id"] == "c1"
    assert http.sent[0].headers["x-goog-api-key"] == KEY
    assert KEY not in http.sent[0].url


def test_gemini_blocked_prompt_is_not_a_normal_end() -> None:
    http = Http({"promptFeedback": {"blockReason": "SAFETY"}, "usageMetadata": {}})
    answer = run(provider(GeminiProvider, http).complete(context(), request()))
    assert answer.finish_reason is FinishReason.CONTENT_FILTER and answer.text == ""


# -- the gateway ---------------------------------------------------------------


def config(kind: ProviderKind = ProviderKind.HOSTED, **extra) -> ModelProviderConfig:
    return ModelProviderConfig(
        id=ModelProviderId(uuid4()), option_id="model.provider.openai_compatible", name="p",
        kind=kind, retry=RetryPolicy(max_attempts=2, base_delay_s=0.0, max_delay_s=0.0),
        extra=extra,
    )


class Store:
    def __init__(self, providers, fallbacks=(), budgets=()) -> None:
        self.configs, self.limits = tuple(providers), tuple(budgets)
        self.route = ModelRoute(
            id=ModelRouteId(uuid4()), role=ModelRole.REPLYING,
            primary=ModelTarget(providers[0].id, "m0"),
            fallbacks=tuple(ModelTarget(p.id, "m1") for p in fallbacks),
        )
        self.records, self.settled, self.events, self.held = [], [], [], 0
        self.refuse = None

    async def routes(self, ctx, workspace_id):
        return () if workspace_id else (self.route,)

    async def providers(self, ctx):
        return self.configs

    async def budgets(self, ctx):
        return self.limits

    async def reserve_spend(self, ctx, role, micros):
        if self.refuse:
            raise QuotaExceeded("used up", quota=self.refuse)
        self.held += 1
        return SpendReservationId(uuid4())

    async def settle_spend(self, ctx, reservation_id, micros):
        self.settled.append(micros)

    async def record_usage(self, ctx, record):
        self.records.append(record)

    async def write_event(self, ctx, event_type, aggregate_type, aggregate_id, payload):
        self.events.append(event_type)


class Model:
    def __init__(self, *outcomes) -> None:
        self.outcomes, self.calls, self.config = list(outcomes), [], {}

    async def complete(self, ctx, asked):
        self.calls.append(asked)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def good(finish: FinishReason = FinishReason.STOP) -> ChatResponse:
    return ChatResponse(
        text="ok", finish_reason=finish, usage=TokenUsage(input_tokens=1000, output_tokens=500),
        model="m0", provider="p",
    )


def open_policy():
    async def policy(ctx):
        return ModelPolicy()

    return policy


def gateway(store, *models, policy=None):
    async def sleep(seconds):
        return None

    return ModelGateway(
        store, {c.id: m for c, m in zip(store.configs, models)},
        policy=policy or open_policy(), sleep=sleep,
    )


def asked(**more) -> ChatRequest:
    return request(model="", role=ModelRole.REPLYING, **more)


PRICE = json.dumps({"currency": "USD", "input_per_mtok": 1_000_000, "output_per_mtok": 2_000_000})


def test_the_gateway_records_usage_and_cost() -> None:
    store = Store((config(**{"price:m0": PRICE}),))
    model = Model(good())
    answer = run(gateway(store, model).complete(context(), asked()))
    assert answer.text == "ok" and model.calls[0].model == "m0"
    assert store.records[0].cost_micros == 2000 and store.settled == [2000]


def test_a_rate_limit_is_tried_again_and_then_falls_back() -> None:
    first, second = config(), config()
    store = Store((first, second), fallbacks=(second,))
    limited = RefusedBeforeEffect("x", reason="rate_limited")
    a, b = Model(limited, limited), Model(good())
    run(gateway(store, a, b).complete(context(), asked()))
    assert len(a.calls) == 2 and b.calls[0].model == "m1"
    assert store.settled[:2] == [0, 0]
    assert store.events == ["model.fallback_used"]
    assert store.records[-1].fallback_from == store.route.primary


def test_a_retry_after_beyond_the_time_budget_is_not_waited_out() -> None:
    store = Store((config(),))
    later = datetime.now(timezone.utc) + timedelta(hours=1)
    model = Model(RefusedBeforeEffect("x", reason="rate_limited", not_before=later), good())
    with pytest.raises(RefusedBeforeEffect):
        run(gateway(store, model).complete(context(), asked(timeout_s=10)))
    assert len(model.calls) == 1


def test_a_lost_answer_counts_against_the_budget_each_time() -> None:
    store = Store((config(**{"price:m0": PRICE}),))
    model = Model(DeliveryUnknown("x"), good())
    run(gateway(store, model).complete(context(), asked()))
    assert store.settled[0] > 0 and store.settled[1] == 2000
    assert store.records[0].usage == TokenUsage()


def test_a_priced_answer_with_no_token_count_is_not_free() -> None:
    store = Store((config(**{"price:m0": PRICE}),))
    run(gateway(store, Model(replace(good(), usage=TokenUsage()))).complete(context(), asked()))
    assert store.settled[0] > 0


def test_a_refusal_is_not_sent_to_another_model() -> None:
    first, second = config(), config()
    store = Store((first, second), fallbacks=(second,))
    a, b = Model(good(FinishReason.REFUSAL)), Model(good())
    answer = run(gateway(store, a, b).complete(context(), asked()))
    assert answer.finish_reason is FinishReason.REFUSAL and b.calls == []


def test_a_stopped_budget_calls_nothing() -> None:
    store = Store((config(),))
    store.refuse = "model_budget.stop"
    model = Model(good())
    with pytest.raises(QuotaExceeded):
        run(gateway(store, model).complete(context(), asked()))
    assert model.calls == []


def test_a_budget_with_no_price_refuses() -> None:
    budget = ModelBudget(
        id=ModelBudgetId(uuid4()), period=BudgetPeriod.DAY, limit_micros=1, currency="USD",
        action=BudgetAction.STOP,
    )
    store = Store((config(),), budgets=(budget,))
    model = Model(good())
    with pytest.raises(RefusedBeforeEffect):
        run(gateway(store, model).complete(context(), asked()))
    assert model.calls == []


def test_with_no_policy_no_outside_model_is_asked() -> None:
    store = Store((config(),))
    model = Model(good())
    closed = ModelGateway(store, {store.configs[0].id: model})
    with pytest.raises(RefusedBeforeEffect):
        run(closed.complete(context(), asked()))
    assert model.calls == []


def test_local_only_needs_a_local_adapter() -> None:
    async def local(ctx):
        return ModelPolicy(local_only=True)

    store = Store((config(ProviderKind.SELF_HOSTED),))
    model = Model(good())
    with pytest.raises(RefusedBeforeEffect):
        run(gateway(store, model, policy=local).complete(context(), asked()))
    model.config["local_only"] = True
    assert run(gateway(store, model, policy=local).complete(context(), asked())).text == "ok"


def test_a_request_that_never_left_is_free() -> None:
    store = Store((config(),))
    model = Model(DeliveryNotStarted("x"), DeliveryNotStarted("x"))
    with pytest.raises(DeliveryNotStarted):
        run(gateway(store, model).complete(context(), asked()))
    assert store.settled == [0, 0] and store.records == []


# -- the store -----------------------------------------------------------------


class Session:
    def __init__(self, database) -> None:
        self.database = database

    async def execute(self, sql, params=()):
        self.database.seen.append((sql, params))
        return 1

    async def fetch_all(self, sql, params=()):
        self.database.seen.append((sql, params))
        return self.database.answers.pop(0) if self.database.answers else []

    async def fetch_one(self, sql, params=()):
        rows = await self.fetch_all(sql, params)
        return rows[0] if rows else None

    async def fetch_value(self, sql, params=()):
        row = await self.fetch_one(sql, params)
        return next(iter(row.values())) if row else None


class Database:
    def __init__(self, *answers) -> None:
        self.answers, self.seen = list(answers), []

    async def transaction(self, ctx, work, **kwargs):
        return await work(Session(self))


def budget_row(action: str) -> dict:
    return {"id": uuid4(), "workspace_id": None, "role": None, "period": "day",
            "limit_micros": 100, "warn_at_percent": 80, "currency": "USD", "on_exhaust": action}


@pytest.mark.parametrize(("action", "quota"), [
    ("stop", "model_budget.stop"), ("fallback_cheaper", "model_budget.fallback_cheaper"),
])
def test_a_reservation_over_the_limit_writes_nothing(action, quota) -> None:
    database = Database([budget_row(action)], [{"spent": 90, "reserved": 5}])
    store = PostgresModelStore({"database": database})
    with pytest.raises(QuotaExceeded) as caught:
        run(store.reserve_spend(context(), ModelRole.REPLYING, 6))
    assert caught.value.quota == quota
    assert not any(sql.startswith("insert") for sql, _ in database.seen)


def test_crossing_the_warn_line_writes_the_event_and_the_reservation() -> None:
    database = Database([budget_row("stop")], [{"spent": 70, "reserved": 0}])
    run(PostgresModelStore({"database": database}).reserve_spend(context(), None, 20))
    written = " ".join(sql for sql, _ in database.seen)
    assert "kazsocial_append_event" in written
    assert "insert into model_spend_reservations" in written


def test_a_provider_address_with_a_secret_is_not_stored() -> None:
    database = Database()
    store = PostgresModelStore({"database": database})
    bad = replace(config(), base_url="https://models.example.test/v1?key=abc")
    with pytest.raises(RefusedBeforeEffect):
        run(store.save_provider(context(), bad))
    assert database.seen == []


def test_a_provider_in_use_is_not_removed() -> None:
    database = Database([{"count": 1}])
    with pytest.raises(RefusedBeforeEffect):
        run(PostgresModelStore({"database": database}).remove_provider(context(), ModelProviderId(uuid4())))
    assert not any(sql.startswith("delete") for sql, _ in database.seen)
