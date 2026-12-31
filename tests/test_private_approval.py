"""A private reply needs the same leave as a public one.

The organisation's ``governor.private_approval`` is read as
``governor.public_approval`` is: required, none, and nothing else permits.
"""

from __future__ import annotations

import tomllib
from dataclasses import fields, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazsocial.modules.channels.ports import ChatType, MessageKind
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.channels.services.service import ChannelService
from kazsocial.modules.flows.ports import (
    ApprovalPending, Flow, FlowApproval, FlowId, FlowStatus,
)
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.governor.ports import JudgedAction
from kazsocial.modules.profiles.ports import SettingRefused
from kazsocial.modules.profiles.services.profiles import change_refusal, load_registered
from kazsocial.modules.storage.ports import CouldNotTell, NotYet

import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_PRIVATE = "governor.private_approval"
_SEND = "conversations.send_private"


async def _private_world(ready, label: str):
    return await repair._matrix_world(ready, private=True, action=_SEND, label=label)


async def _set(world, value: str | None, key: str = _PRIVATE) -> None:
    """The organisation's stored setting. None removes it."""
    where = f"tenant_id = '{world.tenant}' and key = '{key}'"
    if value is None:
        statement = f"delete from tenant_settings where {where}"
    else:
        statement = f"""update tenant_settings set value = '"{value}"' where {where}"""
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        f"{statement};\nreset kazsocial.tenant_id;"
    )


async def _send(world):
    return await world.flows.send_private(
        world.ctx, world.account_id, world.person_id, world.draft_id,
    )


@pytest.mark.parametrize(
    "value, policy", [("required", "approval"), (None, "approval")], ids=["required", "unset"],
)
def test_a_private_reply_with_no_flow_does_not_leave_without_a_person(
    ready, value, policy,
) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, f"noflow-{value}")
        await _set(world, value)
        with pytest.raises(PolicyRefused) as refused:
            await _send(world)
        # Required asks, and there is no desk here to ask. Unset refuses outright.
        assert refused.value.policy_id == policy
        assert world.sender.sent == []

    run(scenario())


def test_none_lets_the_private_reply_leave(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "none")
        await _set(world, "none")
        assert (await _send(world)).outcome.value == "done"
        assert world.sender.sent == ["First wording."]

    run(scenario())


def test_an_unreadable_setting_is_neither_a_yes_nor_a_no(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "unread")
        plain = world.governor._setting

        async def broken(ctx, key):
            if key == _PRIVATE:
                raise ConnectionError("no answer")
            return await plain(ctx, key)

        world.governor._setting = broken
        with pytest.raises(CouldNotTell):
            await _send(world)
        assert world.sender.sent == []

    run(scenario())


def test_an_automatic_flow_does_not_remove_the_approval(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "automatic")
        await _set(world, "required")
        with pytest.raises(PolicyRefused) as refused:
            await repair._route_automatic(world, "flows.send_private")
        assert refused.value.policy_id == "approval"
        assert world.sender.sent == []

    run(scenario())


@pytest.mark.parametrize("value", ["required", None], ids=["required", "unset"])
def test_a_policy_with_no_person_cannot_approve_a_private_action(ready, value) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, f"zero-{value}")
        await _set(world, value)
        await world.ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver) "
            f"values ('{new_id()}', '{world.tenant}', '{_SEND}', 0, 0, false)"
        )
        with pytest.raises(Exception, match="private action needs a person"):
            await repair._matrix_waiting(world)
        assert world.sender.sent == []

    run(scenario())


def test_a_profile_may_tighten_the_setting_and_never_loosen_it(ready) -> None:
    profiles = load_registered(ready.started.modules)
    registries = ready.started.registries

    def refusal(profile: str, value: str):
        return change_refusal(profile, profiles, registries, _PRIVATE, value)

    for strict in ("profiles.company", "profiles.corporate", "profiles.government"):
        assert refusal(strict, "none") is not None, strict
        assert refusal(strict, "required") is None, strict
    assert refusal("profiles.personal", "required") is None
    assert refusal("profiles.personal", "none") is None
    assert refusal("profiles.personal", "sometimes") is not None


class _Desk:
    """The least a desk does: the governor's own request, and no card to deliver."""

    def __init__(self, world) -> None:
        self.world = world
        self.requests: list = []

    async def open_request(self, ctx, interaction, draft, version, proposed, *, policy_id=None):
        del interaction
        request = await self.world.governor._open_request(
            ctx, proposed, draft.id, version.number, policy_id,
        )
        self.requests.append(request)
        return request

    async def send_card(self, ctx, interaction, request_id, draft, version):
        del ctx, interaction, request_id, draft, version
        return []

    async def mark_sent(self, ctx, request_id):
        await self.world.governor._mark_executed(ctx, request_id)


#: name -> (private world, draft action, an outside module's action)
_ACTIONS = {
    "public-reply": (False, "conversations.reply", False),
    "private-reply": (True, _SEND, False),
    "module-public": (False, "placeext.like", True),
    "module-private": (True, "placeext.note", True),
}


async def _asking_world(ready, name: str, label: str = ""):
    private, action, outside = _ACTIONS[name]
    world = await repair._matrix_world(
        ready, private=private, action=action, outside=outside, label=label or name,
    )
    await _set(world, "required")
    await _set(world, "required", "governor.public_approval")
    world.desk = _Desk(world)
    world.flows._approvals = world.desk
    return world


async def _run_of(world):
    (found,) = await world.flows._store.runs_for_interaction(world.ctx, world.interaction.id)
    return found


async def _approve_and_resume(world, change=None) -> None:
    """A person approves; *change* happens; then the worker resumes."""
    (request,) = world.desk.requests
    await repair._matrix_approve(world, request)
    if change is not None:
        await change(world)
    await world.flows._resume_completed(world.ctx)


async def _told(world, run_id) -> list[str]:
    found = await world.ready.migrator.fetch_text(
        "select coalesce(string_agg(payload->>'reason_en' || ' | ' || (payload->>'reason_ar'), "
        "chr(10)), '') from domain_events where event_type = 'flows.run_refused' "
        f"and aggregate_id = '{run_id}'"
    )
    return [line for line in str(found or "").split("\n") if line]


@pytest.mark.parametrize("name", list(_ACTIONS))
def test_reply_now_sends_what_was_approved(ready, name) -> None:
    """One call. The draft's action chooses the path, at first and at the resume."""

    async def scenario() -> None:
        world = await _asking_world(ready, name)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert world.sender.sent == []
        await _approve_and_resume(world)
        assert world.sender.sent == ["First wording."]
        assert (await _run_of(world)).status.value == "done"

    run(scenario())


def test_a_run_stored_as_a_public_answer_still_sends_its_private_draft(ready) -> None:
    """A run that waited before this repair names ``flows.answer``."""

    async def scenario() -> None:
        world = await _asking_world(ready, "private-reply", "legacy")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await world.ready.migrator.execute(
            "update flow_runs set action_id = 'flows.answer' "
            f"where interaction_id = '{world.interaction.id}'"
        )
        await _approve_and_resume(world)
        assert world.sender.sent == ["First wording."]

    run(scenario())


async def _network_refuses(world) -> None:
    async def send_private(ctx, permit, account_id, person, content):
        del ctx, permit, account_id, person
        return EffectResult(
            Outcome.REFUSED, content.extras["effect_id"], detail="The platform said no. رفضت المنصة.",
        )

    world.sender.send_private = send_private


#: What happens between the approval and the resume, and what staff then read.
_AFTER = {
    "restricted": (repair._v_restricted, "restricted"),
    # An opt-out also empties the draft, which staff hear first (flows 0009), once.
    "opted_out": (repair._v_opted_out, "erased"),
    "floor": (repair._v_floor_refused, "governor refused"),
    "option_off": (repair._v_option_off, "x.network"),
    "stop_switch": (repair._v_stop_switch, "stop-all switch"),
    "network": (_network_refuses, "platform said no"),
}


@pytest.mark.parametrize("name", list(_AFTER))
def test_a_refusal_after_the_approval_is_told_to_staff(ready, name) -> None:
    change, words = _AFTER[name]

    async def scenario() -> None:
        world = await _asking_world(ready, "private-reply", f"after-{name}")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await _approve_and_resume(world, change)
        waiting = await _run_of(world)
        assert world.sender.sent == []
        assert waiting.status.value == "refused"
        told = await _told(world, waiting.id)
        assert len(told) == 1, told
        english, arabic = told[0].split(" | ")
        assert english and any("\u0600" <= letter <= "\u06ff" for letter in arabic)
        if name == "floor":
            assert "x.floor.engaged_first" in english and "x.floor.engaged_first" in arabic
            assert "Reply only after the person engaged" in english
            assert "الرد فقط بعد أن يبدأ الشخص" in arabic
        elif name != "option_off":
            assert words in english, told

    run(scenario())


@pytest.mark.parametrize("call", ["reply_now", "send_private"])
def test_a_waiting_send_answers_with_a_type_that_is_not_a_result(ready, call) -> None:
    async def scenario() -> None:
        world = await _asking_world(ready, "private-reply", f"pending-{call}")
        answer = await (
            world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
            if call == "reply_now" else _send(world)
        )
        assert isinstance(answer, ApprovalPending), answer
        assert not isinstance(answer, EffectResult) and not hasattr(answer, "outcome")
        assert answer.run_id == (await _run_of(world)).id
        assert world.sender.sent == []

    run(scenario())


class _Seen:
    """Records what each floor was shown."""

    def __init__(self, world) -> None:
        self.proposals: list = []
        check = world.sender.check

        async def recording(ctx, proposed):
            self.proposals.append(proposed)
            return await check(ctx, proposed)

        world.sender.check = recording


def test_the_floors_are_shown_the_stored_facts(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "facts")
        await _set(world, "none")
        seen = _Seen(world)
        await _send(world)
        assert seen.proposals
        stored = await world.store.get_interaction(world.ctx, world.interaction.id)
        for proposed in seen.proposals:
            assert proposed.answered_kind == "conversations.mention"
            assert proposed.answered_at == stored.occurred_at
            # The matrix account has no window, and nobody blocked it.
            assert proposed.reply_window_open is True
            assert proposed.person_blocked is False

    run(scenario())


@pytest.mark.parametrize("hours, open_", [(1, True), (-1, False)], ids=["open", "closed"])
def test_a_timed_window_is_read_from_the_thread(ready, hours, open_) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, f"window-{open_}")
        await world.ready.migrator.execute(
            "update conv_threads set reply_window_ends_at = "
            f"now() + interval '{hours} hour' where id = '{world.conversation_id}'"
        )
        await world.ready.migrator.execute(
            f"update conv_accounts set reply_window = 'timed' where id = '{world.account_id}'"
        )
        record = await repair._matrix_record(world)
        shown = await world.governor._with_facts(world.ctx, record.proposed())
        assert shown.reply_window_open is open_

    run(scenario())


def test_a_caller_cannot_state_a_fact(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "claimed")
        record = await repair._matrix_record(world)
        plain = replace(record.proposed(), interaction_id=None, person_id=None)
        claimed = JudgedAction(
            **{item.name: getattr(plain, item.name) for item in fields(plain)},
            answered_kind="conversations.private_message", reply_window_open=True,
            person_blocked=False,
        )
        shown = await world.governor._with_facts(world.ctx, claimed)
        assert (shown.answered_kind, shown.answered_at) == ("", None)
        assert shown.reply_window_open is None and shown.person_blocked is None

    run(scenario())


async def _block(world) -> None:
    """The platform reported that this person blocked the account."""
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        f"update conv_people set blocked_us = true where id = '{world.person_id}';\n"
        "reset kazsocial.tenant_id;"
    )


def test_nothing_is_sent_to_a_person_who_blocked_the_account(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "blocked")
        await _set(world, "none")
        await _block(world)
        with pytest.raises(PolicyRefused) as refused:
            await _send(world)
        assert refused.value.policy_id == "conversations.person.blocked"
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.send_private")
        assert world.sender.sent == []
        record = await repair._matrix_record(world)
        assert (await world.governor._with_facts(world.ctx, record.proposed())).person_blocked

    run(scenario())


@pytest.mark.parametrize("name", list(_ACTIONS))
def test_an_approved_reply_to_a_person_who_then_blocked_is_told_to_staff(ready, name) -> None:
    async def scenario() -> None:
        world = await _asking_world(ready, name, f"blocked-{name}")
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await _approve_and_resume(world, _block)
        waiting = await _run_of(world)
        assert world.sender.sent == [] and waiting.status.value == "refused"
        (told,) = await _told(world, waiting.id)
        assert "blocked the account" in told and "حظر هذا الشخص" in told

    run(scenario())


@pytest.mark.parametrize("private", [False, True], ids=["public", "private"])
def test_a_block_that_arrives_before_the_network_call_is_told_to_staff(ready, private) -> None:
    """The last gate: the block lands after the governor allowed the send."""

    async def scenario() -> None:
        action = _SEND if private else "conversations.reply"
        world = await repair._matrix_world(
            ready, private=private, action=action, label=f"late-block-{private}",
        )
        await _set(world, "none")
        await _set(world, "none", "governor.public_approval")
        permit = world.governor.permit

        async def block_then_permit(ctx, decision_id):
            issued = await permit(ctx, decision_id)
            await _block(world)
            return issued

        world.governor.permit = block_then_permit
        await repair._route_automatic(
            world, "flows.send_private" if private else "flows.answer",
        )
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "blocked the account" in told

    run(scenario())


def test_an_unread_fact_is_not_a_permission(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "unread-fact")
        await _set(world, "none")
        seen = _Seen(world)

        async def broken(ctx, conversation_id):
            raise ConnectionError("no answer")

        record = await repair._matrix_record(world)
        world.store.get_conversation = broken
        decision = await world.governor.decide(world.ctx, record.proposed())
        assert decision.unread and seen.proposals == []

    run(scenario())


# -- the effect id an adapter is given (finding 17) --------------------------


def _ids(world, *, unread_once: bool) -> list:
    """Every effect id the adapter is given. The first send may stop unread."""
    given: list = []
    send = world.sender.send_private

    async def recording(ctx, permit, account_id, person, content):
        given.append(content.extras["effect_id"])
        if unread_once and len(given) == 1:
            raise SettingRefused(
                Bilingual("Could not read.", "تعذّرت القراءة."), reason="setting_unreadable",
            )
        return await send(ctx, permit, account_id, person, content)

    world.sender.send_private = recording
    return given


async def _journal(world) -> str:
    """Each journal row of this send: its id and attempt."""
    return str(await world.ready.migrator.fetch_text(
        "select string_agg(id::text || ' ' || attempt::text, ',') from effect_journal "
        f"where idempotency_key = '{_SEND}:{world.interaction.id}:1'"
    ))


def test_a_rerun_after_could_not_tell_gives_the_adapter_the_same_id(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "rerun")
        await _set(world, "none")
        given = _ids(world, unread_once=True)
        with pytest.raises(CouldNotTell):
            await _send(world)
        assert (await _send(world)).outcome is Outcome.DONE
        assert len(given) == 2 and given[0] == given[1]
        assert await _journal(world) == f"{given[0]} 2"

    run(scenario())


def test_a_send_stopped_before_the_adapter_keeps_its_id_for_the_rerun(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "rerun-early")
        await _set(world, "none")
        given = _ids(world, unread_once=False)
        record = world.store.record_publication

        async def broken(ctx, publication):
            world.store.record_publication = record
            raise ConnectionError("no answer")

        world.store.record_publication = broken
        with pytest.raises(CouldNotTell):
            await _send(world)
        first = await _journal(world)
        assert given == []
        await _send(world)
        assert await _journal(world) == f"{given[0]} 2"
        assert first == f"{given[0]} 1"

    run(scenario())


def test_an_approved_send_rerun_gives_the_adapter_the_same_id(ready) -> None:
    async def scenario() -> None:
        world = await _asking_world(ready, "private-reply", "rerun-approved")
        given = _ids(world, unread_once=True)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        await _approve_and_resume(world)
        assert len(given) == 1 and (await _run_of(world)).status.value == "waiting_for_approval"
        await world.ready.migrator.execute(
            "update domain_events set next_attempt_at = now() "
            f"where aggregate_id = '{world.desk.requests[0]}'"
        )
        await world.flows._resume_completed(world.ctx)
        assert len(given) == 2 and given[0] == given[1]
        assert (await _run_of(world)).status.value == "done"
        assert await _journal(world) == f"{given[0]} 2"

    run(scenario())


# -- a new organisation, whose circuit admits whoever wrote -------------------


def _starter_settings() -> dict:
    """The governor settings the network starter's own profile declares."""
    path = (
        Path(__file__).resolve().parents[1] / "templates" / "network"
        / "kazsocial_place_network" / "profiles" / "place.profile.toml"
    )
    return tomllib.loads(path.read_text(encoding="utf-8"))["settings"]


async def _store_settings(world, settings: dict) -> None:
    for key, value in settings.items():
        await world.ready.migrator.execute(
            f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
            "insert into tenant_settings (id, tenant_id, key, value) values "
            f"""('{new_id()}', '{world.tenant}', '{key}', '"{value}"') """
            "on conflict (tenant_id, key) do update set value = excluded.value;\n"
            "reset kazsocial.tenant_id;"
        )


@pytest.mark.parametrize("profile", ["starter", "profiles.company"])
def test_a_private_message_to_a_new_organisation_waits_for_a_person(
    ready, monkeypatch, profile,
) -> None:
    """With an open circuit and an automatic flow, only the approval holds it."""
    if profile == "profiles.company":
        real = repair.apply_profile

        def company(_personal, profiles, *rest):
            real(profiles[profile], profiles, *rest)

        monkeypatch.setattr(repair, "apply_profile", company)

    async def scenario() -> None:
        world = await repair._matrix_world(
            ready, private=True, action=_SEND, label=f"neworg-{profile[-5:]}",
        )
        if profile == "starter":
            declared = _starter_settings()
            assert declared["governor.circuit.default"] == "open"
            await _store_settings(world, declared)
        else:
            # The company profile keeps its own approvals; only the circuit opens.
            await _store_settings(world, {"governor.circuit.default": "open"})
        world.desk = _Desk(world)
        world.flows._approvals = world.desk

        await repair._route_automatic(world, "flows.send_private")
        assert world.sender.sent == []
        run_ = await _run_of(world)
        assert run_.status.value == "waiting_for_approval"
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == [], "sent before anyone approved"

        await _approve_and_resume(world)
        assert len(world.sender.sent) == 1

    run(scenario())


def test_a_block_that_arrives_while_the_draft_is_written_is_told_to_staff(ready) -> None:
    async def scenario() -> None:
        world = await _private_world(ready, "drafting-block")
        await _set(world, "none")
        draft_reply = world.flows._drafting.draft_reply

        async def blocked_meanwhile(ctx, request):
            await _block(world)
            return await draft_reply(ctx, request)

        world.flows._drafting.draft_reply = blocked_meanwhile
        with pytest.raises(PolicyRefused):
            await repair._route_automatic(world, "flows.send_private")
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "blocked the account" in told

    run(scenario())


# -- the platform's reply token ----------------------------------------------


class _Vault:
    """Opens a sealed token made by ``_hold_token``. It can be made to fail."""

    def __init__(self) -> None:
        self.fail = False

    async def open_value(self, ctx, sealed: bytes, *, aad: bytes):
        del ctx, aad
        if self.fail:
            raise ConnectionError("no answer")
        return SimpleNamespace(reveal=lambda: sealed.decode())


async def _hold_token(world, *, ends: str = "1 hour") -> None:
    await world.ready.migrator.execute(
        f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
        "insert into conv_reply_tokens "
        "(id, tenant_id, account_id, interaction_id, state, sealed, expires_at) values "
        f"('{new_id()}', '{world.tenant}', '{world.account_id}', '{world.interaction.id}', "
        f"'held', convert_to('made-up-token', 'UTF8'), now() + interval '{ends}');\n"
        "reset kazsocial.tenant_id;"
    )


async def _token_state(world) -> str:
    return await world.ready.migrator.fetch_text(
        f"select state from conv_reply_tokens where interaction_id = '{world.interaction.id}'"
    )


def _tokens(world, *, then: Exception | None = None) -> tuple[_Vault, list]:
    """The adapter has a vault, and notes the token of each send it is given."""
    vault, seen = _Vault(), []
    world.sender.config = {"secrets": vault}
    for method in ("reply", "send_private"):
        send = getattr(world.sender, method)

        async def noting(ctx, permit, account_id, target, content, _send=send):
            seen.append((content.reply_token.state.value, content.reply_token.value))
            if then is not None:
                raise then
            return await _send(ctx, permit, account_id, target, content)

        setattr(world.sender, method, noting)
    return vault, seen


async def _sending_world(ready, private: bool, label: str):
    world = await repair._matrix_world(
        ready, private=private, action=_SEND if private else "conversations.reply", label=label,
    )
    await _set(world, "none")
    await _set(world, "none", "governor.public_approval")
    return world


@pytest.mark.parametrize("private", [False, True], ids=["public", "private"])
@pytest.mark.parametrize("ends, seen_as", [
    ("1 hour", ("ready", "made-up-token")), ("-1 second", ("expired", "")),
], ids=["live", "expired"])
def test_the_send_is_given_its_messages_token(ready, private, ends, seen_as) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, private, f"token-{private}-{seen_as[0]}")
        await _hold_token(world, ends=ends)
        _vault, seen = _tokens(world)
        await repair._route_automatic(
            world, "flows.send_private" if private else "flows.answer",
        )
        assert seen == [seen_as]

    run(scenario())


@pytest.mark.parametrize("name", ["public-reply", "private-reply"])
def test_an_approved_reply_is_given_the_token(ready, name) -> None:
    async def scenario() -> None:
        world = await _asking_world(ready, name, f"token-{name}")
        await _hold_token(world)
        _vault, seen = _tokens(world)
        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        assert await _token_state(world) == "held"
        await _approve_and_resume(world)
        assert seen == [("ready", "made-up-token")]

    run(scenario())


def test_an_unknown_outcome_leaves_no_token_for_a_second_send(ready) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, True, "token-unknown")
        await _hold_token(world)
        _vault, seen = _tokens(world, then=ConnectionError("cut off"))
        assert (await _send(world)).outcome is Outcome.UNKNOWN
        assert await _token_state(world) == "used"
        await _send(world)
        assert seen == [("ready", "made-up-token")]

    run(scenario())


def test_a_token_that_cannot_be_read_keeps_the_reply_and_the_token(ready) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, True, "token-unread")
        await _hold_token(world)
        vault, seen = _tokens(world)
        vault.fail = True
        with pytest.raises(CouldNotTell):
            await _send(world)
        assert seen == [] and await _token_state(world) == "held"
        vault.fail = False
        assert (await _send(world)).outcome is Outcome.DONE
        assert seen == [("ready", "made-up-token")]

    run(scenario())


# -- a refusal that names a time: the reply waits for it ----------------------


def _later(**delta) -> datetime:
    return datetime.now(timezone.utc) + timedelta(**delta)


def _limited(world, *, times: int = 1, wait: dict | None = None) -> list:
    """The adapter refuses the first *times* sends until a little later."""
    calls: list = []
    for method in ("reply", "send_private"):
        send = getattr(world.sender, method)

        async def limited(ctx, permit, account_id, target, content, _send=send):
            calls.append(_later(**(wait or {"minutes": 10})))
            if len(calls) <= times:
                raise RefusedBeforeEffect(
                    "The platform is busy. المنصة مشغولة.",
                    reason="rate_limited", not_before=calls[-1],
                )
            return await _send(ctx, permit, account_id, target, content)

        setattr(world.sender, method, limited)
    return calls


def _drainer(world) -> Host:
    host = Host(None, world.store, world.flows)

    async def open_(ctx, account_id):
        del ctx, account_id
        return True

    host.account_open = open_
    return host


async def _work(world, column: str) -> str:
    return await world.ready.migrator.fetch_text(
        f"select {column}::text from conv_intake_work "
        f"where interaction_id = '{world.interaction.id}'"
    )


async def _due_now(world) -> None:
    await world.ready.migrator.execute(
        "update conv_intake_work set next_attempt_at = now() "
        f"where interaction_id = '{world.interaction.id}';\n"
        f"update domain_events set next_attempt_at = now() where tenant_id = '{world.tenant}'"
    )


async def _automatic_flow(world) -> None:
    await world.flows._store.create_flow(world.ctx, Flow(
        id=FlowId(new_id()), name=f"auto-{world.label}", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC,
    ))


def test_a_rate_limited_automatic_reply_waits_and_is_sent_once(ready) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, False, "limit-auto")
        await _automatic_flow(world)
        calls = _limited(world)
        host = _drainer(world)
        assert await host.drain(world.ctx, world.account_id) == 0
        assert world.sender.sent == [] and len(calls) == 1
        assert await _work(world, "status") == "pending"
        assert await _work(world, "attempts") == "0"
        assert await world.ready.migrator.fetch_text(
            f"select (next_attempt_at >= '{calls[0].isoformat()}')::text "
            f"from conv_intake_work where interaction_id = '{world.interaction.id}'"
        ) == "true"
        assert await host.drain(world.ctx, world.account_id) == 0 and len(calls) == 1
        await _due_now(world)
        assert await host.drain(world.ctx, world.account_id) == 1
        assert len(world.sender.sent) == 1 and len(calls) == 2

    run(scenario())


async def _rate_limited_approval(ready, label: str, *, wait=None, times: int = 1):
    """An approved public reply whose first send is refused until later."""
    world = await _asking_world(ready, "public-reply", label)
    calls = _limited(world, times=times, wait=wait)
    await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
    await _approve_and_resume(world)
    return world, calls


def test_a_rate_limited_approved_reply_waits_until_the_time_given(ready) -> None:
    async def scenario() -> None:
        world, calls = await _rate_limited_approval(ready, "limit-approved")
        assert world.sender.sent == []
        assert (await _run_of(world)).status.value == "waiting_for_approval"
        assert await world.ready.migrator.fetch_text(
            "select string_agg((attempts = 0 and next_attempt_at >= "
            f"'{calls[0].isoformat()}')::text, ',') from domain_events "
            f"where tenant_id = '{world.tenant}' and event_type = 'approvals.decided' "
            "and status = 'pending'"
        ) == "true"
        await world.flows._resume_completed(world.ctx)
        assert len(calls) == 1, "sent before the time"
        await _due_now(world)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]
        assert (await _run_of(world)).status.value == "done"

    run(scenario())


async def _expire(world) -> None:
    await world.ready.migrator.execute(
        "update approval_requests set expires_at = now() - interval '1 second' "
        f"where tenant_id = '{world.tenant}'"
    )


#: What happens while the reply waits, and what staff then read.
_WHILE_WAITING = {
    "blocked": (_block, "blocked the account"),
    "stop_switch": (repair._v_stop_switch, "stop-all switch"),
    "floor": (repair._v_floor_refused, "governor refused"),
    "expired": (_expire, "expired"),
}


@pytest.mark.parametrize("name", list(_WHILE_WAITING))
def test_every_gate_is_asked_again_after_the_wait(ready, name) -> None:
    change, words = _WHILE_WAITING[name]

    async def scenario() -> None:
        world, calls = await _rate_limited_approval(ready, f"limit-{name}")
        await change(world)
        await _due_now(world)
        await world.flows._resume_completed(world.ctx)
        ended = await _run_of(world)
        assert world.sender.sent == [] and len(calls) == 1
        assert ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        if name == "floor":
            assert "x.floor.engaged_first" in told
            assert "Reply only after the person engaged" in told
            assert "الرد فقط بعد أن يبدأ الشخص" in told
        else:
            assert words in told, told

    run(scenario())


def test_a_moderation_rule_added_after_approval_is_asked_again(ready) -> None:
    """fix-rest2: a rule added after the person's yes cannot ride that approval to a send."""

    async def scenario() -> None:
        world = await _asking_world(ready, "public-reply", "rest2-moderation")
        from kazsocial.modules.moderation.adapters.store import PostgresModerationStore

        # Read the organisation's real moderation rules, not the empty test stand-in.
        world.governor._moderation = PostgresModerationStore({"database": world.ready.app})

        await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
        (request,) = world.desk.requests
        await repair._matrix_approve(world, request)

        # A before-publish rule is added only after the person approved the words.
        await world.ready.migrator.execute(
            "insert into moderation_policies "
            "(id, tenant_id, name, stage, rules, active) values ("
            f"'{new_id()}', '{world.tenant}', 'rule-added-after-approval', "
            "'before_publish', "
            '\'[{"check": "toxicity", "threshold": 0.5, '
            '"action": "require_approval", "provider_option": null}]\'::jsonb, true)'
        )

        await world.flows._resume_completed(world.ctx)

        assert world.sender.sent == [], "the stale approval must not send under the new rule"
        run = await _run_of(world)
        assert run.status.value == "waiting_for_approval"
        state = await world.flows._waiting(world.ctx, run)
        new_request = state.request_id
        assert str(new_request) != str(request), "the person is asked again under a new request"

        # The same reviewer approves the same words under the new rule: one send, no duplicate.
        reviewer = await world.ready.migrator.fetch_text(
            "select m.id from members m join users u on u.id = m.user_id "
            f"where m.tenant_id = '{world.tenant}' "
            f"and u.email = 'reviewer-m-{world.label}-{world.tenant}@repair.test'"
        )
        await world.ready.migrator.execute(
            "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
            f"values ('{new_id()}', '{world.tenant}', '{new_request}', '{reviewer}', 'approve', 'desk')"
        )
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]
        assert (await _run_of(world)).status.value == "done"

    run(scenario())


def test_a_wait_past_the_bound_ends_the_approved_reply(ready) -> None:
    async def scenario() -> None:
        world, _calls = await _rate_limited_approval(ready, "limit-far", wait={"days": 30})
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "longer than a reply may wait" in told, told

    run(scenario())


def test_repeated_waits_are_bounded_from_the_first_attempt(ready) -> None:
    async def scenario() -> None:
        world, calls = await _rate_limited_approval(ready, "limit-again", times=9)
        await world.ready.migrator.execute(
            "update effect_journal set created_at = now() - interval '25 hours' "
            f"where tenant_id = '{world.tenant}'"
        )
        await _due_now(world)
        await world.flows._resume_completed(world.ctx)
        ended = await _run_of(world)
        assert len(calls) == 1 and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "longer than a reply may wait" in told, told

    run(scenario())


def test_a_wait_past_the_bound_ends_an_automatic_reply(ready) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, False, "limit-auto-far")
        _limited(world, wait={"days": 30})
        await repair._route_automatic(world, "flows.answer")
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "longer than a reply may wait" in told, told

    run(scenario())


def test_automatic_waits_are_bounded_from_the_first_attempt(ready) -> None:
    async def scenario() -> None:
        world = await _sending_world(ready, False, "limit-auto-again")
        calls = _limited(world, times=9)
        with pytest.raises(NotYet):
            await repair._route_automatic(world, "flows.answer")
        await world.ready.migrator.execute(
            "update effect_journal set created_at = now() - interval '25 hours' "
            f"where tenant_id = '{world.tenant}'"
        )
        await repair._route_automatic(world, "flows.answer")
        ended = await _run_of(world)
        assert len(calls) == 1 and ended.status.value == "refused"
        assert world.sender.sent == []

    run(scenario())


def test_the_bluesky_rate_limit_names_its_time(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples" / "bluesky"))
    from kazsocial_bluesky_network.ports import RateLimited

    until = _later(minutes=5)
    assert RateLimited(until).not_before == until


# -- a member who is no longer active: their vote no longer counts ------------


async def _status(world, member, status: str) -> None:
    await world.ready.migrator.execute(
        f"update members set status = '{status}' where id = '{member}'"
    )


async def _vote(world, request, member) -> None:
    await world.ready.migrator.execute(
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, channel) "
        f"values ('{new_id()}', '{world.tenant}', '{request}', '{member}', 'approve', 'desk')"
    )


async def _request_row(world, request) -> str:
    return await world.ready.migrator.fetch_text(
        "select status || ' ' || approvals_count || ' ' || "
        f"kazsocial_request_permits(tenant_id, id) from approval_requests where id = '{request}'"
    )


async def _asked(ready, label: str, *, needed: int = 1):
    """A public reply waiting for *needed* people."""
    world = await _asking_world(ready, "public-reply", label)
    if needed > 1:
        await world.ready.migrator.execute(
            "insert into approval_policies "
            "(id, tenant_id, action, required_approvals, priority, second_approver) "
            f"values ('{new_id()}', '{world.tenant}', 'conversations.reply', {needed}, 0, false)"
        )
    await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)
    (world.request,) = world.desk.requests
    return world


async def _member(world, name: str):
    return await repair._reviewer(world.ready, world.tenant, f"{name}-{world.label}")


@pytest.mark.parametrize("status", ["suspended", "removed"])
def test_a_vote_stops_counting_when_its_member_is_no_longer_active(ready, status) -> None:
    async def scenario() -> None:
        world = await _asked(ready, f"two-{status}", needed=2)
        first, second, third = [await _member(world, n) for n in ("a", "b", "c")]
        await _vote(world, world.request, first)
        await _status(world, first, status)
        await _vote(world, world.request, second)
        assert await _request_row(world, world.request) == "pending 1 false"
        await _vote(world, world.request, third)
        assert await _request_row(world, world.request) == "approved 2 true"

    run(scenario())


def test_a_lenders_suspension_ends_the_vote_given_with_the_lent_right(ready) -> None:
    async def scenario() -> None:
        world = await _asked(ready, "lent", needed=2)
        lender, other = await _member(world, "lender"), await _member(world, "other")
        borrower = await _member(world, "borrower")
        await world.ready.migrator.execute(
            f"delete from member_roles where member_id = '{borrower}';\n"
            "insert into delegations "
            "(id, tenant_id, from_member_id, to_member_id, role_id, starts_at, ends_at) "
            f"select '{new_id()}', tenant_id, member_id, '{borrower}', role_id, "
            "now() - interval '1 hour', now() + interval '1 hour' "
            f"from member_roles where member_id = '{lender}'"
        )
        await _vote(world, world.request, borrower)
        await _status(world, lender, "suspended")
        await _vote(world, world.request, other)
        assert await _request_row(world, world.request) == "pending 1 false"

    run(scenario())


@pytest.mark.parametrize("status", ["suspended", "removed"])
def test_an_approved_unsent_reply_closes_when_its_approver_leaves(ready, status) -> None:
    async def scenario() -> None:
        world = await _asked(ready, f"unsent-{status}")
        member = await _member(world, "a")
        await _vote(world, world.request, member)
        await _status(world, member, status)
        await world.flows._resume_completed(world.ctx)
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "an approver left" in told and "لم يعد" in told
        assert await _request_row(world, world.request) == "cancelled 1 false"

    run(scenario())


def test_the_final_gate_stops_a_reply_whose_approver_just_left(ready) -> None:
    async def scenario() -> None:
        world = await _asked(ready, "final-gate")
        member = await _member(world, "a")
        await _vote(world, world.request, member)
        claimed = world.governor.permit

        async def leaves_then(ctx, decision_id):
            issued = await claimed(ctx, decision_id)
            await _status(world, member, "suspended")
            return issued

        async def leaves_then_claimed(ctx, decision_id, key):
            issued = await again(ctx, decision_id, key)
            await _status(world, member, "suspended")
            return issued

        again = world.governor._permit_for_claimed
        world.governor.permit = leaves_then
        world.governor._permit_for_claimed = leaves_then_claimed
        await world.flows._resume_completed(world.ctx)
        ended = await _run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await _told(world, ended.id)
        assert "an approver left" in told

    run(scenario())


@pytest.mark.parametrize("when", ["after", "before-it-is-recorded"])
def test_a_send_that_already_left_stays_as_recorded(ready, when) -> None:
    async def scenario() -> None:
        world = await _asked(ready, f"left-{when[:5]}")
        member = await _member(world, "a")
        await _vote(world, world.request, member)
        record = world.flows._record_execution

        async def leaves_first(ctx, request_id):
            await _status(world, member, "suspended")
            await record(ctx, request_id)

        if when != "after":
            world.flows._record_execution = leaves_first
        await world.flows._resume_completed(world.ctx)
        await _status(world, member, "suspended")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]
        assert (await _run_of(world)).status.value == "done"
        assert await world.ready.migrator.fetch_text(
            "select status || ' ' || (executed_at is not null)::text "
            f"from approval_requests where id = '{world.request}'"
        ) == "approved true"

    run(scenario())


def test_a_suspended_members_press_is_an_ordinary_refusal(ready) -> None:
    async def scenario() -> None:
        world = await _asked(ready, "press")
        member = await _member(world, "a")
        connection, card = new_id(), new_id()
        bot, hook = new_id(), new_id()
        await world.ready.migrator.execute(
            "insert into secret_refs (id, tenant_id, name, purpose) values "
            f"('{bot}', '{world.tenant}', 'bot', 'channel'), "
            f"('{hook}', '{world.tenant}', 'hook', 'channel');\n"
            "insert into channel_connections (id, tenant_id, workspace_id, kind, name, "
            "bot_token_ref_id, signing_secret_ref_id, status) values "
            f"('{connection}', '{world.tenant}', '{world.workspace}', 'channel.telegram', "
            f"'desk', '{bot}', '{hook}', 'active')"
        )
        links = PostgresChannelLinks({"database": world.ready.app})
        issued = await links.issue_code(world.ctx, member, "channel.telegram", connection)
        link = await links.redeem_code(
            world.ctx, connection, issued.code, "u1", ChatType.DIRECT, "u1",
        )
        await world.ready.migrator.execute(
            "insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, "
            "member_id, draft_id, draft_version, channel, expires_at) values "
            f"('{card}', '{world.tenant}', '{world.request}', '{link.id}', '{member}', "
            f"'{world.draft_id}', 1, 'channel.telegram', now() + interval '1 day')"
        )
        await _status(world, member, "suspended")
        bound = SimpleNamespace(id=connection)
        message = SimpleNamespace(
            kind=MessageKind.BUTTON_PRESS, sender_id="u1", button_payload=f"approve:{card}",
            callback_ref="cb",
        )
        answers: list[str] = []

        async def acknowledge(ctx, connection, callback_ref, text=None):
            answers.append(text)

        async def parse_webhook(headers, body):
            return (message,)

        async def handshake(headers, query, body):
            return None

        desk = ApprovalDesk(
            world.ready.app,
            SimpleNamespace(
                parse_webhook=parse_webhook, handshake=handshake, acknowledge=acknowledge,
            ),
            None, None, links=links,
        )
        desk._bound = bound

        async def verified(ctx, headers, body):
            return True

        desk.verified = verified

        class _Route:
            async def route(self, key):
                return world.ctx.tenant_id, bound

        class _Desks:
            async def for_connection(self, ctx, found):
                return desk

        service = ChannelService(_Route(), None, None, {}, desks=_Desks())
        # The delivery is taken, so it is not sent again, and the presser is told.
        assert (await service.receive_webhook("k", {}, {}, b"{}")).status == 200
        (said,) = answers
        assert "not active" in said and "غير نشط" in said
        for leak in ("RaiseException", "CONTEXT", "PL/pgSQL", "kazsocial_"):
            assert leak not in said
        assert world.sender.sent == []
        assert await world.ready.migrator.fetch_text(
            "select status || ' ' || (select count(*) from approval_decisions "
            f"where request_id = '{world.request}') from channel_approval_cards "
            f"where id = '{card}'"
        ) == "pending 0"

    run(scenario())


def test_the_private_send_option_is_wired_and_off_it_stops_the_send(ready) -> None:
    """With it on, ``test_none_lets_the_private_reply_leave`` sends."""
    from kazsocial.kernel.options import Status
    from kazsocial.kernel.registry import RegistryKind

    option_id = "conversations.approval.send_private"
    option = ready.started.registries.get(RegistryKind.OPTIONS, option_id).value
    assert option.status is Status.WIRED

    async def scenario() -> None:
        world = await _private_world(ready, "option-off")
        await _set(world, "none")
        await world.ready.migrator.execute(
            f"select set_config('kazsocial.tenant_id', '{world.tenant}', false);\n"
            "update profile_options set enabled = false "
            f"where tenant_id = '{world.tenant}' and option_id = '{option_id}';\n"
            "reset kazsocial.tenant_id;"
        )
        with pytest.raises(PolicyRefused):
            await _send(world)
        assert world.sender.sent == []

    run(scenario())
