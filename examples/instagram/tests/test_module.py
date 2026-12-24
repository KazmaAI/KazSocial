"""What the adapter reads and refuses. No socket is opened and nothing is sent."""

from __future__ import annotations

import asyncio
import json

from kazsocial.modules.conversations.ports import Visibility, answering_with, verifying_with
from kazsocial_instagram_network.adapters.network import InstagramNetwork
from kazsocial_instagram_network.simulator import comment, delivery, edit, message

SECRET = "made-up-app-secret"


def received(*items):
    headers, body = delivery(SECRET, ("acct", list(items)))
    adapter = InstagramNetwork()
    with verifying_with(SECRET):
        assert asyncio.run(adapter.verify_webhook(headers, body)) is True
        assert asyncio.run(adapter.verify_webhook(headers, body + b" ")) is False
    return asyncio.run(adapter.receive(headers, body))


def test_comment_and_message_are_different_kinds() -> None:
    found = received(comment("u1", "c1", "hi"), message("u2", "m1", "hello"))
    assert [(i.kind, i.visibility) for i in found] == [
        ("igdm.comment", Visibility.PUBLIC), ("igdm.message", Visibility.PRIVATE)]


def test_edit_unsent_unsupported_and_echo() -> None:
    gone = {"sender": {"id": "u"}, "timestamp": 1700000000000,
            "message": {"mid": "m2", "is_deleted": True}}
    echo = message("acct", "m4", "our own", is_echo=True)
    found = received(edit("u", "m1", "new"), gone, message("u", "m3", "", is_unsupported=True), echo)
    assert [i.kind for i in found] == ["igdm.message", "igdm.message_deleted", "igdm.message"]
    assert found[0].edited_at is not None and found[0].text == "new"
    assert found[2].unreadable is True


def test_the_instagram_login_comment_shape() -> None:
    body = json.dumps({"object": "instagram", "entry": [{
        "id": "acct", "time": 1700000000, "field": "comments",
        "value": {"id": "c9", "from": {"id": "u", "username": "n"}, "text": "hi"}}]}).encode()
    found = asyncio.run(InstagramNetwork().receive({}, body))
    assert [i.external_id for i in found] == ["c9"]


def test_the_challenge() -> None:
    query = {"hub.mode": "subscribe", "hub.verify_token": "t", "hub.challenge": "7"}
    adapter = InstagramNetwork()
    with answering_with("t"):
        assert asyncio.run(adapter.accept_challenge(query)) == "7"
    with answering_with("other"):
        assert asyncio.run(adapter.accept_challenge(query)) is None
    assert asyncio.run(adapter.accept_challenge(query)) is None


def test_no_permit_sends_nothing() -> None:
    class Fake:
        calls: list = []

        async def request(self, ctx, request):
            self.calls.append(request)

    adapter = InstagramNetwork({"http": Fake()})
    asyncio.run(adapter.reply(None, None, "a", "c", None))
    asyncio.run(adapter.send_private(None, None, "a", "u", None))
    assert Fake.calls == []
