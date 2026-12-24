"""An empty webhook secret refuses every update. One test runs each checker.

Stubs still raise ``NotWired``, which does not accept the update. A checker
that compares a secret returns false when the secret is empty.
"""

from __future__ import annotations

import asyncio
import inspect

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import NotWired
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
from kazsocial.options import gates

_NAMES = {"verify_webhook", "verify_signature", "hub_signature_matches"}


def test_an_empty_secret_refuses_every_webhook() -> None:
    asyncio.run(_every())


async def _every() -> None:
    refused: list[str] = []
    for module in gates.import_all("kazsocial"):
        for obj in vars(module).values():
            if inspect.isfunction(obj) and obj.__name__ in _NAMES:
                await _call(obj, f"{obj.__module__}.{obj.__name__}", refused)
            if not inspect.isclass(obj) or not issubclass(obj, Adapter) or obj is Adapter:
                continue
            try:
                inst = obj()
            except Exception:
                continue
            for name in _NAMES:
                if name not in obj.__dict__:
                    continue
                await _call(getattr(inst, name), f"{obj.__module__}.{obj.__name__}.{name}", refused)
    assert len(refused) >= 30
    assert "kazsocial.modules.channels.telegram.adapters.telegram.TelegramChannel.verify_webhook" in refused
    assert "kazsocial.modules.networks.instagram.adapters.network.hub_signature_matches" in refused
    assert "kazsocial.modules.networks.whatsapp.adapters.network.hub_signature_matches" in refused
    assert "kazsocial.modules.networks.messenger.adapters.network.hub_signature_matches" in refused
    channel = TelegramChannel()
    for headers in ({}, {"X-Telegram-Bot-Api-Secret-Token": ""}, {"X-Telegram-Bot-Api-Secret-Token": "x"}):
        assert await channel.verify_webhook(headers, b"{}", "") is False
        assert await channel.verify_webhook(headers, b"{}", " ") is False
    assert await channel.verify_webhook(
        {"X-Telegram-Bot-Api-Secret-Token": "hook"}, b"{}", "hook",
    ) is True
    bare = ChannelConnection(
        id=None, kind="channel.telegram", name="desk", adapter="channel.telegram",  # type: ignore[arg-type]
    )
    refused_connect = await channel.connect(None, bare, "http://127.0.0.1/hook")  # type: ignore[arg-type]
    assert refused_connect.ok is False


async def _call(func, label: str, refused: list[str]) -> None:
    args = []
    for name, param in inspect.signature(func).parameters.items():
        if name == "self":
            continue
        note = param.annotation
        text = note if isinstance(note, str) else getattr(note, "__name__", "")
        if name == "secret" and text == "bytes":
            args.append(b"")
        elif name == "secret":
            args.append("")
        elif name == "body":
            args.append(b"")
        elif name == "header":
            args.append("")
        elif name in {"headers", "query"}:
            args.append({})
        else:
            args.append(None)
    try:
        result = func(*args)
        if inspect.isawaitable(result):
            result = await result
    except NotWired:
        refused.append(label)
        return
    assert result is not True, label
    refused.append(label)
