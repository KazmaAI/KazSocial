"""Anthropic's Claude models.

``complete`` works, as its own option (the Messages API, version 2026-10-21).
Config: ``http``, ``secrets``, ``secret_ref``, ``base_url``, ``allow_private``,
``local_only``, ``timeout_s``. ``stream`` is not wired: the pinned client reads a
whole answer before it returns. The other methods raise ``NotWired`` with the
class's option id.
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
    refuse,
    require_model,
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
    FinishReason,
    MessageRole,
    PromptCacheMode,
    ModelInfo,
    ModelProviderPort,
    ProviderHealth,
    ReasoningLevel,
    ResponseFormatKind,
    TokenUsage,
    ToolCallRequest,
)

_VERSION = "2026-10-21"
_FINISH = {
    "end_turn": FinishReason.STOP, "stop_sequence": FinishReason.STOP,
    "max_tokens": FinishReason.LENGTH, "model_context_window_exceeded": FinishReason.LENGTH,
    "tool_use": FinishReason.TOOL_CALLS, "refusal": FinishReason.REFUSAL,
}


def _messages(request: ChatRequest) -> tuple[list[dict], list[dict]]:
    """The system blocks and the turns. A tool's result is a block of a user turn."""
    system: list[dict] = []
    turns: list[dict] = []
    for message in request.messages:
        text = text_of(message)
        role = "assistant" if message.role is MessageRole.ASSISTANT else "user"
        if message.role is MessageRole.TOOL:
            blocks = [{"type": "tool_result", "tool_use_id": message.tool_call_id or "", "content": text}]
        else:
            blocks = [{"type": "text", "text": text}] if text else []
            blocks += [{"type": "tool_use", "id": c.id, "name": c.name,
                        "input": arguments(c.arguments_json)} for c in message.tool_calls]
        if not blocks:
            continue
        if message.cache_breakpoint and request.cache is not PromptCacheMode.OFF:
            blocks[-1]["cache_control"] = {"type": "ephemeral"}
        if message.role is MessageRole.SYSTEM:
            system += blocks
        elif turns and turns[-1]["role"] == role:
            turns[-1]["content"] += blocks
        else:
            turns.append({"role": role, "content": blocks})
    return system, turns


def _usage(found: object) -> TokenUsage:
    found = found if isinstance(found, dict) else {}
    read = count(found.get("cache_read_input_tokens"))
    written = count(found.get("cache_creation_input_tokens"))
    details = found.get("output_tokens_details") or {}
    return TokenUsage(
        # ``input_tokens`` here leaves the cache out; the port counts all of the input.
        input_tokens=count(found.get("input_tokens")) + read + written,
        output_tokens=count(found.get("output_tokens")),
        cached_input_tokens=read, cache_write_tokens=written,
        reasoning_tokens=count(details.get("thinking_tokens")),
    )


class AnthropicProvider(Adapter, ModelProviderPort, ChatModelPort, BatchPort):
    """Anthropic Claude. A stub as a whole: the methods named above work.

    The Anthropic Messages API: streaming, tool use, structured outputs, prompt caching, token
    counting and Message Batches.
    """

    option_id = "model.provider.anthropic"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        model = require_model(request.model)
        schema = schema_of(request)
        if request.max_output_tokens is None:
            raise refuse("Set the most tokens an answer may have.",
                         "حدّد الحد الأقصى لرموز الإجابة.", "model_request")
        # This API version has neither sampling setting and no free-form JSON mode.
        if (request.temperature is not None or request.top_p is not None
                or request.response_format.kind is ResponseFormatKind.JSON_OBJECT):
            raise refuse("This model takes no temperature, top_p or schema-less JSON.",
                         "لا يقبل هذا النموذج الحرارة أو top_p أو JSON بلا مخطط.", "model_request")
        system, messages = _messages(request)
        body: dict[str, object] = {
            "model": model, "max_tokens": request.max_output_tokens, "messages": messages,
        }
        if system:
            body["system"] = system
        if request.stop:
            body["stop_sequences"] = list(request.stop)
        if request.tools:
            body["tools"] = [{
                "name": tool.name, "description": tool.description,
                "input_schema": dict(tool.parameters), **({"strict": True} if tool.strict else {}),
            } for tool in request.tools]
            choice = request.tool_choice
            body["tool_choice"] = (
                {"type": choice} if choice in {"auto", "none"}
                else {"type": "any"} if choice == "required"
                else {"type": "tool", "name": choice}
            )
        output: dict[str, object] = {}
        if schema is not None:
            output["format"] = {"type": "json_schema", "schema": dict(schema)}
        if request.reasoning is not ReasoningLevel.OFF:
            body["thinking"] = {"type": "adaptive"}
            effort = request.reasoning
            output["effort"] = "max" if effort is ReasoningLevel.MAXIMUM else effort.value
        if output:
            body["output_config"] = output
        data, request_id = await post(
            ctx, self.config, default_base="https://api.anthropic.com", path="/v1/messages",
            body=body, key_header="x-api-key", headers={"anthropic-version": _VERSION},
            timeout_s=request.timeout_s,
        )
        try:
            blocks = data["content"]
            text = "".join(str(b["text"]) for b in blocks if b["type"] == "text")
            calls = tuple(
                ToolCallRequest(str(b["id"]), str(b["name"]), json.dumps(b["input"], ensure_ascii=False))
                for b in blocks if b["type"] == "tool_use"
            )
            finish = _FINISH.get(data.get("stop_reason"), FinishReason.ERROR)
        except (KeyError, TypeError):
            raise unreadable() from None
        if finish in (FinishReason.REFUSAL, FinishReason.ERROR):
            text = ""  # A refused or mismatched answer is discarded.
        return ChatResponse(
            text=text, finish_reason=finish, usage=_usage(data.get("usage")),
            model=str(data.get("model") or model), provider="anthropic",
            tool_calls=calls if finish is FinishReason.TOOL_CALLS else (),
            structured=structured(request, text) if finish is FinishReason.STOP else None,
            request_id=request_id,
        )

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        self._not_wired()

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        self._not_wired()

    async def submit_batch(self, ctx: Context, requests: tuple[ChatRequest, ...]) -> BatchJob:
        self._not_wired()

    async def batch_status(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()

    async def batch_results(self, ctx: Context, job_id: str) -> tuple[ChatResponse | None, ...]:
        self._not_wired()

    async def cancel_batch(self, ctx: Context, job_id: str) -> BatchJob:
        self._not_wired()
