"""Pictures and files that people send: the agent is told it has not seen them.

Every name, id and word here is made up. Nothing is fetched or downloaded.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from kazsocial.modules.conversations.ports import (
    UNSEEN_ATTACHMENT_FACT, Interaction, ReceivedInteraction,
)
from kazsocial.modules.networks.instagram.adapters.network import _message as instagram
from kazsocial.modules.networks.messenger.adapters.network import _message as messenger
from kazsocial.modules.networks.whatsapp.adapters.inbound import _message as whatsapp
from kazsocial.modules.runtime.services.host import Host

SRC = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"
_AT = 1_700_000_000_000


def _meta(read, **message):
    return read("made-up-page", {
        "sender": {"id": "made-up-person"}, "timestamp": _AT,
        "message": {"mid": "made-up-mid", **message}}, False)


def _whats(kind: str, **body):
    return whatsapp("made-up-phone", {}, {
        "type": kind, "from": "made-up-person", "id": "made-up-id",
        "timestamp": "1700000000", kind: body})


@pytest.mark.parametrize("read", [instagram, messenger])
def test_a_picture_alone_is_recorded_not_dropped(read) -> None:
    item = _meta(read, attachments=[{"type": "image", "payload": {"url": "https://a.test/x"}}])
    assert item is not None and item.unseen_attachment and item.text == ""
    # Nothing of the attachment is kept: not even where it is.
    assert "a.test" not in repr(item)


@pytest.mark.parametrize("read", [instagram, messenger])
def test_words_with_a_picture_are_read_and_the_picture_is_named(read) -> None:
    item = _meta(read, text="look", attachments=[{"type": "image"}])
    assert (item.text, item.unseen_attachment) == ("look", True)
    assert _meta(read, text="look").unseen_attachment is False


@pytest.mark.parametrize("read", [instagram, messenger])
def test_a_message_with_nothing_is_still_nothing(read) -> None:
    assert _meta(read) is None


def test_instagram_says_what_it_cannot_show() -> None:
    assert _meta(instagram, is_unsupported=True).unseen_attachment


@pytest.mark.parametrize("kind", ["image", "video", "document", "audio", "sticker"])
def test_whatsapp_names_every_picture_and_file(kind: str) -> None:
    assert _whats(kind, id="1").unseen_attachment


def test_whatsapp_reads_the_caption_and_names_the_picture() -> None:
    item = _whats("image", caption="look")
    assert (item.text, item.unseen_attachment, item.unreadable) == ("look", True, False)
    assert _whats("text", body="hello").unseen_attachment is False


def test_the_fields_and_the_fact_are_there_in_both_languages() -> None:
    for kind in (ReceivedInteraction, Interaction):
        assert kind.__dataclass_fields__["unseen_attachment"].default is False
    assert "not seen" in UNSEEN_ATTACHMENT_FACT and "لم تر" in UNSEEN_ATTACHMENT_FACT
    assert ReceivedInteraction.__dataclass_fields__["automated"].default is False


def test_the_host_carries_both_statements() -> None:
    source = inspect.getsource(Host._keep)
    assert "unseen_attachment=item.unseen_attachment" in source
    assert "suspected_bot=item.automated" in source


def test_a_platforms_statement_is_not_taken_back_by_a_later_message() -> None:
    source = (SRC / "conversations" / "adapters" / "store_sql.py").read_text(encoding="utf-8")
    assert "suspected_bot = conv_people.suspected_bot or excluded.suspected_bot" in source


def test_a_message_without_words_goes_to_a_person() -> None:
    source = (SRC / "conversations" / "adapters" / "store_sql.py").read_text(encoding="utf-8")
    assert "item = replace(item, unreadable=True)" in source
    assert "'escalated'" in source and "_UNSEEN" in source
    sql = (SRC / "conversations" / "migrations" / "0061_unseen.sql").read_text(encoding="utf-8")
    assert "unseen_attachment boolean not null default false" in sql
