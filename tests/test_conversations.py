"""Conversations options: the inbox that every network shares, still unwired."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.options import Status
from kazsocial.modules.conversations.options import OPTIONS
from kazsocial.modules.conversations.services.drafts import DraftService
from kazsocial.modules.conversations.services.inbox import InboxService
from kazsocial.modules.conversations.services.private import PeopleService, PrivateTextService, ThreadService
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.options.registry import all_options
from kazsocial.ui.pages import Pages


def test_conversations_catalogue_counts() -> None:
    """The X floor stays on X. Conversations has its own count."""
    py = sum(1 for opt in OPTIONS if opt.anchor.startswith("py:"))
    tables = sum(1 for opt in OPTIONS if opt.anchor.startswith("table:"))
    # Approvals stayed. The four shared tools moved to the tools module.
    # conv_intake_work is the fifteenth table option, conv_reply_tokens the sixteenth,
    # conv_delivery_reports the seventeenth, conv_opt_out_words the eighteenth,
    # conv_opt_out_reports the nineteenth.
    assert py == 53
    assert tables == 20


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


def _each_method_raises_its_option(service: object, cls: type, expected: dict[str, str]) -> None:
    declared = {opt.id for opt in all_options()}
    wired = {opt.id for opt in all_options() if opt.status is Status.WIRED}
    seen = []
    for name, func in vars(cls).items():
        if name.startswith("_") or not inspect.iscoroutinefunction(func):
            continue
        if expected[name] in wired:
            continue
        seen.append(name)
        method = getattr(service, name)
        positional = [
            p for p in inspect.signature(method).parameters.values()
            if p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        ]
        args = [None] * len(positional)
        with pytest.raises(NotWired) as caught:
            asyncio.run(method(*args))
        assert caught.value.option_id == expected[name]
        assert caught.value.option_id in declared
    assert sorted(seen) == sorted(name for name, option_id in expected.items() if option_id not in wired)


def test_every_draft_and_flow_method_raises_not_wired() -> None:
    """A stub's signature is the product. Each method still names its option."""
    _each_method_raises_its_option(DraftService(None), DraftService, {  # type: ignore[arg-type]
        "list": "conversations.draft.list",
        "get": "conversations.draft.get",
        "create": "conversations.draft.create",
        "edit": "conversations.draft.edit",
        "versions": "conversations.draft.versions",
        "restore": "conversations.draft.restore",
        "submit": "conversations.draft.submit",
        "schedule": "conversations.draft.schedule",
        "unschedule": "conversations.draft.unschedule",
        "withdraw": "conversations.draft.withdraw",
        "delete": "conversations.draft.delete",
        "publish": "conversations.draft.publish",
        "set_state": "conversations.draft.state",
        "publication": "conversations.publication.get",
        "publications": "conversations.publication.list",
    })
    _each_method_raises_its_option(FlowService(None), FlowService, {  # type: ignore[arg-type]
        "create": "flows.create",
        "flows": "flows.list",
        "get": "flows.get",
        "try_message": "flows.try",
        "update": "flows.update",
        "pause": "flows.pause",
        "resume": "flows.resume",
        "archive": "flows.archive",
        "match": "flows.match",
        "run": "flows.run",
        "reply_now": "flows.reply_now",
        "draft_from_brief": "flows.draft_from_brief",
        "draft_thread": "flows.draft_thread",
        "draft_variants": "flows.draft_variants",
        "translate_draft": "flows.translate_draft",
        "quote_now": "flows.quote_now",
        "reply_private": "flows.reply_private",
        "send_private": "flows.send_private",
        "draft_template": "flows.draft_template",
    })
    _each_method_raises_its_option(PeopleService(None), PeopleService, {  # type: ignore[arg-type]
        "subject_digest": "conversations.people.subject_digest",
    })
    _each_method_raises_its_option(ThreadService(None), ThreadService, {  # type: ignore[arg-type]
        "list": "conversations.thread.list",
        "get": "conversations.thread.get",
        "read": "conversations.thread.read",
        "archive": "conversations.thread.archive",
        "block": "conversations.thread.block",
        "draft_reply": "conversations.thread.draft_reply",
        "opt_out": "conversations.private.opt_out",
    })
    _each_method_raises_its_option(PrivateTextService(None), PrivateTextService, {  # type: ignore[arg-type]
        "clear_expired_private_text": "conversations.job.clear_expired_private_text",
        "check_deletion_deadline": "conversations.job.deletion_deadline",
    })


def test_the_inbox_and_conversation_pages_keep_their_names() -> None:
    assert Pages.inbox.id == "inbox"
    assert Pages.inbox.path == "/inbox"
    assert Pages.conversation.id == "conversation"
    assert Pages.conversation.path == "/inbox/{conversation_id}"
