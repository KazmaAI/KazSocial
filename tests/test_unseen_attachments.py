"""A picture, a file or a recording the agent cannot see.

Nothing calls a network or a model. Every text is made up.
"""

from __future__ import annotations


from kazsocial.modules.networks.messenger.adapters.network import _message as messenger_message
from kazsocial.modules.networks.whatsapp.adapters.inbound import _message as whatsapp_message
from test_agent_flow import Model, _checked, _ctx, _go, _reply, _request, _text

_AT = "1780300000"


def _whatsapp(**more):
    message = {"from": "96500000000", "id": "m-1", "timestamp": _AT, **more}
    return whatsapp_message("phone", {}, message)


def _messenger(**message):
    item = {
        "sender": {"id": "person"}, "timestamp": 1780300000000,
        "message": {"mid": "m-1", **message},
    }
    return messenger_message("page", item, False)


def test_a_captioned_picture_keeps_its_words_and_says_there_is_more() -> None:
    item = _whatsapp(type="image", image={"caption": "Is this right?"})
    assert (item.text, item.has_attachment, item.unreadable) == ("Is this right?", True, False)
    item = _messenger(text="Is this right?", attachments=[{"type": "image"}])
    assert (item.text, item.has_attachment, item.unreadable) == ("Is this right?", True, False)


def test_only_an_attachment_goes_to_a_person() -> None:
    for item in (_whatsapp(type="audio", audio={}), _messenger(attachments=[{"type": "image"}])):
        assert item.has_attachment and item.unreadable and not item.text


def test_plain_words_have_no_attachment() -> None:
    assert not _whatsapp(type="text", text={"body": "Hello"}).has_attachment
    assert not _messenger(text="Hello").has_attachment


def test_the_agent_is_told_and_the_draft_waits_for_a_person() -> None:
    runtime = _checked(model=Model(_reply("I cannot see what you attached.")))
    result = _go(runtime.run(
        _ctx(), _request("Is this right?", unseen_attachment=True), may_wait=False))
    assert "cannot see" in _text(runtime.model.calls[0])
    assert result.draft.needs_human
    assert "cannot be seen" in result.draft.escalation_reason


def test_a_message_without_one_is_told_nothing() -> None:
    runtime = _checked()
    _go(runtime.run(_ctx(), _request(), may_wait=False))
    assert "cannot see" not in _text(runtime.model.calls[0])


def test_the_row_keeps_the_fact() -> None:
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "src/kazsocial/modules/conversations"
    sql = (source / "migrations/0063_has_attachment.sql").read_text("utf-8")
    assert "has_attachment boolean not null default false" in sql
