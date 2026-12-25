"""Instagram behind NetworkPort, against its own simulator. Every name and word is made up."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.ports import OutgoingContent, ProposedAction
from kazsocial.modules.networks.instagram.adapters.network import InstagramNetwork
from kazsocial.modules.networks.instagram.ports import (
    PUBLISH, InstagramPublish, PublishKind,
)
from kazsocial.modules.networks.instagram.simulator import (
    ACCOUNT, PERSON, InstagramSimulator, check_doubles, comment, message,
)
from kazsocial.options.gates import lent_stand_ins
from kazsocial.testing.permits import _permit_for_check

_AT = 1_700_000_000_000
_REF = "secret://00000000-0000-7000-8000-0000000000bb"


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")


def _network(sim: InstagramSimulator) -> InstagramNetwork:
    config = lent_stand_ins(InstagramNetwork)
    config.update(check_doubles())
    config["http"] = sim
    config.update(app_id="1", app_secret_ref=_REF, verify_token_ref=_REF)
    return InstagramNetwork(config)


def _call(sim: InstagramSimulator, method: str, action: str, *target, content=None):
    ctx, account = _ctx(), uuid4()
    permit = _permit_for_check(
        ctx.tenant_id, action, "instagram.network", str(account), "", "")
    said = () if content is None else (content,)
    return asyncio.run(getattr(_network(sim), method)(ctx, permit, account, *target, *said))


def _say(text: str = "Made up answer.", **extras: object) -> OutgoingContent:
    return OutgoingContent(text=text, language="en", extras={"effect_id": uuid4(), **extras})


def test_receive_takes_messages_comments_and_deletions() -> None:
    sim = InstagramSimulator()
    gone = message("made up", _AT, number=2)
    gone["message"] = {"mid": "made-up-mid-9", "is_deleted": True}
    reply = message("made up", _AT, number=3)
    reply["message"]["reply_to"] = {"story": {"id": "1", "url": "https://example.test/a"}}
    bad = message("made up", _AT, number=4)
    bad["sender"] = 7
    _headers, body = sim.webhook(
        messaging=(bad, message("made up", _AT), gone, reply), changes=(comment("made up"),))
    found = asyncio.run(_network(sim).receive({}, body))
    assert [item.kind for item in found] == [
        "instagram.private_message", "instagram.message_deleted", "instagram.story.reply",
        "instagram.comment",
    ]
    assert found[0].external_account_id == ACCOUNT
    assert found[0].reply_window_ends_at == found[0].occurred_at + timedelta(hours=24)
    assert found[3].conversation_external_id is None


def test_the_floors_tell_a_reply_from_a_private_one() -> None:
    net = _network(InstagramSimulator())

    class Comment(ProposedAction):
        __slots__ = ()
        answered_kind = "instagram.comment"
        answered_at = datetime.now(timezone.utc) - timedelta(days=8)
        reply_window_open = False

    def said(action: str) -> dict:
        proposed = Comment(action, uuid4(), interaction_id=uuid4(), person_id=uuid4(), text="a")
        return {v.floor_id: v for v in asyncio.run(net.check(None, proposed))}

    public = said("conversations.reply")
    assert public["instagram.floor.standard_window"].allowed is True
    assert public["instagram.floor.no_hidden_reply"].needs_person is True
    assert said("instagram.private_reply")["instagram.floor.standard_window"].allowed is False
    assert said("conversations.send_private")["instagram.floor.engaged_first"].allowed is False


def test_a_private_reply_names_the_comment() -> None:
    sim = InstagramSimulator()
    result = _call(sim, "send_private", "instagram.private_reply", "300", content=_say())
    assert result.outcome is Outcome.DONE
    assert json.loads(sim.requests[-1].body)["recipient"] == {"comment_id": "300"}
    result = _call(sim, "send_private", "conversations.send_private", PERSON, content=_say())
    assert json.loads(sim.requests[-1].body)["recipient"] == {"id": PERSON}
    long = _call(sim, "send_private", "conversations.send_private", PERSON, content=_say("x" * 1000))
    assert long.outcome is Outcome.REFUSED


def test_a_private_reply_refuses_a_direct_message_permit() -> None:
    """A permit for a direct message does not let a private reply leave."""
    sim = InstagramSimulator()
    result = _call(
        sim, "reply_privately", "conversations.send_private", "300", content=_say())
    assert result.outcome is Outcome.REFUSED
    assert sim.requests == []


def test_a_hidden_comment_gets_no_reply() -> None:
    sim = InstagramSimulator()
    assert _call(sim, "reply", "conversations.reply", "300", content=_say()).external_id == "900"
    sim.hidden = True
    assert _call(sim, "reply", "conversations.reply", "300", content=_say()).outcome is Outcome.REFUSED
    assert urlsplit(sim.requests[-1].url).path.endswith("/300")


def test_delete_needs_its_own_permit() -> None:
    sim = InstagramSimulator()
    assert _call(sim, "delete", "conversations.reply", "300").outcome is Outcome.REFUSED
    assert sim.requests == []
    assert _call(sim, "delete", "instagram.comment.delete", "300").outcome is Outcome.DONE
    sim.status = 500
    assert _call(sim, "delete", "instagram.comment.delete", "300").outcome is Outcome.UNKNOWN


def test_an_image_is_published_only_under_the_limit() -> None:
    sim = InstagramSimulator()
    image = _say("caption", **{PUBLISH: InstagramPublish(
        PublishKind.IMAGE, media_url="https://example.test/a.jpg")})
    assert _call(sim, "publish", "instagram.publish.image", content=image).external_id == "700"
    assert parse_qs(urlsplit(sim.requests[-1].url).query)["creation_id"] == ["600"]
    sim.used = 50
    with pytest.raises(RefusedBeforeEffect):
        _call(sim, "publish", "instagram.publish.image", content=image)
    reel = _say("", **{PUBLISH: InstagramPublish(PublishKind.REEL, media_url="https://x.test/a")})
    assert _call(sim, "publish", "instagram.publish.reel", content=reel).outcome is Outcome.REFUSED


def test_connecting_finds_the_linked_account() -> None:
    sim = InstagramSimulator()
    net, ctx = _network(sim), _ctx()
    started = asyncio.run(net.start_connect(ctx, uuid4(), "https://example.test/back"))
    account = asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
    assert (account.external_id, account.handle) == (ACCOUNT, "made_up")


def test_what_stays_unwired_and_what_cannot_be_told() -> None:
    net = _network(InstagramSimulator())
    for call in (net.fetch_new(None, None, None), net.deletions(None, None, None)):
        with pytest.raises(NotWired):
            asyncio.run(call)
    assert asyncio.run(net.reconcile(_ctx(), uuid4(), uuid4())).outcome is Outcome.UNKNOWN


@pytest.mark.parametrize("cut", [False, True])
def test_connecting_again_destroys_the_old_token_only_once_the_new_one_is_stored(cut) -> None:
    old, destroyed = uuid4(), []

    class Database:
        async def transaction(self, _ctx, work):
            class Session:
                async def fetch_value(self, *_):
                    return old

                async def execute(self, sql, *_):
                    if cut and sql.startswith("insert into instagram_account_details"):
                        raise ConnectionError("made up cut")
                    return 1

                async def fetch_one(self, *_):
                    return None

            return await work(Session())

    net = _network(InstagramSimulator())
    ctx = _ctx()
    started = asyncio.run(net.start_connect(ctx, uuid4(), "https://example.test/back"))
    delete = net.config["secrets"].delete

    async def noted(_ctx, ref):
        destroyed.append(ref.id)
        return await delete(_ctx, ref)

    net.config["secrets"].delete = noted
    keep, inner = net.config["database"], Database()

    class Both:
        """The sign-in state from the stand-in, the account row from the fake."""

        async def transaction(self, ctx_, work):
            if work.__name__ == "keep":
                return await inner.transaction(ctx_, work)
            return await keep.transaction(ctx_, work)

        read = transaction

    net.config["database"] = Both()
    if cut:
        with pytest.raises(ConnectionError):
            asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
        assert old not in destroyed
    else:
        asyncio.run(net.finish_connect(ctx, started.state, "made-up-code"))
        assert old in destroyed

