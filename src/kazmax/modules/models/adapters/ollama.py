"""Ollama, on the organisation's own machine.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.kernel.errors import ConfigError
from kazmax.modules.models.ports import (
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
    """Ollama (local). ``complete`` talks to loopback only. The other methods raise NotWired.

    The Ollama REST API (/api/chat, /api/embed) or its OpenAI-compatible endpoint.
    """

    option_id = "model.provider.ollama"

    async def list_models(self, ctx: Context) -> tuple[ModelInfo, ...]:
        self._not_wired()

    async def model_info(self, ctx: Context, model: str) -> ModelInfo:
        self._not_wired()

    async def check_health(self, ctx: Context) -> ProviderHealth:
        self._not_wired()

    async def complete(self, ctx: Context, request: ChatRequest) -> ChatResponse:
        import asyncio
        import json
        from urllib.parse import urlparse

        del ctx
        base = str(self.config.get("base_url", "http://127.0.0.1:11434"))
        parsed = urlparse(base)
        if parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise ConfigError("Ollama stays on this machine. يبقى Ollama على هذا الجهاز.")
        port = parsed.port or 80
        model = request.model or str(self.config.get("model", "local"))
        text = "\n".join(part.text for message in request.messages for part in message.parts)
        body = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": text}],
            "stream": False,
        }).encode()
        reader, writer = await asyncio.open_connection(parsed.hostname or "127.0.0.1", port)
        header = (
            f"POST /api/chat HTTP/1.1\r\nHost: {parsed.hostname}:{port}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode()
        writer.write(header + body)
        await writer.drain()
        raw = await reader.read()
        writer.close()
        await writer.wait_closed()
        payload = raw.split(b"\r\n\r\n", 1)[-1]
        data = json.loads(payload.decode())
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
