"""Telegram as a staff channel: every method of the port. No socket is opened. Names are made up."""

from __future__ import annotations

import asyncio
import json
import logging
import traceback
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import (
    ConfigError, DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import (
    Button, ChannelConnection, ChatType, CommandSpec, DeliveryState, FileRef, MessageKind,
    OutgoingCard, OutgoingFile, OutgoingMessage, RefusedByApp, TextFormat,
)
from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
from kazsocial.modules.security.ports import OutboundResponse, SecretValue

_TOKEN = "123456:made-up-secret-part"
_HOOK = "made-up_hook-1"
_RLM = "\u200f"
run = asyncio.run


def _units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


class _Http:
    """Answers each request from *answers* (the last one repeats). An exception is raised."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers) or [(200, {"ok": True, "result": {"message_id": 7}})]
        self.requests: list = []

    async def request(self, ctx, request):
        del ctx
        self.requests.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        status, body = answer
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return OutboundResponse(status=status, headers={}, body=raw)

    def sent(self) -> list[tuple[str, dict]]:
        return [(r.url.rsplit("/", 1)[-1], json.loads(r.body)) for r in self.requests]


def _ok(result) -> tuple[int, dict]:
    return 200, {"ok": True, "result": result}


def _refused(status: int = 400, description: str = "made up") -> tuple[int, dict]:
    return status, {"ok": False, "error_code": status, "description": description}


class _Vault:
    def __init__(self, token: str = _TOKEN, hook: str = _HOOK) -> None:
        self.values = {"t": token, "h": hook}

    async def resolve(self, ctx, ref):
        del ctx
        return SecretValue(self.values["h" if ref.uri() == _HOOK_REF else "t"])


_TOKEN_REF = f"secret://{uuid4()}"
_HOOK_REF = f"secret://{uuid4()}"


def _channel(http, vault=None, **extra) -> TelegramChannel:
    return TelegramChannel({
        "base_url": "http://127.0.0.1:1", "secrets": vault or _Vault(), "http": http,
        "allow_private": True, **extra,
    })


def _connection() -> ChannelConnection:
    return ChannelConnection(
        id=new_id(), kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"bot_token": _TOKEN_REF, "webhook_secret": _HOOK_REF},
    )


def _card(body: str = "Made-up words.", locale: Locale = Locale.EN, payload: str = "") -> OutgoingCard:
    return OutgoingCard(
        title="Approve the reply" if locale is Locale.EN else "اعتمد الرد",
        body=body, locale=locale,
        buttons=(
            Button("Approve", payload or f"approve:{uuid4()}"),
            Button("Reject", f"reject:{uuid4()}"),
        ),
    )


def _send_card(channel, card=None):
    return channel.send_card(None, _connection(), "101", card or _card())


# -- the webhook ---------------------------------------------------------------


def test_the_webhook_secret_is_checked() -> None:
    channel = _channel(_Http())
    header = "X-Telegram-Bot-Api-Secret-Token"
    assert run(channel.verify_webhook({header: _HOOK}, b"{}", _HOOK)) is True
    for headers, secret in (
        ({header: "other"}, _HOOK), ({header: ""}, _HOOK), ({}, _HOOK),
        ({header: _HOOK}, ""), ({header: "é"}, _HOOK),
    ):
        assert run(channel.verify_webhook(headers, b"{}", secret)) is False


def test_the_presser_is_the_one_who_pressed_and_an_inline_press_is_ignored() -> None:
    channel = _channel(_Http())
    body = {"update_id": 5, "callback_query": {
        "id": "q1", "data": "approve:x", "from": {"id": 22},
        "message": {"message_id": 9, "chat": {"id": 11, "type": "private"}, "from": {"id": 33}},
    }}
    (press,) = run(channel.parse_webhook({}, json.dumps(body).encode()))
    assert (press.kind, press.sender_id, press.callback_ref) == (MessageKind.BUTTON_PRESS, "22", "q1")
    (again,) = run(channel.parse_webhook({}, json.dumps(body).encode()))
    assert again.external_id == press.external_id  # the stores refuse the second
    inline = {"callback_query": {"id": "q", "data": "approve:x", "from": {"id": 1},
                                 "inline_message_id": "i"}}
    assert run(channel.parse_webhook({}, json.dumps(inline).encode())) == ()


# -- the token never shows -----------------------------------------------------


@pytest.mark.parametrize("answer", [
    RuntimeError(f"boom http://127.0.0.1:1/bot{_TOKEN}/sendMessage"),
    _refused(400), _refused(401), _refused(429), (500, {"ok": False}), (200, b"not json"),
    _ok({}),
], ids=["client-raises", "400", "401", "429", "500", "unreadable", "no-id"])
def test_the_token_is_in_no_error_and_no_log(answer, caplog) -> None:
    http = _Http(answer)
    caplog.set_level(logging.DEBUG)
    with pytest.raises((ConfigError, RefusedBeforeEffect)) as caught:
        run(_send_card(_channel(http)))
    shown = "".join(traceback.format_exception(caught.value)) + repr(caught.value) + caplog.text
    assert "made-up-secret-part" not in shown
    assert len(http.requests) == 1  # never sent again
    assert "made-up-secret-part" not in repr(http.requests[0])


def test_a_client_fault_is_an_unknown_outcome() -> None:
    with pytest.raises(DeliveryUnknown):
        run(_send_card(_channel(_Http(RuntimeError("lost")))))
    with pytest.raises(DeliveryNotStarted):
        run(_send_card(_channel(_Http(DeliveryNotStarted("closed")))))


@pytest.mark.parametrize("token", ["a/b", "a?b", "a#b", "a b", ""])
def test_a_token_that_would_change_the_path_sends_nothing(token) -> None:
    http = _Http()
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(_send_card(_channel(http, _Vault(token=token))))
    assert http.requests == [] and (not token or token not in str(refused.value))


# -- cards and messages --------------------------------------------------------


@pytest.mark.parametrize("payload", ["x" * 65, "the draft says hello", ""])
def test_a_button_carries_only_a_short_opaque_reference(payload) -> None:
    http = _Http()
    card = OutgoingCard(title="t", body="b", buttons=(Button("Approve", payload),))
    with pytest.raises(RefusedBeforeEffect):
        run(_send_card(_channel(http), card))
    assert http.requests == []


def test_a_url_button_and_an_empty_card_are_refused() -> None:
    http = _Http()
    for card in (
        OutgoingCard(title="t", body="b", buttons=(Button("Go", "a", url="https://x.invalid"),)),
        OutgoingCard(title=" ", body=""),
    ):
        with pytest.raises(RefusedBeforeEffect):
            run(_send_card(_channel(http), card))
    assert http.requests == []


def test_a_card_is_plain_text() -> None:
    http = _Http()
    run(_send_card(_channel(http), _card("<b>*_[x]</b> & more")))
    ((method, payload),) = http.sent()
    assert method == "sendMessage" and "parse_mode" not in payload
    assert payload["text"].endswith("<b>*_[x]</b> & more")
    assert [row[0]["text"] for row in payload["reply_markup"]["inline_keyboard"]] == [
        "Approve", "Reject"]


def test_a_long_card_is_split_by_utf16_and_the_buttons_go_last() -> None:
    http = _Http(*[_ok({"message_id": n}) for n in (1, 2, 3)])
    body = "😀" * 3000  # 6000 code units, 3000 code points
    sent = run(_send_card(_channel(http), _card(body)))
    calls = [payload for _, payload in http.sent()]
    assert all(_units(p["text"]) <= 4096 for p in calls)
    assert "".join(p["text"] for p in calls).count("😀") == 3000
    assert ["reply_markup" in p for p in calls] == [False] * (len(calls) - 1) + [True]
    assert sent.external_id == ",".join(str(n) for n in range(1, len(calls) + 1))


def test_an_arabic_card_reads_right_to_left_in_every_part() -> None:
    http = _Http()
    run(_send_card(_channel(http), _card("@made_up مرحبا\n\n" + "كلمة " * 2000, Locale.AR)))
    for _, payload in http.sent():
        text = payload["text"]
        assert text.startswith(_RLM) and _units(text) <= 4096
        assert all(line.startswith(_RLM) for line in text.split("\n") if line.strip())


def test_a_part_lost_after_the_first_is_unknown() -> None:
    for second in (_refused(429), _refused(400), RuntimeError("lost")):
        http = _Http(_ok({"message_id": 1}), second)
        with pytest.raises(DeliveryUnknown):
            run(_send_card(_channel(http), _card("a " * 4000)))
        assert len(http.requests) == 2


def test_a_message_carries_its_thread_reply_and_silence() -> None:
    http = _Http()
    run(_channel(http).send_message(None, _connection(), "101", OutgoingMessage(
        text="hi", thread_ref="4", reply_to="5", silent=True)))
    ((_, payload),) = http.sent()
    assert payload == {
        "chat_id": "101", "text": "hi", "message_thread_id": 4,
        "reply_parameters": {"message_id": 5}, "disable_notification": True,
    }


def test_rich_text_is_refused() -> None:
    http = _Http()
    with pytest.raises(RefusedBeforeEffect):
        run(_channel(http).send_message(
            None, _connection(), "101", OutgoingMessage(text="<b>", text_format=TextFormat.HTML)))
    assert http.requests == []


def test_replacing_a_split_card_removes_every_old_word() -> None:
    http = _Http(_ok(True), _ok(True), _refused(400, "Bad Request: message to edit not found"))
    gone = OutgoingCard(title="Approval card", body="Gone.")
    run(_channel(http).update_card(None, _connection(), "101", "1,2,3", gone))
    calls = [payload for _, payload in http.sent()]
    assert [(p["message_id"], p["text"]) for p in calls] == [
        (1, "…"), (2, "…"), (3, "Approval card\nGone.")]
    assert all(p["reply_markup"] == {"inline_keyboard": []} for p in calls)


def test_a_card_that_grew_is_not_half_replaced() -> None:
    http = _Http()
    with pytest.raises(RefusedBeforeEffect):
        run(_channel(http).update_card(None, _connection(), "101", "1", _card("a " * 4000)))
    assert http.requests == []


def test_editing_and_deleting() -> None:
    http = _Http(_ok(True))
    channel = _channel(http)
    run(channel.edit_message(None, _connection(), "101", "9", OutgoingMessage(text="new")))
    run(channel.delete_message(None, _connection(), "101", "3,4"))
    assert [(m, p["message_id"]) for m, p in http.sent()] == [
        ("editMessageText", 9), ("deleteMessage", 3), ("deleteMessage", 4)]
    run(_channel(_Http(_refused(400, "Bad Request: message to delete not found"))).delete_message(
        None, _connection(), "101", "3"))
    with pytest.raises(RefusedByApp):
        run(_channel(_Http(_refused(400, "message can't be deleted"))).delete_message(
            None, _connection(), "101", "3"))
    with pytest.raises(RefusedBeforeEffect):
        run(channel.delete_message(None, _connection(), "101", "not-a-number"))


# -- the connection ------------------------------------------------------------


def test_connect_registers_the_webhook_with_the_secret() -> None:
    http = _Http(_ok({"id": 1, "username": "made_up_bot"}), _ok(True))
    check = run(_channel(http).connect(None, _connection(), "https://hook.invalid/x"))
    assert (check.ok, check.bot_identity) == (True, "made_up_bot")
    assert http.sent()[1] == ("setWebhook", {
        "url": "https://hook.invalid/x", "secret_token": _HOOK,
        "allowed_updates": ["message", "callback_query"],
    })


@pytest.mark.parametrize("hook", ["", "has space", "a" * 257])
def test_connect_refuses_a_secret_telegram_would_not_take(hook) -> None:
    http = _Http()
    check = run(_channel(http, _Vault(hook=hook)).connect(None, _connection(), "https://h.invalid"))
    assert check.ok is False and http.requests == []


def test_connect_and_health_say_why_they_failed() -> None:
    http = _Http(_refused(401))
    check = run(_channel(http).connect(None, _connection(), "https://h.invalid"))
    assert check.ok is False and check.problems and len(http.requests) == 1
    assert run(_channel(_Http(_refused(401))).health(None, _connection())).ok is False
    assert run(_channel(_Http()).connect(None, _connection(), "")).ok is False


def test_health_needs_a_registered_webhook() -> None:
    bot = _ok({"id": 1, "username": "made_up_bot"})
    good = run(_channel(_Http(bot, _ok({"url": "https://h.invalid"}))).health(None, _connection()))
    assert good.ok is True
    none = run(_channel(_Http(bot, _ok({"url": ""}))).health(None, _connection()))
    assert none.ok is False


def test_disconnect_deletes_the_webhook() -> None:
    http = _Http(_ok(True))
    run(_channel(http).disconnect(None, _connection()))
    assert http.sent() == [("deleteWebhook", {})]


def test_what_telegram_cannot_do_is_refused_or_said_before_any_call() -> None:
    http = _Http()
    channel = _channel(http)
    with pytest.raises(RefusedBeforeEffect):
        run(channel.start_receiving(None, _connection()))
    assert run(channel.stop_receiving(None, _connection())) is None
    receipt = run(channel.delivery_status(None, _connection(), "101", "3"))
    assert receipt.state is DeliveryState.UNKNOWN
    with pytest.raises(RefusedBeforeEffect):
        run(channel.send_file(None, _connection(), "101", OutgoingFile("a.txt", "text/plain", "k")))
    assert http.requests == []


def test_commands_are_published_in_both_languages() -> None:
    http = _Http(_ok(True))
    commands = (CommandSpec("queue", Bilingual("Show the queue", "عرض القائمة")),)
    run(_channel(http).register_commands(None, _connection(), commands))
    assert http.sent() == [
        ("setMyCommands", {"commands": [{"command": "queue", "description": "Show the queue"}]}),
        ("setMyCommands", {"commands": [{"command": "queue", "description": "عرض القائمة"}],
                           "language_code": "ar"}),
    ]
    with pytest.raises(RefusedBeforeEffect):
        run(_channel(_Http()).register_commands(
            None, _connection(), (CommandSpec("Bad Name", Bilingual("x", "س")),)))


# -- files ---------------------------------------------------------------------


def test_a_voice_note_is_downloaded_within_its_limit() -> None:
    http = _Http(_ok({"file_path": "voice/file_0.oga", "file_size": 3}), (200, b"abc"))
    ref = FileRef("v.oga", "audio/ogg", 3, external_id="f1")
    assert run(_channel(http).download_file(None, _connection(), ref, 10)) == b"abc"
    assert http.requests[1].url.endswith(f"/file/bot{_TOKEN}/voice/file_0.oga")
    assert http.requests[1].max_bytes == 10


@pytest.mark.parametrize("found", [
    {"file_path": "voice/a", "file_size": 11}, {"file_path": "../a"}, {"file_path": "a?b"}, {},
])
def test_a_file_that_is_too_large_or_oddly_named_is_not_fetched(found) -> None:
    http = _Http(_ok(found))
    with pytest.raises(RefusedBeforeEffect):
        run(_channel(http).download_file(
            None, _connection(), FileRef("v", "audio/ogg", 3, external_id="f1"), 10))
    assert len(http.requests) == 1


def test_a_file_is_uploaded_once() -> None:
    class Objects:
        async def get(self, ctx, key):
            assert key == "drafts/a.txt"
            return b"made-up bytes"

    http = _Http()
    sent = run(_channel(http, objects=Objects()).send_file(
        None, _connection(), "101",
        OutgoingFile('a"\r\n.txt', "text/plain", "drafts/a.txt", caption="c")))
    assert sent.external_id == "7"
    (request,) = http.requests
    assert request.url.endswith("/sendDocument") and b"made-up bytes" in request.body
    assert b'filename="a.txt"' in request.body


# -- chats and people ----------------------------------------------------------


def test_typing_reaction_thread_and_leaving() -> None:
    http = _Http(_ok(True), _ok(True), _ok({"message_thread_id": 12}), _ok(True))
    channel = _channel(http)
    run(channel.send_typing(None, _connection(), "101"))
    run(channel.react(None, _connection(), "101", "3", "👍"))
    assert run(channel.start_thread(None, _connection(), "-100", "3", "Topic")) == "12"
    run(channel.leave_chat(None, _connection(), "-100"))
    assert [m for m, _ in http.sent()] == [
        "sendChatAction", "setMessageReaction", "createForumTopic", "leaveChat"]


def test_a_direct_chat_opens_only_where_telegram_knows_a_private_one() -> None:
    found = _ok({"id": 22, "type": "private", "first_name": "Ada", "username": "made_up"})
    channel = _channel(_Http(found))
    assert run(channel.open_direct_chat(None, _connection(), "22")) == "22"
    info = run(channel.chat_info(None, _connection(), "22"))
    assert (info.chat_type, info.title) == (ChatType.DIRECT, "Ada")
    user = run(channel.user_info(None, _connection(), "22"))
    assert (user.display_name, user.handle, user.user_id) == ("Ada", "made_up", "22")
    with pytest.raises(RefusedByApp):
        run(_channel(_Http(_refused(400, "chat not found"))).open_direct_chat(
            None, _connection(), "23"))
    with pytest.raises(RefusedBeforeEffect):
        run(_channel(_Http(_ok({"id": -1, "type": "group"}))).user_info(None, _connection(), "-1"))


def test_no_method_of_the_port_is_left_unwired() -> None:
    import inspect

    source = inspect.getsource(TelegramChannel)
    assert "_not_wired" not in source
