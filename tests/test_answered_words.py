"""What a message answers: from our record, or from the network, fenced and bounded."""

from __future__ import annotations

from types import SimpleNamespace

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.fence import FenceSource
from kazsocial.modules.conversations.ports import AnsweredText, AnsweredWordsPort, Visibility
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.networks.instagram.adapters.network import InstagramNetwork
from test_agent_flow import _ctx, _go


class _Network(AnsweredWordsPort):
    def __init__(self, *said, fails=False) -> None:
        self.said, self.fails, self.asked = said, fails, []

    async def answered(self, ctx, account_id, external_id):
        self.asked.append(external_id)
        if self.fails:
            raise ConfigError("down")
        return self.said


class _Record:
    def __init__(self, ours: str = "") -> None:
        self.ours = ours

    async def publication_by_external_id(self, ctx, account_id, external_id):
        return SimpleNamespace(draft_id="d") if self.ours else None

    async def versions(self, ctx, draft_id):
        return (SimpleNamespace(text=self.ours),)


def _ask(network, record, visibility=Visibility.PUBLIC, parent="p-1"):
    flows = object.__new__(FlowService)
    flows._conversations, flows._adapters, flows._network = record, None, network
    message = SimpleNamespace(
        account_id="a", network="made-up", external_id="c-1", visibility=visibility,
        in_reply_to_external_id=parent)
    return _go(flows._answered(_ctx(), message))


def test_our_own_post_comes_from_the_record_and_the_network_is_not_asked() -> None:
    network = _Network(AnsweredText("x"))
    (said,) = _ask(network, _Record("We opened a new berth."))
    assert said.text == "We opened a new berth." and said.source is FenceSource.NETWORK_POST
    assert not network.asked


def test_the_network_says_what_the_record_does_not_hold_and_it_is_bounded() -> None:
    network = _Network(*[AnsweredText("word " * 400)] * 9)
    said = _ask(network, _Record(), parent=None)
    assert len(said) == 4 and all(len(item.text) <= 500 for item in said)
    assert network.asked == ["c-1"] and said[0].source is FenceSource.NETWORK_MENTION


def test_a_private_message_asks_nothing_and_a_failure_gives_nothing() -> None:
    network = _Network(AnsweredText("x"))
    assert _ask(network, _Record(), Visibility.PRIVATE) == () and not network.asked
    assert _ask(_Network(fails=True), _Record()) == ()


def test_instagram_says_what_a_comment_hangs_under() -> None:
    assert issubclass(InstagramNetwork, AnsweredWordsPort)
