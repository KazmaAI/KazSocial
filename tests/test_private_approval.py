"""A private reply needs the same leave as a public one.

The organisation's ``governor.private_approval`` is read as
``governor.public_approval`` is: required, none, and nothing else permits.
"""

from __future__ import annotations

import pytest

from kazmax.kernel.errors import PolicyRefused
from kazmax.kernel.ids import new_id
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
