# models-core: the first model providers, the store and the gateway

Branch `models-core`, 2026-12-25. **No test was run** (the owner forbids it on
this PC). `pytest --collect-only` collects `tests/test_models_core.py`;
everything compiles; `scripts/gen_catalog.py --check` and
`scripts/gen_guide_contracts.py --check` pass. The rest is by reading.

## Built

| Piece | Where | Wired options |
| --- | --- | --- |
| Shared wire code: one attempt over the pinned client, safe errors, schema check | `src/kazsocial/modules/models/adapters/_wire.py` | |
| OpenAI-compatible: `complete`, `embed` | `src/kazsocial/modules/models/adapters/openai_compatible.py` | `model.provider.openai_compatible.complete`, `.embed` |
| Anthropic: `complete` | `src/kazsocial/modules/models/adapters/anthropic.py` | `model.provider.anthropic.complete` |
| Gemini: `complete`, `embed` | `src/kazsocial/modules/models/adapters/google_gemini.py` | `model.provider.google_gemini.complete`, `.embed` |
| Store, every method | `src/kazsocial/modules/models/adapters/store.py` | `model.store.postgres` |
| Gateway: route, fallbacks, retries, time budget, spend, price, usage | `src/kazsocial/modules/models/services/model_gateway.py` | `model.gateway.complete`, `model.gateway.embed`, `model.routing`, `model.routing.fallbacks`, `model.routing.fallback_notice`, `model.retry_policy`, `model.budgets`, `model.pricing`, `model.accounting`, `model.usage_report` |

The three providers stay stubs as a whole; the five method options are new, as
the gates need one for a single wired method. The list of wired adapters in
`tests/test_platform_catalogues.py` gained them and the store.

## What holds

- No model name, price or token limit is in the code. A price is
  `extra["price:<model>"]` on the provider row (format in the gateway's notes).
- The key is read from the vault for one call and goes in a header. No error
  or log carries it, or the provider's error text.
- A refusal, a cut-off and a filtered answer each have their own finish reason,
  and their tool calls are dropped. A refusal is not sent to another model.
- A lost answer (`DeliveryUnknown`) is asked again when the retry policy says
  so, because a generation publishes nothing. Each attempt is held against the
  budget and the lost one is spent at its estimate. The same for a priced
  answer that reports no tokens.
- Embeddings fall back only to the same model name.
- With no policy reader the gateway asks only local models: a connection that
  is not `hosted` and whose adapter has `local_only` set, so the pinned client
  refuses public addresses.

## Not built, and why

- **Streaming.** `HttpClientPort.stream` reads the whole body before its first
  chunk and gives no status. Real streaming needs a change in the security
  module. Every `stream` still raises `NotWired`; `count_tokens` too.
- `validate_structured` (ask once more), circuit breaker, health, requests per
  minute, route test, prompt cache marking in the gateway, PII redaction.
- `local_only`, `enforce_residency`, `redact_for_outside` stay stubs. The rules
  are applied from `ModelPolicy`, which something must read from the settings.
- Images in a message, the other methods of the three providers, and every
  other provider. DeepSeek, xAI, Groq, Together, OpenRouter, Fireworks,
  Cerebras, NVIDIA NIM, vLLM, llama.cpp, LM Studio, TGI, the Hugging Face
  router and Qwen say they speak the OpenAI shape, so most are likely an
  address on top of `openai_compatible`. None was checked.

## Open

1. **Nothing builds the gateway.** The composition must make one adapter per
   provider row (`http`, `secrets`, `secret_ref`, `base_url`, the operator's
   `allow_private` and `local_only`) and give the gateway a `policy` reader.
   The adapter's address and key must be the row's.
2. `ModelUsageRecord` names no outcome, route or workspace. The store writes
   `fallback`, else `error` when money was spent with no token counted, else
   `ok`; `route_id` stays empty. Failed calls that cost nothing are not recorded.
3. `ModelRoute.notify_on_fallback` has no column: a route with it off is
   refused. `model_routes.timeout_s` has no field in the port and is not used.
4. A held reservation counts until settled, even past `expires_at`: a crash
   holds its estimate until the period ends. Periods are UTC, weeks from Monday.
5. A deleted workspace leaves its routes and budgets with no workspace
   (the migration's `set null`); the oldest tenant route of a role wins, and
   such a budget then covers the whole organisation.
6. The estimate counts one token per byte, which is high for Arabic, and does
   not count a provider's own hidden prompt.
7. `models/ports.py` is unchanged. For the agent: `stream` is not available;
   a request needs `role`; Anthropic needs `max_output_tokens` and refuses
   `temperature` and `top_p`; a Gemini tool call's `id` holds the model's
   thought signature and must be sent back unchanged. A message cannot carry
   Anthropic's thinking blocks, so a tool loop drops them.
8. Not checked against a live service: Gemini's `thinkingLevel` values and
   casing, the longest embedding batch of any provider, and whether a given
   compatible server takes `max_tokens`, `strict` or `reasoning_effort`.

## API references read, 2026-12-25

- https://platform.claude.com/docs/en/api/messages/create
- https://platform.claude.com/docs/en/api/errors
- https://platform.claude.com/docs/en/api/versioning
- https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- https://developers.openai.com/api/reference/resources/embeddings/methods/create
- https://aistudio.google.com/api-reference/generate-content
- https://aistudio.google.com/api-reference/embeddings/batch-embed-contents
- https://aistudio.google.com/docs/function-calling?generate-content=true
- https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures (search summary only)
