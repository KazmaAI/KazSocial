"""Any OpenAI-compatible model endpoint.

``complete`` and ``embed`` work, each as its own option. ``base_url`` ends where the
server's version path ends (usually ``/v1``), and a key is optional. Config:
``http``, ``secrets``, ``secret_ref``, ``base_url``, ``allow_private`` and
``local_only`` (the operator's), ``timeout_s``. ``stream`` is not wired: the
pinned client reads a whole answer before it returns. The other methods raise
``NotWired`` with the class's option id.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.adapters._wire import (
    count,
    post,
    require_model,
    schema_name,
    schema_of,
    structured,
    text_of,
    unreadable,
)
from kazsocial.modules.models.ports import (
    ChatChunk,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    FinishReason,
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
    ReasoningLevel,
    ResponseFormatKind,
    SpeechAudio,
    SpeechRequest,
    SpeechToTextPort,
    TextToSpeechPort,
    TokenUsage,
    ToolCallRequest,
    Transcription,
    TranscriptionRequest,
    Voice,
)

_FINISH = {
    "stop": FinishReason.STOP, "length": FinishReason.LENGTH,
    "tool_calls": FinishReason.TOOL_CALLS, "content_filter": FinishReason.CONTENT_FILTER,
}


def _message(message) -> dict[str, object]:
    out: dict[str, object] = {"role": message.role.value, "content": text_of(message)}
    if message.tool_calls:
        out["tool_calls"] = [{"id": c.id, "type": "function", "function": {
            "name": c.name, "arguments": c.arguments_json,
        }} for c in message.tool_calls]
    if message.tool_call_id:
        out["tool_call_id"] = message.tool_call_id
    return out


def _usage(found: object) -> TokenUsage:
    found = found if isinstance(found, dict) else {}
    prompt = found.get("prompt_tokens_details") or {}
    completion = found.get("completion_tokens_details") or {}
    return TokenUsage(
        input_tokens=count(found.get("prompt_tokens")),
        output_tokens=count(found.get("completion_tokens")),
        cached_input_tokens=count(prompt.get("cached_tokens")),
        cache_write_tokens=count(prompt.get("cache_write_tokens")),
        reasoning_tokens=count(completion.get("reasoning_tokens")),
    )


class OpenAICompatibleProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    SpeechToTextPort,
    TextToSpeechPort,
    ImageGenerationPort,
):
    """Any OpenAI-compatible endpoint. A stub as a whole: the methods named above work.

    The OpenAI-compatible HTTP API (/v1/chat/completions, /v1/embeddings, /v1/audio, /v1/images)
    that gateways and servers such as LiteLLM, SGLang and LocalAI serve. Port from Kazma's
    kazma-core/kazma_core/provider_adapters.py.
    """

    option_id = "model.provider.openai_compatible"

    async def _post(self, ctx: Context, path: str, body: dict, timeout_s: float | None):
        return await post(
            ctx, self.config, default_base="", path=path, body=body,
            key_header="authorization", key_prefix="Bearer ", key_required=False,
            timeout_s=timeout_s,
        )

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        model = require_model(request.model)
        schema = schema_of(request)
        body: dict[str, object] = {"model": model, "messages": [_message(m) for m in request.messages]}
        if request.tools:
            body["tools"] = [{"type": "function", "function": {
                "name": tool.name, "description": tool.description,
                "parameters": dict(tool.parameters), "strict": tool.strict,
            }} for tool in request.tools]
            choice = request.tool_choice
            body["tool_choice"] = choice if choice in {"auto", "none", "required"} else {
                "type": "function", "function": {"name": choice},
            }
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": schema_name(request), "schema": dict(schema),
                "strict": request.response_format.strict,
            }}
        elif request.response_format.kind is ResponseFormatKind.JSON_OBJECT:
            body["response_format"] = {"type": "json_object"}
        # ``max_tokens`` is the name compatible servers understand.
        for name, value in (
            ("max_tokens", request.max_output_tokens), ("temperature", request.temperature),
            ("top_p", request.top_p), ("seed", request.seed),
        ):
            if value is not None:
                body[name] = value
        if request.stop:
            body["stop"] = list(request.stop)
        if request.reasoning is not ReasoningLevel.OFF:
            effort = request.reasoning
            body["reasoning_effort"] = "max" if effort is ReasoningLevel.MAXIMUM else effort.value
        data, request_id = await self._post(ctx, "/chat/completions", body, request.timeout_s)
        try:
            choice_ = data["choices"][0]
            message = choice_["message"]
            text = message.get("content") or ""
            refusal = message.get("refusal")
            calls = tuple(
                ToolCallRequest(str(c["id"]), str(c["function"]["name"]), str(c["function"]["arguments"]))
                for c in message.get("tool_calls") or ()
            )
            finish = _FINISH.get(choice_.get("finish_reason"), FinishReason.ERROR)
            if not isinstance(text, str):
                raise TypeError
        except (KeyError, IndexError, TypeError, AttributeError):
            raise unreadable() from None
        if refusal:
            finish, refusal, text = FinishReason.REFUSAL, str(refusal), ""
        elif calls and finish is FinishReason.STOP:
            finish = FinishReason.TOOL_CALLS
        return ChatResponse(
            text=text, finish_reason=finish, usage=_usage(data.get("usage")),
            model=str(data.get("model") or model), provider="openai_compatible",
            # A cut-off or filtered answer's tool calls are not run.
            tool_calls=calls if finish is FinishReason.TOOL_CALLS else (),
            structured=structured(request, text) if finish is FinishReason.STOP else None,
            request_id=request_id, refusal=refusal or None,
        )

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        self._not_wired()

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        self._not_wired()

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        model = require_model(request.model)
        body: dict[str, object] = {"model": model, "input": list(request.texts), "encoding_format": "float"}
        if request.dimensions is not None:
            body["dimensions"] = request.dimensions
        data, _request_id = await self._post(ctx, "/embeddings", body, None)
        try:
            rows = sorted(data["data"], key=lambda row: row["index"])
            if [row["index"] for row in rows] != list(range(len(request.texts))):
                raise unreadable()
            vectors = tuple(tuple(float(x) for x in row["embedding"]) for row in rows)
        except (KeyError, TypeError, ValueError):
            raise unreadable() from None
        return EmbeddingResult(
            vectors=vectors, model=str(data.get("model") or model),
            dimensions=len(vectors[0]) if vectors else 0, usage=_usage(data.get("usage")),
        )

    async def transcribe(self, ctx: Context, request: TranscriptionRequest) -> Transcription:
        self._not_wired()

    async def synthesise(self, ctx: Context, request: SpeechRequest) -> SpeechAudio:
        self._not_wired()

    async def list_voices(self, ctx: Context, language: str | None) -> tuple[Voice, ...]:
        self._not_wired()

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()
