"""Conversations options: the inbox that every network shares, still unwired."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from kazmax.kernel.errors import NotWired
from kazmax.modules.conversations.options import OPTIONS
from kazmax.modules.conversations.services.inbox import InboxService
from kazmax.options.registry import all_options
from kazmax.ui.pages import Pages


def test_conversations_catalogue_counts() -> None:
    """The X floor stays on X. Conversations has its own count."""
    py = sum(1 for opt in OPTIONS if opt.anchor.startswith("py:"))
    tables = sum(1 for opt in OPTIONS if opt.anchor.startswith("table:"))
    assert py == 34
    assert tables == 11


def test_the_inbox_service_is_not_wired() -> None:
    declared = {opt.id for opt in all_options()}
    service = InboxService(None)  # type: ignore[arg-type]
    expected = {
        "items": "conversations.inbox.list",
        "item": "conversations.inbox.get",
        "add": "conversations.inbox.add",
        "assign": "conversations.inbox.assign",
        "set_status": "conversations.inbox.status",
        "snooze": "conversations.inbox.snooze",
        "label": "conversations.inbox.label",
        "escalate": "conversations.inbox.escalate",
        "counts": "conversations.inbox.counts",
        "dismiss": "conversations.inbox.dismiss",
        "draft_reply": "conversations.inbox.reply",
    }
    for name, func in vars(InboxService).items():
        if name.startswith("_") or not inspect.iscoroutinefunction(func):
            continue
        method = getattr(service, name)
        args = [None] * len(inspect.signature(method).parameters)
        with pytest.raises(NotWired) as caught:
            asyncio.run(method(*args))
        assert caught.value.option_id == expected[name]
        assert caught.value.option_id in declared


def test_the_inbox_and_conversation_pages_keep_their_names() -> None:
    assert Pages.inbox.id == "inbox"
    assert Pages.inbox.path == "/inbox"
    assert Pages.conversation.id == "conversation"
    assert Pages.conversation.path == "/inbox/{conversation_id}"
