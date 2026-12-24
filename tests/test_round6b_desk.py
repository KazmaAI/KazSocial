"""Round 6 repairs of the approval desk and the chat apps.

Intake 0 to 3 and modules 1, 3 and 13 of the round 6 review. No live host:
every chat app here is a stand-in or a fake transport.
"""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

import test_round4_approval as round4
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import (
    ChannelConnection, ChatType, IncomingMessage, MessageKind, SentMessage,
)
from kazsocial.modules.channels.services.desk import approval_card, link_code
from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
from kazsocial.modules.security.ports import OutboundResponse, SecretValue
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


# -- Telegram, with a fake transport -------------------------------------------


class _Http:
    def __init__(self, status: int = 200, body: bytes = b'{"ok":true,"result":{"message_id":7}}',
                 error: Exception | None = None) -> None:
        self.status, self.body, self.error = status, body, error
        self.requests: list = []

    async def request(self, ctx, request):
        del ctx
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return OutboundResponse(status=self.status, headers={}, body=self.body)


class _Vault:
    def __init__(self, error: Exception | None = None, value: str = "made-up-token") -> None:
        self.error, self.value = error, value

    async def resolve(self, ctx, ref):
        del ctx, ref
        if self.error is not None:
            raise self.error
        return SecretValue(self.value)


def _telegram(http, vault=None) -> TelegramChannel:
    return TelegramChannel({
        "base_url": "http://127.0.0.1:1", "secrets": vault or _Vault(), "http": http,
        "allow_private": True,
    })


def _connection(kind: str = "channel.telegram") -> ChannelConnection:
    return ChannelConnection(
        id=new_id(), kind=kind, name="desk", adapter=kind,
        secret_refs={"bot_token": f"secret://{uuid4()}"},
    )


async def _send(channel) -> SentMessage:
    return await channel.send_card(
        None, _connection(), "101", approval_card("Made-up words.", uuid4()),
    )


@pytest.mark.parametrize("kind", ["group", "supergroup", "channel", "something-new", None])
def test_only_a_private_telegram_chat_is_direct(kind) -> None:
    chat = {"id": -100} if kind is None else {"id": -100, "type": kind}
    bodies = (
        {"message": {"message_id": 1, "text": "/link ab12cd34", "chat": chat, "from": {"id": 1}}},
        {"callback_query": {
            "id": "q", "data": "approve:x", "from": {"id": 1},
            "message": {"message_id": 2, "chat": chat},
        }},
    )
    for body in bodies:
        (message,) = run(TelegramChannel({}).parse_webhook({}, json.dumps(body).encode()))
        assert message.chat_type is not ChatType.DIRECT, (kind, message.kind)


def test_a_private_telegram_chat_is_direct() -> None:
    body = {"message": {
        "message_id": 1, "text": "hi", "chat": {"id": 1, "type": "private"}, "from": {"id": 1},
    }}
    (message,) = run(TelegramChannel({}).parse_webhook({}, json.dumps(body).encode()))
    assert message.chat_type is ChatType.DIRECT


def test_a_link_command_that_names_the_bot_is_still_a_link_code() -> None:
    """In a group a command names the bot. The code must be seen, so it can be burned."""
    message = SimpleNamespace(text="/link@made_up_bot ab12cd34", command=None, args=())
    assert link_code(message) == "ab12cd34"


@pytest.mark.parametrize("status, error", [
    (429, None), (401, None), (404, None),
], ids=["rate-limited", "bad-token", "unknown-method"])
def test_an_answered_refusal_that_may_pass_later_is_retryable(status, error) -> None:
    http = _Http(status, b'{"ok":false,"description":"made up"}', error)
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(_send(_telegram(http)))
    assert type(refused.value) is RefusedBeforeEffect


@pytest.mark.parametrize("status", [400, 403])
def test_an_answered_refusal_that_would_repeat_is_settled(status) -> None:
    from kazsocial.modules.channels.ports import RefusedByApp

    with pytest.raises(RefusedByApp):
        run(_send(_telegram(_Http(status, b'{"ok":false,"description":"made up"}'))))


def test_a_token_that_cannot_be_read_sends_nothing_and_says_so() -> None:
    http = _Http()
    channel = _telegram(http, _Vault(RuntimeError("the database is down")))
    with pytest.raises(RefusedBeforeEffect):
        run(_send(channel))
    assert http.requests == []


@pytest.mark.parametrize("http", [
    _Http(502, b"<html>bad gateway</html>"),
    _Http(500, b'{"ok":false}'),
    _Http(200, b"not json"),
    _Http(error=ConfigError("The request timed out.")),
], ids=["gateway", "server-error", "unreadable", "timeout"])
def test_a_lost_answer_stays_unknown(http) -> None:
    with pytest.raises(ConfigError):
        run(_send(_telegram(http)))


def test_telegram_answers_a_press() -> None:
    http = _Http(body=b'{"ok":true,"result":true}')
    run(_telegram(http).acknowledge(None, _connection(), "press-1", "Recorded."))
    (request,) = http.requests
    assert request.url.endswith("/answerCallbackQuery")
    assert json.loads(request.body) == {"callback_query_id": "press-1", "text": "Recorded."}


# -- the desk, on a real database ----------------------------------------------


class _App:
    """A chat app that records its cards and the answers to its presses."""

    def __init__(self) -> None:
        self.cards: list = []
        self.answers: list = []
        self.replaced: list = []
        self.messages: tuple = ()
        self.answer_fails: Exception | None = None
        self.card_fails: Exception | None = None

    async def send_card(self, ctx, connection, chat_id, card):
        del ctx, connection
        if self.card_fails is not None:
            raise self.card_fails
        self.cards.append(card)
        return SentMessage(external_id=f"msg-{len(self.cards)}", chat_id=chat_id)

    async def update_card(self, ctx, connection, chat_id, external_id, card):
        del ctx, connection
        self.replaced.append((chat_id, external_id, card))

    async def acknowledge(self, ctx, connection, callback_ref, text=None):
        del ctx, connection
        self.answers.append((callback_ref, text))
        if self.answer_fails is not None:
            raise self.answer_fails

    async def handshake(self, headers, query, body):
        return None

    async def parse_webhook(self, headers, body):
        return self.messages


async def _world(ready, label: str):
    world = await round4._desk_world(ready, label)
    app = _App()
    desk = world.real_desk
    desk._channel = app

    async def verified(ctx, headers, body):
        return True

    desk.verified = verified
    world.app = app
    return world


def _press(sender: str, payload: str, ref: str) -> IncomingMessage:
    from datetime import datetime, timezone

    return IncomingMessage(
        kind=MessageKind.BUTTON_PRESS, chat_id=sender, chat_type=ChatType.DIRECT,
        sender_id=sender, external_id=ref, received_at=datetime.now(timezone.utc),
        button_payload=payload, callback_ref=ref,
    )


async def _receive(world, *messages) -> bool:
    world.app.messages = messages
    return await world.real_desk.receive(world.ctx, {}, b"{}")


async def _card_id(ready, world, member=None) -> str:
    return await ready.migrator.fetch_text(
        "select id::text from channel_approval_cards "
        f"where approval_request_id = '{world.request}' "
        f"and member_id = '{member or world.member}'")


async def _card_status(ready, card_id) -> str:
    return await ready.migrator.fetch_text(
        f"select status from channel_approval_cards where id = '{card_id}'")


def test_one_refused_press_stops_no_other_and_its_presser_is_told(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready, "two-presses")
        await round4._offer(world)
        mine = await _card_id(ready, world)
        # A linked member who holds no permission, with a card of their own.
        user, member, link, theirs = new_id(), new_id(), new_id(), new_id()
        await ready.migrator.execute(
            "insert into users (id, email, email_folded, display_name) values "
            f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'x');\n"
            "insert into members (id, tenant_id, user_id, status, display_name) values "
            f"('{member}', '{world.tenant}', '{user}', 'active', 'x');\n"
            "insert into channel_links (id, tenant_id, member_id, connection_id, "
            "external_user_id, external_chat_id, verified_at) values "
            f"('{link}', '{world.tenant}', '{member}', '{world.real_desk.connection.id}', "
            "'u2', 'u2', now());\n"
            "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
            "member_id, draft_id, draft_version, channel, expires_at) values "
            f"('{theirs}', '{world.tenant}', '{world.request}', '{link}', '{member}', "
            f"'{world.draft_id}', 1, 'channel.telegram', now() + interval '1 day')")
        assert await _receive(
            world,
            _press("u2", f"approve:{theirs}", "cb-refused"),
            _press("u1", "approve:not-a-card", "cb-odd"),
            _press("u1", f"approve:{mine}", "cb-counted"),
        ) is True
        assert await _card_status(ready, theirs) == "pending"
        assert await _card_status(ready, mine) == "accepted"
        assert [ref for ref, _ in world.app.answers] == ["cb-refused", "cb-odd", "cb-counted"]
        said = dict(world.app.answers)
        assert "not counted" in said["cb-refused"] and "لم يُحتسب" in said["cb-refused"]
        assert "recorded" in said["cb-counted"]

    run(scenario())


@pytest.mark.parametrize("error", [
    RuntimeError("the chat app is down"), NotWired("channel.feature.acknowledge"),
], ids=["failed", "not-wired"])
def test_a_press_that_cannot_be_answered_is_still_decided(ready, error) -> None:
    async def scenario() -> None:
        world = await _world(ready, f"ack-{type(error).__name__}")
        await round4._offer(world)
        card = await _card_id(ready, world)
        world.app.answer_fails = error
        assert await _receive(world, _press("u1", f"approve:{card}", "cb")) is True
        assert await _card_status(ready, card) == "accepted"
        assert len(world.app.answers) == 1

    run(scenario())


def test_a_card_says_when_its_buttons_end_and_a_late_press_is_told(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready, "expiry")
        await round4._offer(world)
        (card,) = world.app.cards
        card_id = await _card_id(ready, world)
        assert card.expires_at is not None
        assert await ready.migrator.fetch_text(
            "select (extract(epoch from expires_at) = "
            f"{card.expires_at.timestamp()!r})::text from channel_approval_cards "
            f"where id = '{card_id}'") in ("t", "true")
        await ready.migrator.execute(
            "update channel_approval_cards set expires_at = now() - interval '1 hour' "
            f"where id = '{card_id}'")
        assert await _receive(world, _press("u1", f"approve:{card_id}", "cb")) is True
        assert await _card_status(ready, card_id) == "expired"
        ((_, said),) = world.app.answers
        assert "expired" in said and "انتهت" in said

    run(scenario())


def test_a_card_the_app_refuses_is_settled_and_not_unknown(ready) -> None:
    async def scenario() -> None:
        from kazsocial.modules.channels.ports import RefusedByApp

        world = await _world(ready, "settled")
        world.app.card_fails = RefusedByApp("Refused. مرفوضة.", reason="chat_refused")
        (first,) = await round4._offer(world)
        assert first.outcome is Outcome.REFUSED and not first.retryable

    run(scenario())


def test_a_sent_card_whose_record_failed_is_recorded_later_and_cleared(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready, "unnoted")
        desk = world.real_desk

        async def broken(*args, **kwargs):
            raise RuntimeError("the database is briefly away")

        note, desk._note = desk._note, broken
        (first,) = await round4._offer(world)
        desk._note = note
        assert first.outcome is Outcome.DONE, first.detail

        async def noted() -> str:
            return await ready.migrator.fetch_text(
                "select coalesce(string_agg(external_message_id || ':' || "
                "(body is not null)::text, ','), '') from channel_messages "
                f"where approval_request_id = '{world.request}'")

        assert await noted() == ""
        await desk.clear_cards(world.ctx)
        assert await noted() in ("msg-1:true", "msg-1:t")
        await desk.clear_cards(world.ctx)  # recorded once
        assert await noted() in ("msg-1:true", "msg-1:t")
        assert world.app.replaced == []
        await ready.migrator.execute(
            "update conv_drafts set superseded_at = now(), state = 'discarded' "
            f"where id = '{world.draft_id}'")
        await desk.clear_cards(world.ctx)
        ((chat, message, _card),) = world.app.replaced
        assert (chat, message) == ("u1", "msg-1")

    run(scenario())


# -- the Discord example, through the desk -------------------------------------


def test_the_discord_example_links_sends_and_decides_through_the_desk(ready) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    private = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    public = private.public_key().public_bytes_raw().hex()

    def signed(payload) -> tuple[dict[str, str], bytes]:
        body = json.dumps(payload).encode()
        stamp = str(int(time.time()))
        return {
            "X-Signature-Ed25519": private.sign(stamp.encode() + body).hex(),
            "X-Signature-Timestamp": stamp,
        }, body

    class _Secrets:
        async def resolve(self, ctx, ref):
            del ctx
            return SecretValue(public if ref.uri() == hook else "made-up-token")

    class _Discord:
        def __init__(self) -> None:
            self.requests: list = []

        async def request(self, ctx, request):
            del ctx
            self.requests.append(request)
            return OutboundResponse(
                status=200, headers={}, body=b'{"id":"m-1","channel_id":"dm-1"}')

    hook, bot = f"secret://{new_id()}", f"secret://{new_id()}"
    http = _Discord()

    async def scenario() -> None:
        world = await round4._desk_world(ready, "discord")
        connection = new_id()
        await ready.migrator.execute(
            "insert into secret_refs (id, tenant_id, name, purpose) values "
            f"('{hook[9:]}', '{world.tenant}', 'd-hook', 'channel'), "
            f"('{bot[9:]}', '{world.tenant}', 'd-bot', 'channel');\n"
            "insert into channel_connections (id, tenant_id, workspace_id, kind, name, "
            "bot_token_ref_id, signing_secret_ref_id, status) values "
            f"('{connection}', '{world.tenant}', '{world.workspace}', 'discord.channel', "
            f"'discord', '{bot[9:]}', '{hook[9:]}', 'active');\n"
            "insert into profile_modules (id, tenant_id, module_id, enabled) values "
            f"('{new_id()}', '{world.tenant}', 'discord.channel', true) on conflict do nothing;\n"
            "insert into profile_options (id, tenant_id, option_id, enabled) values "
            f"('{new_id()}', '{world.tenant}', 'discord.channel', true) "
            "on conflict (tenant_id, option_id) do update set enabled = true")
        # The reviewer's link is made again below, through Discord.
        await ready.migrator.execute(
            "update channel_links set revoked_at = now() "
            f"where tenant_id = '{world.tenant}'")
        channel = DiscordChannel({
            "http": http, "secrets": _Secrets(),
            "settings": OrganisationSettings(
                {"database": ready.app, "modules": ready.started.modules,
                 "module_id": "discord.channel"},
                registries=ready.started.registries,
            ),
        })
        desk = world.real_desk
        desk._bound = None
        desk._channel = channel
        desk._given_links = desk._store = PostgresChannelLinks({"database": ready.app})
        desk.connection = ChannelConnection(
            id=connection, kind="discord.channel", name="discord", adapter="discord.channel",
            secret_refs={"webhook_secret": hook, "bot_token": bot},
        )
        code = await desk.issue_code(world.ctx, world.member)
        assert await desk.receive(world.ctx, *signed({
            "id": "i-1", "token": "tok-1", "type": 2, "channel_id": "dm-1",
            "channel": {"id": "dm-1", "type": 1},
            "user": {"id": "d-user"},
            "data": {"name": "link", "options": [{"name": "code", "value": code}]},
        })) is True
        (sent,) = await round4._offer(world)
        assert sent.outcome is Outcome.DONE, sent.detail
        post = http.requests[-1]
        assert post.url.endswith("/channels/dm-1/messages"), post.url
        assert post.headers["Authorization"] == "Bot made-up-token"
        buttons = json.loads(post.body)["components"][0]["components"]
        card = await ready.migrator.fetch_text(
            "select id::text from channel_approval_cards "
            f"where approval_request_id = '{world.request}' and channel = 'discord.channel'")
        assert [b["custom_id"] for b in buttons] == [f"approve:{card}", f"reject:{card}"]
        press = signed({
            "id": "i-2", "token": "tok-2", "type": 3, "channel_id": "dm-1",
            "channel": {"id": "dm-1", "type": 1},
            "user": {"id": "d-user"},
            "data": {"component_type": 2, "custom_id": f"approve:{card}"},
        })
        assert await desk.receive(world.ctx, *press) is True
        assert await _card_status(ready, card) == "accepted"
        answer = http.requests[-1]
        assert answer.url.endswith("/interactions/i-2/tok-2/callback"), answer.url
        assert json.loads(answer.body)["data"]["flags"] == 64

    run(scenario())


@pytest.mark.parametrize("status, kind", [
    (429, "retryable"), (403, "settled"), (503, "unknown"),
])
def test_the_discord_example_tells_a_refusal_from_a_lost_answer(status, kind) -> None:
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    class _Settings:
        async def value(self, ctx, key):
            return 2000

    channel = DiscordChannel({"http": _Http(status, b"{}"), "settings": _Settings()})
    card = approval_card("Made-up words.", uuid4())
    with pytest.raises(Exception) as caught:
        run(channel.send_card(None, None, "dm", card))
    if kind == "unknown":
        assert not isinstance(caught.value, RefusedBeforeEffect)
        return
    from kazsocial.modules.channels.ports import RefusedByApp

    assert isinstance(caught.value, RefusedBeforeEffect)
    assert isinstance(caught.value, RefusedByApp) is (kind == "settled")


@pytest.mark.parametrize("channel_id, direct", [("D123", True), ("C123", False), ("G123", False)])
def test_the_slack_example_calls_only_a_direct_message_direct(channel_id, direct) -> None:
    from kazsocial_slack_channel.adapters.channel import SlackChannel

    body = json.dumps({
        "type": "message", "user": "U1", "channel": channel_id, "text": "/link ab12cd34",
        "ts": "1",
    }).encode()
    (message,) = asyncio.run(SlackChannel({}).parse_webhook({}, body))
    assert (message.chat_type is ChatType.DIRECT) is direct


# -- what the second review found ----------------------------------------------


def test_a_suspended_organisation_accepts_no_link_command_without_text(ready) -> None:
    async def scenario() -> None:
        from datetime import datetime, timezone

        world = await _world(ready, "suspended-command")
        code = await world.real_desk.issue_code(world.ctx, world.member)
        await ready.migrator.execute(
            f"update tenants set status = 'suspended' where id = '{world.tenant}'")
        command = IncomingMessage(
            kind=MessageKind.COMMAND, chat_id="u9", chat_type=ChatType.DIRECT,
            sender_id="u9", external_id="c-1", received_at=datetime.now(timezone.utc),
            command="link", args=(code,),
        )
        assert await _receive(world, command) is False
        assert await ready.migrator.fetch_text(
            "select count(*)::text from channel_links "
            f"where tenant_id = '{world.tenant}' and external_user_id = 'u9'") == "0"

    run(scenario())


@pytest.mark.parametrize("action, en, ar", [
    ("approve", "approval is already recorded", "موافقتك مسجّلة"),
    ("reject", "rejection is already recorded", "رفضك مسجّل"),
])
def test_a_second_press_is_told_the_decision_stands(ready, action, en, ar) -> None:
    async def scenario() -> None:
        world = await _world(ready, f"twice-{action}")
        await round4._offer(world)
        card = await _card_id(ready, world)
        assert await _receive(world, _press("u1", f"{action}:{card}", "cb-1")) is True
        assert await _receive(world, _press("u1", f"{action}:{card}", "cb-2")) is True
        said = dict(world.app.answers)["cb-2"]
        assert en in said and ar in said, said

    run(scenario())


def test_a_press_on_a_card_already_marked_expired_says_so(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready, "marked-expired")
        await round4._offer(world)
        card = await _card_id(ready, world)
        await ready.migrator.execute(
            f"update channel_approval_cards set status = 'expired' where id = '{card}'")
        assert await _receive(world, _press("u1", f"approve:{card}", "cb")) is True
        ((_, said),) = world.app.answers
        assert "expired" in said, said

    run(scenario())


def test_the_owed_records_are_found_by_an_index_of_their_own(ready) -> None:
    async def scenario() -> None:
        index = await ready.migrator.fetch_text(
            "select coalesce(string_agg(indexdef, ' '), '') from pg_indexes "
            "where tablename = 'effect_journal' and indexdef like '% WHERE %detail%'")
        assert "(tenant_id, kind)" in index and "'done'" in index, index
        function = await ready.migrator.fetch_text(
            "select pg_get_functiondef('kazsocial_effects_noted(uuid,text,text)'::regprocedure)")
        assert "detail <> ''" in function, function

    run(scenario())


class _Longest:
    async def value(self, ctx, key):
        return 2000


def _slack(http, base: str = "http://127.0.0.1:9"):
    from kazsocial_slack_channel.adapters.channel import SlackChannel

    return SlackChannel({"http": http, "base_url": base, "settings": _Longest()})


async def _slack_card(channel):
    # The adapter takes no card without a context.
    return await channel.send_card(
        SimpleNamespace(), None, "D1", approval_card("Made-up words.", uuid4()),
    )


@pytest.mark.parametrize("error, kind", [
    ("channel_not_found", "settled"), ("is_archived", "settled"),
    ("ratelimited", "retryable"), ("invalid_auth", "retryable"),
    ("token_revoked", "retryable"), ("internal_error", "unknown"),
    ("fatal_error", "unknown"),
])
def test_the_slack_example_reads_a_refusal_answered_with_200(error, kind) -> None:
    from kazsocial.modules.channels.ports import RefusedByApp

    channel = _slack(_Http(200, json.dumps({"ok": False, "error": error}).encode()))
    with pytest.raises(Exception) as caught:
        run(_slack_card(channel))
    if kind == "unknown":
        assert not isinstance(caught.value, RefusedBeforeEffect)
        return
    assert isinstance(caught.value, RefusedBeforeEffect), caught.value
    assert isinstance(caught.value, RefusedByApp) is (kind == "settled")


@pytest.mark.parametrize("status, base", [
    (401, "http://127.0.0.1:9"), (404, "http://127.0.0.1:9"), (200, ""),
], ids=["bad-token", "wrong-address", "no-address"])
def test_the_slack_example_retries_what_an_administrator_can_put_right(status, base) -> None:
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(_slack_card(_slack(_Http(status, b"{}"), base)))
    assert type(refused.value) is RefusedBeforeEffect


@pytest.mark.parametrize("extra, direct", [
    ({}, False),
    ({"channel": {"id": "c", "type": 3}}, False),
    ({"channel": {"id": "c", "type": 1}, "context": 2}, False),
    ({"channel": {"id": "c", "type": 1}}, True),
    ({"channel": {"id": "c", "type": 1}, "context": 1}, True),
], ids=["no-channel", "group-dm", "private-channel-context", "dm", "bot-dm"])
def test_the_discord_example_links_only_a_chat_it_knows_is_direct(extra, direct) -> None:
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    body = {
        "id": "i", "type": 2, "channel_id": "c", "user": {"id": "u"},
        "data": {"name": "link", "options": [{"name": "code", "value": "ab12cd34"}]}, **extra,
    }
    (message,) = run(DiscordChannel({}).parse_webhook({}, json.dumps(body).encode()))
    assert (message.chat_type is ChatType.DIRECT) is direct


@pytest.mark.parametrize("body", [b"<html>", b"{}", b'{"id":""}', b"[]"])
def test_the_discord_example_calls_an_answer_with_no_message_id_unknown(body) -> None:
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    channel = DiscordChannel({"http": _Http(200, body), "settings": _Longest()})
    with pytest.raises(Exception) as caught:
        run(channel.send_card(None, None, "dm", approval_card("Made-up words.", uuid4())))
    assert not isinstance(caught.value, RefusedBeforeEffect)
