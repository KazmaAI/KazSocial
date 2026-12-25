"""Google's Gemini API.

``complete`` and ``embed`` work, each as its own option (``v1beta``
``generateContent`` and ``batchEmbedContents``). The key goes in a header, never
in the address. Config: ``http``, ``secrets``, ``secret_ref``, ``base_url``,
``allow_private``, ``local_only``, ``timeout_s``. A tool call's ``id`` carries
the model's thought signature, which the API requires back. ``stream`` is not
wired: the pinned client reads a whole answer before it returns. The other
methods raise ``NotWired`` with the class's option id.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.models.adapters._wire import (
    arguments,
    count,
    post,
    require_path_name,
    schema_of,
    structured,
    text_of,
    unreadable,
)
from kazsocial.modules.models.ports import (
    BatchJob,
    BatchPort,
    ChatChunk,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    EmbeddingPurpose,
    FinishReason,
    MessageRole,
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    GeneratedImage,
    ImageGenerationPort,
    ImageRequest,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
    ReasoningLevel,
    ResponseFormatKind,
    TokenUsage,
    ToolCallRequest,
)

#: Between a call's own id and its thought signature, inside ``ToolCallRequest.id``.
_SIGNATURE = "|ts:"
_FINISH = {
    "STOP": FinishReason.STOP, "MAX_TOKENS": FinishReason.LENGTH,
    **dict.fromkeys((
        "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION",
    ), FinishReason.CONTENT_FILTER),
}


def _call(part: dict, position: int) -> ToolCallRequest:
    call = part["functionCall"]
    # ``local-`` marks an id this code made: it is not sent back.
    own = str(call.get("id") or f"local-{position}")
    signature = part.get("thoughtSignature")
    return ToolCallRequest(
        f"{own}{_SIGNATURE}{signature}" if signature else own, str(call["name"]),
        json.dumps(call.get("args") or {}, ensure_ascii=False),
    )


def _own_id(call_id: str) -> dict[str, str]:
    own = call_id.split(_SIGNATURE, 1)[0]
    return {} if not own or own.startswith("local-") else {"id": own}


def _contents(request: ChatRequest) -> tuple[list[dict], list[dict]]:
    """The system parts and the turns, in the caller's order."""
    system: list[dict] = []
    turns: list[dict] = []
    names: dict[str, str] = {}
    for message in request.messages:
        text = text_of(message)
        if message.role is MessageRole.SYSTEM:
            system.append({"text": text})
            continue
        role = "model" if message.role is MessageRole.ASSISTANT else "user"
        if message.role is MessageRole.TOOL:
            call_id = message.tool_call_id or ""
            parts = [{"functionResponse": {
                "name": names.get(call_id) or message.name or "", "response": {"result": text},
                **_own_id(call_id),
            }}]
        else:
            parts = [{"text": text}] if text else []
            for call in message.tool_calls:
                names[call.id] = call.name
                part: dict[str, object] = {"functionCall": {
                    "name": call.name, "args": arguments(call.arguments_json), **_own_id(call.id),
                }}
                _, mark, signature = call.id.partition(_SIGNATURE)
                if mark:
                    part["thoughtSignature"] = signature
                parts.append(part)
        if not parts:
            continue
        if turns and turns[-1]["role"] == role:
            turns[-1]["parts"] += parts
        else:
            turns.append({"role": role, "parts": parts})
    return system, turns


def _usage(found: object) -> TokenUsage:
    found = found if isinstance(found, dict) else {}
    thoughts = count(found.get("thoughtsTokenCount"))
    return TokenUsage(
        input_tokens=count(found.get("promptTokenCount")) + count(found.get("toolUsePromptTokenCount")),
        # Thinking is billed as output and reported apart from the answer's tokens.
        output_tokens=count(found.get("candidatesTokenCount")) + thoughts,
        cached_input_tokens=count(found.get("cachedContentTokenCount")),
        reasoning_tokens=thoughts,
    )


class GeminiProvider(
    Adapter,
    ModelProviderPort,
    ChatModelPort,
    EmbeddingPort,
    ImageGenerationPort,
    BatchPort,
):
    """Google Gemini API. A stub as a whole: the methods named above work.

    The Gemini API (generativelanguage.googleapis.com): generateContent and its stream,
    embedContent, Imagen, context caching and batch mode.
    """

    option_id = "model.provider.google_gemini"

    async def _post(self, ctx: Context, model: str, verb: str, body: dict, timeout_s: float | None):
        return await post(
            ctx, self.config, default_base="https://generativelanguage.googleapis.com",
            path=f"/v1beta/models/{model}:{verb}", body=body, key_header="x-goog-api-key",
            timeout_s=timeout_s,
        )

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        model = require_path_name(request.model.removeprefix("models/"))
        schema = schema_of(request)
        system, contents = _contents(request)
        body: dict[str, object] = {"contents": contents}
        if system:
            body["systemInstruction"] = {"parts": system}
        if request.tools:
            body["tools"] = [{"functionDeclarations": [{
                "name": tool.name, "description": tool.description,
                "parametersJsonSchema": dict(tool.parameters),
            } for tool in request.tools]}]
            choice = request.tool_choice
            calling: dict[str, object] = {
                "mode": {"auto": "AUTO", "none": "NONE"}.get(choice, "ANY"),
            }
            if choice not in {"auto", "none", "required"}:
                calling["allowedFunctionNames"] = [choice]
            body["toolConfig"] = {"functionCallingConfig": calling}
        generation: dict[str, object] = {}
        for name, value in (
            ("maxOutputTokens", request.max_output_tokens), ("temperature", request.temperature),
            ("topP", request.top_p), ("seed", request.seed),
        ):
            if value is not None:
                generation[name] = value
        if request.stop:
            generation["stopSequences"] = list(request.stop)
        if request.response_format.kind is not ResponseFormatKind.TEXT:
            generation["responseMimeType"] = "application/json"
        if schema is not None:
            generation["responseJsonSchema"] = dict(schema)
        if request.reasoning is not ReasoningLevel.OFF:
            level = request.reasoning
            generation["thinkingConfig"] = {
                "thinkingLevel": "high" if level is ReasoningLevel.MAXIMUM else level.value,
            }
        if generation:
            body["generationConfig"] = generation
        data, _header = await self._post(ctx, model, "generateContent", body, request.timeout_s)
        text, calls, finish = "", [], FinishReason.CONTENT_FILTER
        try:
            found = data.get("candidates")
            if found:
                candidate = found[0]
                finish = _FINISH.get(candidate.get("finishReason"), FinishReason.ERROR)
                for part in (candidate.get("content") or {}).get("parts") or ():
                    if "functionCall" in part:
                        calls.append(_call(part, len(calls)))
                    elif "text" in part and not part.get("thought"):
                        text += str(part["text"])
            elif not (data.get("promptFeedback") or {}).get("blockReason"):
                raise unreadable()
        except (KeyError, TypeError, AttributeError, IndexError):
            raise unreadable() from None
        if finish is FinishReason.STOP and calls:
            finish = FinishReason.TOOL_CALLS
        if finish is FinishReason.CONTENT_FILTER:
            text = ""
        return ChatResponse(
            text=text, finish_reason=finish, usage=_usage(data.get("usageMetadata")),
            model=str(data.get("modelVersion") or model), provider="google_gemini",
            tool_calls=tuple(calls) if finish is FinishReason.TOOL_CALLS else (),
            structured=structured(request, text) if finish is FinishReason.STOP else None,
            request_id=data.get("responseId"),
        )

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        self._not_wired()

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        self._not_wired()

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        model = require_path_name(request.model.removeprefix("models/"))
        embedding: dict[str, object] = {
            "taskType": "RETRIEVAL_QUERY" if request.purpose is EmbeddingPurpose.QUERY
            else "RETRIEVAL_DOCUMENT",
        }
        if request.dimensions is not None:
            embedding["outputDimensionality"] = request.dimensions
        body = {"requests": [{
            "model": f"models/{model}", "content": {"parts": [{"text": text}]},
            "embedContentConfig": embedding,
        } for text in request.texts]}
        data, _header = await self._post(ctx, model, "batchEmbedContents", body, None)
        try:
            vectors = tuple(tuple(float(x) for x in row["values"]) for row in data["embeddings"])
        except (KeyError, TypeError, ValueError):
            raise unreadable() from None
        if len(vectors) != len(request.texts):
            raise unreadable()
        return EmbeddingResult(
            vectors=vectors, model=model, dimensions=len(vectors[0]) if vectors else 0,
            usage=_usage(data.get("usageMetadata")),
        )

    async def generate_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def edit_image(self, ctx: Context, request: ImageRequest) -> tuple[GeneratedImage, ...]:
        self._not_wired()

    async def submit_batch(self, ctx: Context, requests: tuple[ChatRequest, ...]) -> BatchJob:
        self._not_wired()

    async def batch_status(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()

    async def batch_results(self, ctx: Context, job_id: str) -> tuple[ChatResponse | None, ...]:
        self._not_wired()

    async def cancel_batch(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()
