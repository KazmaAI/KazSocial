"""The gaps a module outside the repository found in what staff see and decide."""

from __future__ import annotations

import re
import shutil
import sys
import tomllib
from datetime import date, datetime, timezone
from dataclasses import replace
from pathlib import Path

import pytest

import test_runtime_repair as repair
import test_private_approval as private
import test_text_survival as survival
import test_approved_then_erased as erased
from kazsocial.kernel.errors import ConfigError, PolicyRefused, RefusedBeforeEffect
from kazsocial.modules.channels.ports import SentMessage
from kazsocial.modules.governor.ports import KillScope
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.storage.ports import NotYet
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

ROOT = Path(__file__).resolve().parents[1]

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
    from kazsocial.modules.channels.ports import Capability
    from kazsocial.modules.channels.services import desk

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

    from kazsocial.modules.channels.services.desk import gone_card
    from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
    from kazsocial.modules.security.ports import SecretValue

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

    from kazsocial.modules.channels.services.desk import gone_card
    from kazsocial.modules.security.ports import OutboundResponse

    sys.path.insert(0, str(Path(__file__).parents[1] / "examples" / "slack"))
    from kazsocial_slack_channel.adapters.channel import SlackChannel
    from kazsocial_slack_channel.simulator import SlackChannelSimulator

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

    from kazsocial.modules.channels.services.desk import gone_card
    from kazsocial.modules.security.ports import OutboundResponse

    sys.path.insert(0, str(Path(__file__).parents[1] / "examples" / "discord"))
    from kazsocial_discord_channel.adapters.channel import DiscordChannel

    calls: list = []

    class _Http:
        async def request(self, ctx, request):
            calls.append(request)
            return OutboundResponse(status=200, headers={}, body=b"{}")

    run(DiscordChannel({"http": _Http()}).update_card(None, None, "chat", "msg-7", gone_card()))
    (request,) = calls
    assert request.method == "PATCH" and request.url.endswith("/messages/msg-7")
    assert json.loads(request.body)["components"] == []


# -- D3: a reply quiet hours hold waits, and is sent once after them ----------

def _quiet_rows(action):
    from datetime import time

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.governor.ports import QuietHours

    return (QuietHours(
        id=new_id(), weekdays=tuple(range(7)), start=time(0, 0),
        end=time(23, 59, 59), time_zone="UTC", action=action),)


class _Quiet:
    """The governor's rules, with quiet hours this test turns on and off."""

    def __init__(self, world) -> None:
        self.rows: tuple = ()
        real = world.governor._policies

        class _Policies:
            def __getattr__(inner, name):
                return getattr(real, name)

            async def quiet_hours(inner, ctx):
                del ctx
                return self.rows

        world.governor._policies = _Policies()

    def begin(self, action=None) -> None:
        from kazsocial.modules.governor.ports import QuietAction

        self.rows = _quiet_rows(action or QuietAction.HOLD)

    def end(self) -> None:
        self.rows = ()


async def _runs(ready, world) -> str:
    return await ready.migrator.fetch_text(
        "select coalesce(string_agg(status, ',' order by created_at), '') from flow_runs "
        f"where tenant_id = '{world.tenant}'")


async def _wake_completions(ready) -> None:
    await ready.migrator.execute(
        "update domain_events set next_attempt_at = null where status = 'pending'")


@pytest.mark.parametrize("is_private", [False, True], ids=["public", "private"])
def test_an_automatic_reply_waits_out_the_quiet_hours(ready, is_private) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, is_private, f"quiet-auto-{is_private}")
        quiet = _Quiet(world)
        quiet.begin()
        action = "flows.send_private" if is_private else "flows.answer"
        with pytest.raises(NotYet) as held:
            await repair._route_automatic(world, action)
        assert held.value.not_before > datetime.now(timezone.utc)
        assert "Quiet hours" in str(held.value) and "ساعات الهدوء" in str(held.value)
        assert world.sender.sent == [] and await _runs(ready, world) == ""
        quiet.end()
        await repair._route_automatic(world, action)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_an_approved_reply_waits_and_is_sent_once(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._asking_world(ready, "public-reply", "quiet-approved")
        quiet = _Quiet(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        quiet.begin()
        await private._approve_and_resume(world)
        # However often it is looked at, a held reply uses up no attempt.
        for _ in range(15):
            await _wake_completions(ready)
            await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert await _runs(ready, world) == "waiting_for_approval"
        assert await ready.migrator.fetch_text(
            "select count(*)::text from domain_events where status = 'pending' "
            f"and tenant_id = '{world.tenant}' and next_attempt_at > now() "
            "and event_type = 'approvals.decided' and attempts = 0") == "1"
        quiet.end()
        await _wake_completions(ready)
        await world.flows._resume_completed(world.ctx)
        await world.flows._resume_completed(world.ctx)
        assert len(world.sender.sent) == 1
        assert await _runs(ready, world) == "done"

    run(scenario())


def test_quiet_hours_that_refuse_still_end_the_reply(ready) -> None:  # noqa: F811
    from kazsocial.modules.governor.ports import QuietAction

    async def scenario() -> None:
        world = await private._sending_world(ready, False, "quiet-deny")
        _Quiet(world).begin(QuietAction.SKIP)
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == [] and await _runs(ready, world) == "refused"

    run(scenario())


@pytest.mark.parametrize("approved", [False, True], ids=["automatic", "approved"])
def test_a_reply_held_past_the_bound_ends_with_a_record(ready, approved) -> None:  # noqa: F811
    async def scenario() -> None:
        if approved:
            world = await private._asking_world(ready, "public-reply", "quiet-long-approved")
        else:
            world = await private._sending_world(ready, False, "quiet-long")
        quiet = _Quiet(world)
        if approved:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        quiet.begin()
        if approved:
            await private._approve_and_resume(world)
        else:
            with pytest.raises(NotYet):
                await repair._route_automatic(world, "flows.answer")
        await ready.migrator.execute(
            "update flow_holds set held_since = now() - interval '2 days' "
            f"where tenant_id = '{world.tenant}'")
        if approved:
            await _wake_completions(ready)
            await world.flows._resume_completed(world.ctx)
        else:
            with pytest.raises(PolicyRefused):
                await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []
        assert await _runs(ready, world) == "refused"

    run(scenario())


@pytest.mark.parametrize("approved", [False, True], ids=["automatic", "approved"])
def test_quiet_hours_that_begin_at_the_handoff_hold_it(ready, approved) -> None:  # noqa: F811
    async def scenario() -> None:
        label = f"quiet-handoff-{approved}"
        world = await (
            private._asking_world(ready, "public-reply", label) if approved
            else private._sending_world(ready, False, label))
        quiet = _Quiet(world)
        real = world.flows._effects.renew

        async def renew(ctx, record):
            quiet.begin()
            return await real(ctx, record)

        world.flows._effects.renew = renew
        if approved:
            await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
            await private._approve_and_resume(world)
        else:
            with pytest.raises(NotYet):
                await repair._route_automatic(world, "flows.answer")
        assert world.sender.sent == []
        world.flows._effects.renew = real
        quiet.end()
        if approved:
            await _wake_completions(ready)
            await world.flows._resume_completed(world.ctx)
        else:
            await repair._route_automatic(world, "flows.answer")
        assert len(world.sender.sent) == 1
        assert await _runs(ready, world) == "done"

    run(scenario())


def test_quiet_hours_over_midnight_end_the_next_morning() -> None:
    from datetime import time

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.governor.ports import QuietHours
    from kazsocial.modules.governor.services.decide import _quiet_ends

    night = QuietHours(id=new_id(), weekdays=tuple(range(7)), start=time(22, 0),
                       end=time(7, 0), time_zone="Asia/Kuwait")
    evening = datetime(2026, 3, 1, 20, 0, tzinfo=timezone.utc)  # 23:00 in Kuwait
    assert _quiet_ends((night,), None, evening) == datetime(2026, 3, 2, 4, 0, tzinfo=timezone.utc)
    early = datetime(2026, 3, 1, 2, 0, tzinfo=timezone.utc)  # 05:00
    assert _quiet_ends((night,), None, early) == datetime(2026, 3, 1, 4, 0, tzinfo=timezone.utc)


# -- D4: a flow or a circuit the database would refuse is refused in words ----

def _a_flow(**changes):
    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus

    given = {
        "id": FlowId(new_id()), "name": f"d4-{new_id()}", "status": FlowStatus.ACTIVE,
        "trigger_id": "flows.interaction", "action_id": "flows.answer",
        "approval": FlowApproval.AUTOMATIC,
    }
    given.update(changes)
    return Flow(**given)


def _bad_flows():
    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.flows.ports import FlowApproval, LimitScope

    some, one = new_id(), LimitScope.ONE
    return {
        "policy-without-one": {"approval": FlowApproval.POLICY},
        "stopped-and-active": {"stopped": "by hand"},
        "one-person-unnamed": {"person_scope": one},
        "any-person-named": {"person_id": some},
        "one-circuit-unnamed": {"circuit_scope": one},
        "one-workspace-unnamed": {"workspace_scope": one},
        "policy-not-there": {"approval": FlowApproval.POLICY, "approval_policy_id": some},
        "person-not-there": {"person_scope": one, "person_id": some},
        "circuit-not-there": {"circuit_scope": one, "circuit_id": some},
        "workspace-not-there": {"workspace_scope": one, "workspace_id": some},
    }


def _bilingual(refused) -> None:
    said = str(refused.value)
    assert "violates" not in said and "constraint" not in said
    assert any("؀" <= letter <= "ۿ" for letter in said)
    assert any("a" <= letter.lower() <= "z" for letter in said)


def _author(world):
    """The world's own context, with the rights to set flows and circuits."""
    return replace(world.ctx, permissions=frozenset({"behaviour.manage", "settings.manage"}))


def test_a_flow_the_database_would_refuse_is_refused_in_words(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, False, "d4-flows")
        for name, changes in _bad_flows().items():
            with pytest.raises(ConfigError) as refused:
                await world.flows.create(_author(world), _a_flow(**changes))
            _bilingual(refused)
        twice = _a_flow()
        await world.flows.create(_author(world), twice)
        with pytest.raises(ConfigError) as refused:
            await world.flows.create(_author(world), twice)
        _bilingual(refused)

    run(scenario())


def test_a_circuit_the_database_would_refuse_is_refused_in_words(ready) -> None:  # noqa: F811
    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.governor.ports import Circuit, CircuitMode, UseKind

    async def scenario() -> None:
        world = await private._sending_world(ready, False, "d4-circuits")
        for changes in (
            {"account_id": new_id()},
            {"account_id": world.interaction.account_id, "per_person_per_day": 0},
        ):
            circuit = Circuit(
                id=new_id(), use=UseKind.SUMMON, mode=CircuitMode.OPEN, **changes)
            with pytest.raises(ConfigError) as refused:
                await world.governor.save_circuit(_author(world), circuit)
            _bilingual(refused)

    run(scenario())


# -- D5: a module whose platform terms were not read is not ready --------------

_EXAMPLES = ("bluesky", "discord", "line", "mastodon", "slack")
_LINE = ROOT / "examples" / "line" / "kazsocial_line_network"


def _terms_problems(tmp_path, notice_changes, source=_LINE) -> list[str]:
    """The check's profile problems for a copy of a module, its profile changed."""
    from kazsocial.kernel.loader import ModuleInfo, find_builtin
    from kazsocial.kernel.manifest import load_manifest
    from kazsocial.testing.profiles import profile_problems

    copy = tmp_path / source.name
    shutil.copytree(source, copy, ignore=shutil.ignore_patterns("__pycache__"))
    (profile,) = copy.glob("profiles/*.toml")
    profile.write_text(notice_changes(profile.read_text(encoding="utf-8")), encoding="utf-8")
    sys.path.insert(0, str(source.parent))
    try:
        module = ModuleInfo(
            load_manifest(copy / "module.toml"), source.name, copy, builtin=False)
        installed = tuple(find_builtin()) + (module,)
        return [str(item) for item in profile_problems(module, installed)]
    finally:
        sys.path.remove(str(source.parent))


@pytest.mark.parametrize("changed,refused", [
    (lambda text: text, False),
    (lambda text: re.sub(r'terms_read = "[^"]*"', "terms_read = false", text), True),
    (lambda text: re.sub(r'terms_read = "[^"]*"\r?\n', "", text), True),
], ids=["as-shipped", "said-not-read", "says-nothing"])
def test_the_check_refuses_terms_that_were_not_read(tmp_path, changed, refused) -> None:
    found = [item for item in _terms_problems(tmp_path, changed) if "terms" in item]
    assert bool(found) is refused, found


def test_an_untouched_starter_has_nothing_wired_to_refuse(tmp_path) -> None:
    starter = ROOT / "templates" / "network" / "kazsocial_place_network"
    text = (starter / "profiles" / "place.profile.toml").read_text(encoding="utf-8")
    assert "terms_read = false" in text
    assert not [
        item for item in _terms_problems(tmp_path, lambda said: said, starter) if "terms" in item]


@pytest.mark.parametrize("value", ["true", '"yesterday"', '"2026-13-40"', "7"])
def test_a_terms_reading_is_a_date_or_false(tmp_path, value) -> None:
    found = _terms_problems(
        tmp_path, lambda text: re.sub(r'terms_read = "[^"]*"', f"terms_read = {value}", text))
    assert any("terms_read" in item for item in found), found


@pytest.mark.parametrize("name", _EXAMPLES)
def test_each_example_states_a_reading_its_terms_file_records(name) -> None:
    (path,) = (ROOT / "examples" / name).glob("kazsocial_*/profiles/*.toml")
    notices = tomllib.loads(path.read_text(encoding="utf-8"))["notices"]
    dated = [item for item in notices if item.get("terms_read")]
    assert dated, "no notice records a reading"
    record = (ROOT / "examples" / name / "TERMS.md").read_text(encoding="utf-8")
    for item in dated:
        day = date.fromisoformat(item["terms_read"])
        assert day.isoformat() in record or f"{day.day} {day:%B %Y}" in record
        page = item["source"].removeprefix("https://")
        # LINE and Discord write some pages from their own root.
        assert page in record or page.split("/en/")[-1] in record
