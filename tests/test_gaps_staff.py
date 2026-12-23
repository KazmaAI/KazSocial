"""The gaps a module outside the repository found in what staff see and decide."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import test_runtime_repair as repair
import test_text_survival as survival
import test_approved_then_erased as erased
from kazmax.kernel.errors import RefusedBeforeEffect
from kazmax.modules.channels.ports import SentMessage
from kazmax.modules.governor.ports import KillScope
from kazmax.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_QUOTE = survival._QUOTE


class _Cards:
    """What the chat app was asked to replace or delete."""

    def __init__(self, fails: int = 0) -> None:
        self.replaced: list = []
        self.deleted: list = []
        self.fails = fails

    async def update_card(self, ctx, connection, chat_id, external_id, card):
        del ctx, connection
        if self.fails:
            self.fails -= 1
            raise RefusedBeforeEffect("Not now. ليس الآن.", reason="rate_limited")
        self.replaced.append((chat_id, external_id, card))

    async def delete_message(self, ctx, connection, chat_id, external_id):
        del ctx, connection
        self.deleted.append((chat_id, external_id))


async def _carded(ready, *, private: bool = False, fails: int = 0):
    """A reply waiting for approval whose card the chat app holds as msg-7."""
    world, case = await survival._case(ready, private=private)
    await ready.migrator.execute(
        "update channel_messages set external_message_id = 'msg-7' "
        f"where approval_request_id = '{case['request']}'")
    cards = _Cards(fails)
    world.channel.update_card = cards.update_card
    world.channel.delete_message = cards.delete_message
    return world, case, cards


async def _resume(world) -> None:
    await world.flows._resume_completed(world.ctx)


async def _cleanup(ready, case, column: str) -> str:
    return await ready.migrator.fetch_text(
        f"select coalesce(max(c.{column}::text), '') from channel_card_cleanups c "
        "join channel_messages m on m.id = c.message_id "
        f"where m.approval_request_id = '{case['request']}'")


async def _due_now(ready) -> None:
    await ready.migrator.execute(
        "update channel_card_cleanups set next_attempt_at = now() where finished_at is null")


def _says_gone_only(card) -> None:
    said = " ".join((card.title, card.body, card.text_fallback))
    assert _QUOTE not in said and "approve" not in said.lower()
    assert card.buttons == ()
    assert "no longer" in card.body or "لم يعد" in card.body


async def _edited(ready, world, case) -> None:
    await ready.migrator.execute(
        "update conv_drafts set superseded_at = now(), state = 'discarded' "
        f"where id = '{case['draft']}'")


# -- D1: a card whose words are gone is replaced -----------------------------

_GONE = [erased._opted_out, erased._expired, erased._deleted_post, erased._deleted_person, _edited]
_IDS = ["opt-out", "expiry", "content-deleted", "person-deleted", "edited"]


@pytest.mark.parametrize("gone", _GONE, ids=_IDS)
def test_the_card_of_a_gone_message_is_replaced(ready, gone) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, cards = await _carded(ready, private=gone is erased._expired)
        await _resume(world)
        assert cards.replaced == []
        await gone(ready, world, case)
        await _resume(world)
        await _resume(world)
        ((chat, message, card),) = cards.replaced
        assert (chat, message) == ("chat", "msg-7")
        _says_gone_only(card)
        assert cards.deleted == []
        assert await _cleanup(ready, case, "outcome") == "replaced"

    run(scenario())


def test_a_decided_card_is_replaced_too(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, cards = await _carded(ready)
        world.channel.press(f"approve:{case['card']}")
        await world.desk.receive(world.ctx, {}, b"{}")
        await erased._deleted_post(ready, world, case)
        await _resume(world)
        ((_chat, _message, card),) = cards.replaced
        _says_gone_only(card)

    run(scenario())


def test_no_stop_switch_keeps_the_words_on_a_card(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, cards = await _carded(ready)
        await PostgresKillSwitch({"database": ready.app}).engage(
            world.ctx, KillScope.TENANT, "stop")
        await erased._deleted_post(ready, world, case)
        try:
            await _resume(world)
        except Exception:  # noqa: BLE001 - what the switch stops is not asked here
            pass
        assert len(cards.replaced) == 1

    run(scenario())


def test_a_card_that_could_not_be_replaced_is_tried_again(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, cards = await _carded(ready, fails=1)
        await erased._deleted_post(ready, world, case)
        await _resume(world)
        await _resume(world)  # not before its stored time
        assert cards.replaced == [] and cards.fails == 0
        assert await ready.migrator.fetch_text(
            "select (next_attempt_at > now())::text from channel_card_cleanups c "
            "join channel_messages m on m.id = c.message_id "
            f"where m.approval_request_id = '{case['request']}'") in ("t", "true")
        assert await world.flows._next_resume_at(world.ctx) is not None
        await _due_now(ready)
        await _resume(world)
        assert len(cards.replaced) == 1

    run(scenario())


@pytest.mark.parametrize("has, outcome", [
    ({"deletes"}, "deleted"), (set(), "unreachable"),
], ids=["deletes-only", "neither"])
def test_a_channel_that_cannot_edit(ready, monkeypatch, has, outcome) -> None:  # noqa: F811
    from kazmax.modules.channels.ports import Capability
    from kazmax.modules.channels.services import desk

    async def scenario() -> None:
        world, case, cards = await _carded(ready)
        monkeypatch.setattr(
            desk, "channel_capabilities",
            lambda *args, **kwargs: frozenset(Capability(name) for name in has))
        await erased._deleted_post(ready, world, case)
        await _resume(world)
        assert cards.replaced == []
        assert cards.deleted == ([("chat", "msg-7")] if outcome == "deleted" else [])
        assert await _cleanup(ready, case, "outcome") == outcome
        if outcome == "unreachable":
            assert await ready.migrator.fetch_text(
                "select count(*)::text from domain_events "
                "where event_type = 'channel.card_not_cleared' "
                f"and tenant_id = '{repair._RESUME_TENANT}'") == "1"

    run(scenario())


def test_a_card_noted_after_its_words_were_removed_is_replaced(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, cards = await _carded(ready)
        await erased._deleted_post(ready, world, case)
        await ready.migrator.execute(
            "insert into channel_messages (id, tenant_id, connection_id, direction, "
            "external_chat_id, external_message_id, member_id, kind, body, "
            "approval_request_id) select gen_random_uuid(), tenant_id, connection_id, "
            "direction, external_chat_id, 'msg-8', member_id, kind, "
            f"'{_QUOTE}', approval_request_id from channel_messages "
            f"where approval_request_id = '{case['request']}'")
        assert await ready.migrator.fetch_text(
            "select count(*)::text from channel_messages "
            f"where approval_request_id = '{case['request']}' and body is not null") == "0"
        await _resume(world)
        assert sorted(message for _chat, message, _card in cards.replaced) == ["msg-7", "msg-8"]

    run(scenario())


# -- D2: an edit keeps none of the old words ----------------------------------

def test_an_edit_clears_what_was_drafted_from_the_old_words(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world, case, _cards = await _carded(ready)
        await ready.migrator.execute(
            "insert into draft_comments (id, tenant_id, request_id, author_member_id, body) "
            f"values (gen_random_uuid(), '{repair._RESUME_TENANT}', '{case['request']}', "
            f"'{world.member}', '{_QUOTE}')")
        world.channel.press(f"reject:{case['card']}")
        await world.desk.receive(world.ctx, {}, b"{}")
        await _edited(ready, world, case)
        for table, column, where in (
            ("conv_draft_versions", "text || note", f"draft_id = '{case['draft']}'"),
            ("channel_messages", "coalesce(body, '')",
             f"approval_request_id = '{case['request']}'"),
            ("draft_comments", "body", f"request_id = '{case['request']}'"),
        ):
            assert await ready.migrator.fetch_text(
                f"select coalesce(string_agg({column}, ''), '') from {table} "
                f"where {where}") == "", table
        # Who decided what stays.
        assert await ready.migrator.fetch_text(
            "select decision from approval_decisions "
            f"where request_id = '{case['request']}'") == "reject"

    run(scenario())


# -- D1: the chat apps in the repository can replace a card -------------------

def test_telegram_replaces_and_deletes_a_card() -> None:
    import json
    from types import SimpleNamespace

    from kazmax.modules.channels.services.desk import gone_card
    from kazmax.modules.channels.telegram.adapters.telegram import TelegramChannel
    from kazmax.modules.security.ports import SecretValue

    calls: list = []

    class _Http:
        async def request(self, ctx, request):
            method = request.url.rsplit("/", 1)[-1]
            calls.append((method, json.loads(request.body)))
            body = {"ok": True, "result": True}
            status = 200
            if len(calls) == 3:
                status, body = 400, {"ok": False, "description": "Bad Request: message is not modified"}
            return SimpleNamespace(status=status, body=json.dumps(body).encode())

    class _Vault:
        async def resolve(self, ctx, ref):
            return SecretValue("made-up-token")

    adapter = TelegramChannel({
        "http": _Http(), "base_url": "https://chat.invalid", "secrets": _Vault()})
    connection = SimpleNamespace(
        secret_refs={"bot_token": "secret://00000000-0000-7000-8000-0000000000aa"})

    async def scenario() -> None:
        await adapter.update_card(None, connection, "chat", "7", gone_card())
        await adapter.delete_message(None, connection, "chat", "7")
        await adapter.update_card(None, connection, "chat", "7", gone_card())  # already so

    run(scenario())
    assert [method for method, _ in calls] == ["editMessageText", "deleteMessage", "editMessageText"]
    assert calls[0][1]["reply_markup"] == {"inline_keyboard": []}
    assert calls[0][1]["message_id"] == 7


def test_the_slack_example_replaces_its_card() -> None:
    import asyncio
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    from kazmax.modules.channels.services.desk import gone_card
    from kazmax.modules.security.ports import OutboundResponse

    sys.path.insert(0, str(Path(__file__).parents[1] / "examples" / "slack"))
    from kazmax_slack_channel.adapters.channel import SlackChannel
    from kazmax_slack_channel.simulator import SlackChannelSimulator

    sim = SlackChannelSimulator()
    sim.cards.append({"text": "old words", "draft_id": "chat", "version": "shown"})

    async def scenario() -> None:
        server = await sim.serve()
        port = server.sockets[0].getsockname()[1]

        class _Http:
            async def request(self, ctx, request):
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                path = request.url.split(str(port), 1)[1]
                writer.write(
                    f"POST {path} HTTP/1.1\r\nContent-Length: {len(request.body)}\r\n\r\n"
                    .encode() + request.body)
                await writer.drain()
                raw = await reader.read()
                writer.close()
                return OutboundResponse(status=200, headers={}, body=raw.split(b"\r\n\r\n", 1)[1])

        adapter = SlackChannel({"http": _Http(), "base_url": f"http://127.0.0.1:{port}"})
        try:
            await adapter.update_card(SimpleNamespace(), None, "chat", "1", gone_card())
        finally:
            server.close()
            await server.wait_closed()

    run(scenario())
    assert "old words" not in sim.cards[0]["text"]


def test_the_discord_example_replaces_its_card() -> None:
    import json
    import sys
    from pathlib import Path

    from kazmax.modules.channels.services.desk import gone_card
    from kazmax.modules.security.ports import OutboundResponse

    sys.path.insert(0, str(Path(__file__).parents[1] / "examples" / "discord"))
    from kazmax_discord_channel.adapters.channel import DiscordChannel

    calls: list = []

    class _Http:
        async def request(self, ctx, request):
            calls.append(request)
            return OutboundResponse(status=200, headers={}, body=b"{}")

    run(DiscordChannel({"http": _Http()}).update_card(None, None, "chat", "msg-7", gone_card()))
    (request,) = calls
    assert request.method == "PATCH" and request.url.endswith("/messages/msg-7")
    assert json.loads(request.body)["components"] == []
