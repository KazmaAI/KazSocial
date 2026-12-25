"""WhatsApp: webhooks in, sends out, floors and unknown outcomes. All content is made up."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import ConfigError, CredentialsRefused, NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, FloorVerdict, OutgoingContent, TemplateName,
    answering_with, verifying_with,
)
from kazsocial.modules.governor.ports import JudgedAction
from kazsocial.modules.networks.whatsapp.adapters.network import WhatsAppNetwork
from kazsocial.modules.networks.whatsapp.kinds import FLOORS
from kazsocial.modules.networks.whatsapp.simulator import (
    PHONE_NUMBER_ID, USER, WhatsAppSimulator, message, status,
)
from kazsocial.modules.security.ports import SecretValue
from kazsocial.testing.permits import _permit_for_check

_SEND = "conversations.send_private"
_CONTENT_FLOORS = {
    "whatsapp.floor.no_general_assistant", "whatsapp.floor.no_impersonation",
    "whatsapp.floor.no_sensitive_identifiers", "whatsapp.floor.no_health",
    "whatsapp.floor.no_forward_chat",
}


def run(coro):
    return asyncio.run(coro)


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")


class _Database:
    def __init__(self, ref: object) -> None:
        self.ref = ref
        self.statements: list[str] = []

    async def transaction(self, ctx: object, work):
        database = self

        class Session:
            async def fetch_one(self, sql: str, args: object = ()):
                database.statements.append(sql)
                return {"access_token_ref": database.ref}

            async def execute(self, sql: str, args: object = ()) -> int:
                database.statements.append(sql)
                return 1

        return await work(Session())


class _Vault:
    def __init__(self) -> None:
        self.deleted: list[object] = []

    async def resolve(self, ctx: object, ref: object) -> SecretValue:
        return SecretValue("made-up-token")

    async def delete(self, ctx: object, ref: object) -> None:
        self.deleted.append(ref)


class _Store:
    def __init__(self, account: ConnectedAccount, template: TemplateName | None) -> None:
        self.account, self.template = account, template
        self.saved: list[ConnectedAccount] = []

    async def get_account(self, ctx: object, account_id: object) -> ConnectedAccount:
        return self.account

    async def save_account(self, ctx: object, account: ConnectedAccount):
        self.saved.append(account)
        return account.id

    async def template_name(self, ctx: object, account_id: object, template_id: object):
        return self.template


class _Settings:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    async def value(self, ctx: object, setting_id: str) -> object:
        return self.values.get(setting_id)


_READY = {"whatsapp.policy.acknowledged": "yes", "whatsapp.contact.email": "ops@example.com"}


def _world(template: TemplateName | None = None, settings: dict[str, object] | None = None):
    account = ConnectedAccount(
        id=new_id(), workspace_id=new_id(), network="whatsapp.network",
        external_id=PHONE_NUMBER_ID, handle="made-up", status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc),
    )
    simulator = WhatsAppSimulator()
    parts = {
        "http": simulator, "database": _Database(new_id()), "secrets": _Vault(),
        "store": _Store(account, template),
        "settings": _Settings(_READY if settings is None else settings),
    }
    return WhatsAppNetwork(dict(parts)), account, parts


def _send(adapter, account, *, to: str = USER, text: str = "made up answer",
          template: object = None, action: str = _SEND):
    ctx = _ctx()
    permit = _permit_for_check(
        ctx.tenant_id, action, "whatsapp.network", str(account.id), str(uuid4()), "d")
    content = OutgoingContent(
        text=text, language="en", template_id=template, extras={"effect_id": uuid4()})
    return run(adapter.send_private(ctx, permit, account.id, to, content))


def _receive(*values: dict, field: str = "messages"):
    simulator = WhatsAppSimulator()
    _headers, body = simulator.webhook(*values, field=field)
    return run(WhatsAppNetwork().receive({}, body))


def test_only_a_signed_body_verifies() -> None:
    simulator, adapter = WhatsAppSimulator(), WhatsAppNetwork()
    headers, body = simulator.webhook(message("made up"))
    with verifying_with(simulator.secret):
        assert run(adapter.verify_webhook(headers, body)) is True
        assert run(adapter.verify_webhook(headers, body + b" ")) is False
        assert run(adapter.verify_webhook({}, body)) is False
    with verifying_with("another-secret"):
        assert run(adapter.verify_webhook(headers, body)) is False
    assert run(adapter.verify_webhook(headers, body)) is False


def test_the_challenge_is_echoed_only_for_the_stored_token() -> None:
    adapter = WhatsAppNetwork()
    query = {"hub.mode": "subscribe", "hub.verify_token": "made-up", "hub.challenge": "42"}
    with answering_with("made-up"):
        assert run(adapter.accept_challenge(query)) == "42"
        assert run(adapter.accept_challenge({**query, "hub.verify_token": "other"})) is None
        assert run(adapter.accept_challenge({**query, "hub.mode": "no"})) is None
    assert run(adapter.accept_challenge({**query, "hub.verify_token": ""})) is None


def test_a_message_names_the_business_scoped_user_and_opens_24_hours() -> None:
    at = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=1)
    (item,) = _receive(message("made up question", at=at))
    assert (item.kind, item.external_user_id, item.conversation_external_id) == (
        "whatsapp.message", USER, USER)
    assert item.external_account_id == PHONE_NUMBER_ID
    assert item.text == "made up question"
    assert item.reply_window_ends_at == at + timedelta(hours=24)


def test_a_malformed_event_is_dropped_alone() -> None:
    bad = message("made up", number=2)
    bad["messages"][0]["text"] = 7
    worse = message("made up", number=3)
    worse["messages"][0]["timestamp"] = "not a time"
    items = _receive(bad, message("made up", number=1), worse)
    assert [item.external_id for item in items] == ["wamid.made-up-1"]
    assert run(WhatsAppNetwork().receive({}, b"\xff")) == ()


def test_media_is_unreadable_and_a_reaction_is_nothing() -> None:
    audio = message("", number=1)
    audio["messages"][0].update(type="audio", audio={"id": "1"})
    reaction = message("", number=2)
    reaction["messages"][0].update(type="reaction", reaction={"emoji": "x"})
    (item,) = _receive(audio, reaction)
    assert item.unreadable is True


def test_only_a_failed_status_is_reported() -> None:
    items = _receive(
        status("wamid.sent", "sent"), status("wamid.read", "read"),
        status("wamid.lost", "failed", code=131047, title="Re-engagement message"),
    )
    assert [(item.kind, item.external_id, item.text) for item in items] == [
        ("whatsapp.delivery_failed", "wamid.lost", "131047 Re-engagement message")]


def test_a_marketing_stop_blocks() -> None:
    value = {
        "metadata": {"phone_number_id": PHONE_NUMBER_ID},
        "user_preferences": [{"user_id": USER, "category": "marketing_messages",
                              "value": "stop", "timestamp": 1_700_000_000}],
    }
    (item,) = _receive(value, field="user_preferences")
    assert (item.kind, item.external_user_id) == ("whatsapp.marketing_stop", USER)


def test_an_edit_a_revoke_and_a_call() -> None:
    edit = message("", number=1)
    edit["messages"][0].update(type="edit", edit={
        "original_message_id": "wamid.first", "message": {"type": "text", "text": {"body": "new"}}})
    revoke = message("", number=2)
    revoke["messages"][0].update(type="revoke", revoke={"original_message_id": "wamid.gone"})
    changed, gone = _receive(edit, revoke)
    assert (changed.external_id, changed.text, changed.edit_external_id) == (
        "wamid.first", "new", "wamid.made-up-1")
    assert changed.edited_at is not None
    assert (gone.kind, gone.external_id) == ("whatsapp.revoke", "wamid.gone")
    call = {
        "metadata": {"phone_number_id": PHONE_NUMBER_ID},
        "calls": [{"id": "wacid.made-up", "from_user_id": USER, "event": "connect",
                   "direction": "USER_INITIATED", "timestamp": "1700000000"}],
    }
    (rang,) = _receive(call, field="calls")
    assert (rang.kind, rang.unreadable) == ("whatsapp.call", True)


def _verdicts(adapter, *, window: bool | None = True, blocked: bool | None = False):
    proposed = JudgedAction(
        action=_SEND, account_id=new_id(), interaction_id=new_id(), person_id=new_id(),
        text="made up", answered_kind="whatsapp.message",
        answered_at=datetime.now(timezone.utc), reply_window_open=window,
        person_blocked=blocked,
    )
    return {item.floor_id: item for item in run(adapter.check(_ctx(), proposed))}


def test_every_floor_answers_and_content_waits_for_a_person() -> None:
    adapter, _account, _parts = _world()
    found = _verdicts(adapter)
    assert set(found) == {item.id for item in FLOORS}
    assert {key for key, item in found.items() if item.needs_person} == _CONTENT_FLOORS
    assert all(item.allowed for key, item in found.items() if key not in _CONTENT_FLOORS)


def test_what_is_not_stored_refuses() -> None:
    adapter, _account, _parts = _world(settings={})
    found = _verdicts(adapter)
    assert not any(item.needs_person for item in found.values())
    assert found["whatsapp.floor.human_escalation"].allowed is False
    assert found["whatsapp.floor.government_use"].allowed is False
    adapter, _account, _parts = _world()
    for window in (False, None):
        closed = _verdicts(adapter, window=window)
        for name in ("opt_in", "customer_window", "template_approved"):
            assert closed[f"whatsapp.floor.{name}"].allowed is False
    assert _verdicts(adapter, blocked=None)["whatsapp.floor.opt_out"].allowed is False
    assert all(item.allowed is False and isinstance(item, FloorVerdict)
               for item in run(adapter.check(None, None)))


def test_a_text_goes_once_to_the_business_scoped_user() -> None:
    adapter, account, parts = _world()
    result = _send(adapter, account)
    assert (result.outcome, result.external_id) == (Outcome.DONE, "wamid.sent-1")
    (request,) = parts["http"].requests
    assert request.url == f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"
    assert request.headers["Authorization"] == "Bearer made-up-token"
    assert json.loads(request.body) == {
        "messaging_product": "whatsapp", "recipient_type": "individual",
        "recipient": USER, "type": "text", "text": {"body": "made up answer"},
    }


def test_a_phone_number_is_addressed_with_to() -> None:
    adapter, account, parts = _world()
    _send(adapter, account, to="15550000000")
    sent = json.loads(parts["http"].requests[0].body)
    assert sent["to"] == "+15550000000" and "recipient" not in sent


def test_a_template_is_sent_by_name_and_only_while_approved() -> None:
    adapter, account, parts = _world(TemplateName("made_up_template", "en_US"))
    assert _send(adapter, account, template=new_id()).outcome is Outcome.DONE
    sent = json.loads(parts["http"].requests[0].body)
    assert sent["type"] == "template"
    assert sent["template"] == {"name": "made_up_template", "language": {"code": "en_US"}}
    adapter, account, parts = _world(None)
    assert _send(adapter, account, template=new_id()).outcome is Outcome.REFUSED
    assert parts["http"].requests == []


def test_nothing_leaves_without_a_covering_permit_or_a_sound_target() -> None:
    adapter, account, parts = _world()
    assert _send(adapter, account, action="conversations.reply").outcome is Outcome.REFUSED
    assert _send(adapter, account, to="not a user").outcome is Outcome.REFUSED
    assert _send(adapter, account, text="x" * 4097).outcome is Outcome.REFUSED
    assert parts["http"].requests == []


@pytest.mark.parametrize(("status_code", "code", "outcome"), [
    (500, 131000, Outcome.UNKNOWN), (400, 131000, Outcome.UNKNOWN),
    (400, 131016, Outcome.UNKNOWN), (503, 130429, Outcome.UNKNOWN),
    (400, 131047, Outcome.REFUSED), (403, 10, Outcome.REFUSED),
])
def test_an_answer_maps_to_one_outcome(status_code: int, code: int, outcome: Outcome) -> None:
    adapter, account, parts = _world()
    parts["http"].status, parts["http"].error_code = status_code, code
    assert _send(adapter, account).outcome is outcome
    assert len(parts["http"].requests) == 1


def test_a_refused_token_and_a_rate_limit_are_named() -> None:
    adapter, account, parts = _world()
    parts["http"].status, parts["http"].error_code = 401, 190
    with pytest.raises(CredentialsRefused):
        _send(adapter, account)
    parts["http"].status, parts["http"].error_code = 400, 130429
    with pytest.raises(RefusedBeforeEffect) as caught:
        _send(adapter, account)
    assert caught.value.reason == "rate_limited" and caught.value.not_before is not None


def test_a_timeout_is_unknown_and_never_sent_again() -> None:
    adapter, account, parts = _world()
    parts["http"].fails = ConfigError("timed out")
    assert _send(adapter, account).outcome is Outcome.UNKNOWN
    assert len(parts["http"].requests) == 1


def test_reconcile_cannot_tell() -> None:
    adapter, account, parts = _world()
    effect = uuid4()
    result = run(adapter.reconcile(_ctx(), account.id, effect))
    assert (result.outcome, result.effect_id) == (Outcome.UNKNOWN, effect)
    assert parts["http"].requests == []


def test_disconnect_stops_the_account_and_destroys_the_token() -> None:
    adapter, account, parts = _world()
    run(adapter.disconnect(_ctx(), account.id))
    assert parts["store"].saved[0].status is AccountStatus.DISCONNECTED
    assert len(parts["secrets"].deleted) == 1
    assert parts["http"].requests == []


@pytest.mark.parametrize(("name", "args"), [
    ("start_connect", (None, "https://example.invalid/")), ("finish_connect", ("s", "c")),
    ("fetch_new", (None, None)), ("conversation", (None, "x")), ("publish", (None, None, None)),
    ("reply", (None, None, "x", None)), ("delete", (None, None, "x")),
    ("lookup_person", (None, "x")), ("deletions", (None, datetime.now(timezone.utc))),
])
def test_a_method_with_no_documented_call_is_not_wired(name: str, args: tuple) -> None:
    with pytest.raises(NotWired) as caught:
        run(getattr(WhatsAppNetwork(), name)(_ctx(), *args))
    assert caught.value.option_id == "whatsapp.network"
