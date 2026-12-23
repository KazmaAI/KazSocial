"""Round 4 of the outside review: approvals, roles, membership, secrets and desks."""

from __future__ import annotations

import pytest

from kazmax.kernel.effects import Outcome
from kazmax.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused, RefusedBeforeEffect
from kazmax.kernel.ids import new_id
from kazmax.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazmax.modules.channels.ports import ChannelConnection, ChatType, SentMessage
from kazmax.modules.channels.services.desk import ApprovalDesk
from kazmax.modules.effects.adapters.effects import PostgresEffectJournal
from kazmax.modules.effects.services.service import EffectService
from kazmax.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazmax.modules.governor.ports import Outcome as GovernorOutcome
from kazmax.modules.governor.ports import UseKind
from kazmax.modules.security.adapters.cipher import AesGcmEnvelopeCipher
from kazmax.modules.security.ports import SecretValue
from kazmax.modules.storage.ports import CouldNotTell

import test_inbound_events as inbound
import test_private_approval as approval
import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


# -- finding 2: a zero-vote approval and a stricter setting --------------------

_KEYS = {"private": "governor.private_approval", "public": "governor.public_approval"}


async def _zero_vote(ready, visibility: str, label: str):
    """A waiting run whose request a policy that needs no person approved."""
    private = visibility == "private"
    action = "conversations.send_private" if private else "conversations.reply"
    world = await repair._matrix_world(
        ready, private=private, action=action, label=f"zero-{label}",
    )
    await approval._set(world, "none", _KEYS[visibility])
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver) "
        f"values ('{new_id()}', '{world.tenant}', '{action}', 0, 0, false)"
    )
    parts = await repair._matrix_waiting(world)
    world.request, world.waiting, world.proposed = parts.request, parts.waiting, parts.proposed
    return world


async def _ran(world):
    return await world.flows._store.get_run(world.ctx, world.waiting.id)


@pytest.mark.parametrize("visibility", ["private", "public"])
def test_a_zero_vote_approval_sends_while_the_setting_is_none(ready, visibility) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, visibility, f"kept-{visibility}")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]

    run(scenario())


@pytest.mark.parametrize("value", ["required", None], ids=["required", "unset"])
@pytest.mark.parametrize("visibility", ["private", "public"])
def test_a_zero_vote_approval_ends_when_the_setting_changes(ready, visibility, value) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, visibility, f"changed-{visibility}-{value}")
        await approval._set(world, value, _KEYS[visibility])
        await world.flows._resume_completed(world.ctx)
        ended = await _ran(world)
        assert world.sender.sent == []
        assert ended.status.value == "refused"
        (told,) = await approval._told(world, ended.id)
        assert "no longer counts" in told

    run(scenario())


@pytest.mark.parametrize("moment", ["claim", "claimed", "final-gate"])
def test_a_zero_vote_approval_is_asked_again_at_every_step(ready, moment) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, "private", f"step-{moment}")
        if moment == "claim":
            allowed = await world.governor.decide(
                world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
            )
            assert allowed.outcome is GovernorOutcome.ALLOW
            await approval._set(world, "required")
            with pytest.raises(PolicyRefused):
                await world.governor.permit(world.ctx, allowed.id)
            return
        issue = world.governor.permit

        async def then_stricter(ctx, decision_id):
            issued = await issue(ctx, decision_id)
            await approval._set(world, "required")
            return issued

        if moment == "final-gate":
            world.governor.permit = then_stricter
            await world.flows._resume_completed(world.ctx)
        else:
            allowed = await world.governor.decide(
                world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
            )
            await issue(world.ctx, allowed.id)
            await approval._set(world, "required")
            await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert (await _ran(world)).status.value == "refused"

    run(scenario())


def test_a_setting_that_cannot_be_read_never_sends_a_zero_vote_approval(ready) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, "private", "unreadable")
        allowed = await world.governor.decide(
            world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
        )
        await ready.migrator.execute("revoke select on tenant_settings from kazmax_app")
        try:
            with pytest.raises(Exception, match="tenant_settings"):
                await world.governor.permit(world.ctx, allowed.id)
        finally:
            await ready.migrator.execute("grant select on tenant_settings to kazmax_app")
        assert world.sender.sent == []

    run(scenario())
