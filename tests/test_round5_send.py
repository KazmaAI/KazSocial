"""Round 5 of the outside review: the stop switch, cards, templates and settings at
the handoff."""

from __future__ import annotations

from uuid import uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused
from kazmax.kernel.ids import TenantId
from kazmax.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazmax.modules.governor.ports import KillScope

import test_gap_templates as templates
import test_private_approval as private
import test_round4_approval as round4
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


def _switches(world) -> PostgresKillSwitch:
    return PostgresKillSwitch({"database": world.ready.app})


async def _desk_world(ready, label: str):
    """Round 4's desk, with a chat app that sends what it is given."""
    world = await round4._desk_world(ready, label)
    world.channel.failed = True  # round 4's channel fails only its first send
    return world


def _worker_ctx(world) -> Context:
    """The context the worker builds: the organisation and no workspace."""
    return Context(
        tenant_id=TenantId(world.ctx.tenant_id), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="worker",
    )


# -- findings 1 and 2: every scope the database accepts, every outward act ----

_SCOPES = tuple(KillScope)


async def _engage(world, scope: KillScope, action: str) -> None:
    ids = {
        KillScope.WORKSPACE: world.workspace, KillScope.ACCOUNT: world.account_id,
    }
    await _switches(world).engage(
        world.ctx, scope, "stop", scope_id=ids.get(scope),
        action=action if scope is KillScope.ACTION_TYPE else None,
    )


async def _attempt(call) -> None:
    """A send or a card may be refused or may wait. It must only not leave."""
    try:
        await call
    except (PolicyRefused, KillSwitchEngaged):
        pass


async def _public_reply(ready, scope) -> list:
    world = await private._sending_world(ready, False, f"stop-pub-{scope.value}")
    await _engage(world, scope, "conversations.reply")
    await _attempt(world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id))
    return world.sender.sent


async def _private_send(ready, scope) -> list:
    world = await private._sending_world(ready, True, f"stop-priv-{scope.value}")
    await _engage(world, scope, "conversations.send_private")
    await _attempt(private._send(world))
    return world.sender.sent


async def _template(ready, scope) -> list:
    world = await templates._closed(ready, f"stop-tpl-{scope.value}")
    await private._set(world, "none")
    template = await world.store.record_template(world.ctx, templates._record(world))
    draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
    await _engage(world, scope, "conversations.send_private")
    await _attempt(templates._send(world, draft_id))
    return world.sender.sent


async def _card(ready, scope) -> list:
    world = await _desk_world(ready, f"stop-card-{scope.value}")
    await _engage(world, scope, "channel.card")
    await _attempt(round4._offer(world))
    return world.channel.cards


async def _send_after_restart(ready, scope) -> list:
    """Approved, then stopped before the worker resumes it."""
    world = await private._asking_world(ready, "private-reply", f"stop-resume-{scope.value}")
    await world.flows.reply_now(world.ctx, world.interaction.id, world.draft_id)

    async def stop(world):
        await _engage(world, scope, "conversations.send_private")

    (request,) = world.desk.requests
    await private.repair._matrix_approve(world, request)
    await stop(world)
    await _attempt(world.flows._resume_completed(_worker_ctx(world)))
    return world.sender.sent


_ACTS = {
    "public-reply": _public_reply, "private-send": _private_send, "template": _template,
    "card": _card,
    "send-after-restart": _send_after_restart,
}


@pytest.mark.parametrize("act", list(_ACTS))
@pytest.mark.parametrize("scope", _SCOPES, ids=[s.value for s in _SCOPES])
def test_every_stop_scope_stops_every_outward_act(ready, scope, act) -> None:  # noqa: F811
    async def scenario() -> None:
        assert await _ACTS[act](ready, scope) == []

    run(scenario())


@pytest.mark.parametrize("act", list(_ACTS))
def test_the_acts_leave_when_nothing_is_stopped(ready, act) -> None:  # noqa: F811
    """The table above means something only if each act would have left."""

    async def scenario() -> None:
        label = KillScope.TENANT
        original = _engage

        async def nothing(world, scope, action):
            del world, scope, action

        globals()["_engage"] = nothing
        try:
            assert len(await _ACTS[act](ready, label)) == 1
        finally:
            globals()["_engage"] = original

    run(scenario())


def test_a_switch_of_one_action_lets_another_action_go(ready) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "stop-other-action")
        await _engage(world, KillScope.ACTION_TYPE, "conversations.reply")
        await private._send(world)
        assert len(world.sender.sent) == 1

    run(scenario())


@pytest.mark.parametrize("scope, given", [
    (KillScope.ACTION_TYPE, {}),
    (KillScope.ACTION_TYPE, {"action": "conversations.send_privat"}),
    (KillScope.TENANT, {"action": "conversations.reply"}),
    (KillScope.TENANT, {"scope_id": uuid4()}),
    (KillScope.AUTONOMOUS, {"scope_id": uuid4()}),
    (KillScope.WORKSPACE, {"scope_id": uuid4()}),
    (KillScope.ACCOUNT, {"scope_id": uuid4()}),
], ids=["no-action", "unknown-action", "action-on-tenant", "other-tenant",
        "other-autonomous", "no-such-workspace", "no-such-account"])
def test_a_switch_that_could_never_match_is_refused(ready, scope, given) -> None:  # noqa: F811
    async def scenario() -> None:
        world = await private._sending_world(ready, True, "stop-refused")
        with pytest.raises(ConfigError):
            await _switches(world).engage(world.ctx, scope, "stop", **given)

    run(scenario())
