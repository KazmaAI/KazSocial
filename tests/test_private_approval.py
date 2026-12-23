"""A private reply needs the same leave as a public one.

The organisation's ``governor.private_approval`` is read as
``governor.public_approval`` is: required, none, and nothing else permits.
"""

from __future__ import annotations

import tomllib
from dataclasses import fields, replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import PolicyRefused
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.ids import new_id
from kazmax.modules.flows.ports import ApprovalPending
from kazmax.modules.governor.ports import JudgedAction
from kazmax.modules.profiles.ports import SettingRefused
from kazmax.modules.profiles.services.profiles import change_refusal, load_registered
from kazmax.modules.storage.ports import CouldNotTell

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
        f"select set_config('kazmax.tenant_id', '{world.tenant}', false);\n"
        f"{statement};\nreset kazmax.tenant_id;"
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
        if name != "option_off":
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
        shown = await world.governor.with_facts(world.ctx, record.proposed())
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
        shown = await world.governor.with_facts(world.ctx, claimed)
        assert (shown.answered_kind, shown.answered_at) == ("", None)
        assert shown.reply_window_open is None and shown.person_blocked is None

    run(scenario())


async def _block(world) -> None:
    """The platform reported that this person blocked the account."""
    await world.ready.migrator.execute(
        f"select set_config('kazmax.tenant_id', '{world.tenant}', false);\n"
        f"update conv_people set blocked_us = true where id = '{world.person_id}';\n"
        "reset kazmax.tenant_id;"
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
        assert (await world.governor.with_facts(world.ctx, record.proposed())).person_blocked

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
        / "kazmax_place_network" / "profiles" / "place.profile.toml"
    )
    return tomllib.loads(path.read_text(encoding="utf-8"))["settings"]


async def _store_settings(world, settings: dict) -> None:
    for key, value in settings.items():
        await world.ready.migrator.execute(
            f"select set_config('kazmax.tenant_id', '{world.tenant}', false);\n"
            "insert into tenant_settings (id, tenant_id, key, value) values "
            f"""('{new_id()}', '{world.tenant}', '{key}', '"{value}"') """
            "on conflict (tenant_id, key) do update set value = excluded.value;\n"
            "reset kazmax.tenant_id;"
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
        f"select set_config('kazmax.tenant_id', '{world.tenant}', false);\n"
        "insert into conv_reply_tokens "
        "(id, tenant_id, account_id, interaction_id, state, sealed, expires_at) values "
        f"('{new_id()}', '{world.tenant}', '{world.account_id}', '{world.interaction.id}', "
        f"'held', convert_to('made-up-token', 'UTF8'), now() + interval '{ends}');\n"
        "reset kazmax.tenant_id;"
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
