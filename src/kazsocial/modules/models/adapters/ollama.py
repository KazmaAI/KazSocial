"""Ollama, on the organisation's own machine.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.models.ports import (
    ChatChunk,
    ChatModelPort,
    ChatRequest,
    ChatResponse,
    EmbeddingPort,
    EmbeddingRequest,
    EmbeddingResult,
    FinishReason,
    ModelInfo,
    TokenUsage,
    ModelProviderPort,
    ProviderHealth,
)


class OllamaProvider(Adapter, ModelProviderPort, ChatModelPort, EmbeddingPort):
    """Ollama (local). ``complete`` calls the pinned HTTP client. The other methods raise NotWired.

    A local model. ``check_address`` allows loopback, and the organisation's private
    addresses only when ``allow_private`` is set. A public address is refused.
    """

    option_id = "model.provider.ollama"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        import json
        from urllib.parse import urlsplit

        from kazsocial.modules.security.ports import OutboundRequest

        http = self.config.get("http")
        if http is None:
            raise ConfigError("The HTTP client is not configured. عميل HTTP غير مهيأ.")
        base = str(self.config.get("base_url", "http://127.0.0.1:11434")).rstrip("/")
        parsed = urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ConfigError("Ollama stays on this machine. يبقى Ollama على هذا الجهاز.")
        model = request.model or str(self.config.get("model", "local"))
        text = "\n".join(part.text for message in request.messages for part in message.parts)
        body = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": text}],
            "stream": False,
        }).encode()
        try:
            response = await http.request(ctx, OutboundRequest(
                method="POST", url=f"{base}/api/chat",
                headers={"content-type": "application/json"}, body=body,
                allow_http=parsed.scheme == "http",
                allow_private=bool(self.config.get("allow_private", False)),
                local_only=True,
            ))
        except ConfigError as exc:
            if "refused" in str(exc) or "رُفض" in str(exc):
                raise ConfigError("Ollama stays on this machine. يبقى Ollama على هذا الجهاز.") from None
            raise
        try:
            data = json.loads(response.body.decode())
        except (UnicodeError, json.JSONDecodeError):
            raise ConfigError("The model did not answer. النموذج لم يجب.") from None
        answer = str(data.get("message", {}).get("content", ""))
        return ChatResponse(
            text=answer, finish_reason=FinishReason.STOP, usage=TokenUsage(),
            model=model, provider="ollama",
        )

    async def stream(self, ctx: Context, request: ChatRequest) -> AsyncIterator[ChatChunk]:
        self._not_wired()

    async def count_tokens(self, ctx: Context, request: ChatRequest) -> int:
        self._not_wired()

    async def embed(self, ctx: Context, request: EmbeddingRequest) -> EmbeddingResult:
        self._not_wired()
