"""Editing a draft from chat: an edit is never an approval, and words are taken once."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.kernel.i18n import Locale
from kazsocial.modules.channels.ports import CAPABILITIES, Capability, ChannelKind, ChatType, MessageKind
from kazsocial.modules.channels.services.desk import ApprovalDesk, approval_card, can_reply

run = asyncio.run
CARD = uuid4()


def test_the_edit_button_is_asked_for_and_is_in_both_languages() -> None:
    assert [b.label for b in approval_card("t", CARD, Locale.EN).buttons] == ["Approve", "Reject"]
    english = approval_card("t", CARD, Locale.EN, edit=True).buttons
    assert [b.label for b in english] == ["Approve", "Reject", "Edit"]
    assert english[2].payload == f"edit:{CARD}"
    assert approval_card("t", CARD, Locale.AR, edit=True).buttons[2].label == "تعديل"
    assert approval_card("t", CARD, Locale.EN, buttons=False, edit=True).buttons == ()


def test_only_an_app_that_can_reply_gets_the_button() -> None:
    assert can_reply(CAPABILITIES[ChannelKind.TELEGRAM])
    assert not can_reply(frozenset({Capability.BUTTONS, Capability.EDITS}))
    assert not can_reply(CAPABILITIES[ChannelKind.SMS])


def _message(text: str, **extra) -> SimpleNamespace:
    fields = {"kind": MessageKind.TEXT, "text": text, "command": None, "files": (),
              "chat_type": ChatType.DIRECT, "chat_id": "101", "sender_id": "7"}
    return SimpleNamespace(**{**fields, **extra})


class _Untouched:
    async def transaction(self, ctx, work):
        raise AssertionError("nothing is read for these words")


def test_a_command_a_file_and_a_group_message_are_never_the_draft() -> None:
    async def revise(*args):
        raise AssertionError("never")

    desk = ApprovalDesk(_Untouched(), None, None, None, effects=object(), revise=revise)
    for message in (
        _message("/start"), _message("words", command="start"), _message("words", files=("f",)),
        _message("words", chat_type=ChatType.GROUP), _message("   "),
        _message("words", kind=MessageKind.COMMAND),
    ):
        run(desk._take_edit(None, SimpleNamespace(id=uuid4()), message))


def test_without_a_reviser_no_words_are_taken() -> None:
    desk = ApprovalDesk(_Untouched(), None, None, None, effects=object())
    run(desk._take_edit(None, SimpleNamespace(id=uuid4()), _message("new words")))


def test_words_over_the_limit_are_refused_with_the_limit_named() -> None:
    class _Open:
        async def transaction(self, ctx, work):
            return uuid4()

    async def limit(ctx, draft_id):
        return 5

    said = []

    async def say(ctx, connection, chat, words, key):
        said.append(words)

    desk = ApprovalDesk(_Open(), None, None, None, limit=limit)
    desk._say = say
    bot = SimpleNamespace(id=uuid4())
    ctx = SimpleNamespace(tenant_id=uuid4())
    message = _message("abcdef", external_id="1")
    assert run(desk._fits(ctx, bot, message, "abcdef")) is False
    assert "5" in said[0]
    assert run(desk._fits(ctx, bot, message, "abcde")) is True and len(said) == 1
