"""The whole path through the composed program: a fake platform, model and chat app.

A message comes in, is drafted, asked about and approved, in the chat or on the
web, and sent once. Also: refused, stopped, erased in between, and an outcome
nobody knows.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from test_company_path import _model, _serve, ready  # noqa: F401  (the module fixture)
from test_could_not_tell import _channel, _hooked, _press, _value, _World
from test_start import run

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.modules.conversations.ports import EventEffect, PlatformEvent
from kazsocial.modules.governor.adapters.approvals_postgres import (
    PostgresApprovalStore,
    PostgresKillSwitch,
)
from kazsocial.modules.governor.ports import DecisionKind, DecisionSurface, KillScope
from kazsocial.modules.governor.services.kill_switch import KillSwitchService
from kazsocial.modules.governor.services.service import ApprovalService
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore

_ROUNDS = 6


class _Unanswered(_World):
    """The platform takes the reply and never says whether it arrived."""

    def _fake_platform(self, network) -> None:
        super()._fake_platform(network)
        sent = self.sent

        async def send(ctx, permit, account_id, target, content):
            sent.append(content.text)
            return EffectResult(Outcome.UNKNOWN, content.extras["effect_id"])

        async def reconcile(ctx, account_id, effect_id):
            return EffectResult(Outcome.UNKNOWN, effect_id)

        network.reply = network.send_private = send
        network.reconcile = reconcile


async def _rounds(world) -> None:
    for _ in range(_ROUNDS):
        await world.round()


async def _member(world) -> Context:
    """The reviewer, as a signed-in member of the web."""
    member = await _value(world.ready, world.ctx, "select id from members limit 1")
    return Context(
        tenant_id=world.ctx.tenant_id, actor=Actor(ActorKind.MEMBER, member), trace_id="web",
        permissions=frozenset({
            "approval.decide", "behaviour.manage", "kill_switch.engage", "kill_switch.release"}),
    ).in_workspace(world.ctx.workspace_id)


async def _may_stop(world) -> None:
    await world.ready.migrator.execute(
        "insert into role_permissions (id, tenant_id, role_id, permission) select "
        f"gen_random_uuid(), tenant_id, id, p from roles, "
        "unnest(array['kill_switch.engage', 'kill_switch.release']) as p "
        f"where tenant_id = '{world.ctx.tenant_id}' and key = 'reviewer'"
    )


async def _decide_on_the_web(world, kind: DecisionKind) -> None:
    ready, runtime = world.ready, world.runtime
    base = {"database": ready.app}
    service = ApprovalService(
        PostgresApprovalStore(base), PostgresRoleStore(base), None, {}, database=ready.app,
        drafts=runtime.store, revise=runtime.directory._revise, limit=runtime.directory._limit)

    async def work(session):
        return await session.fetch_one(
            "select id, draft_version from approval_requests where status = 'pending'")

    row = await ready.app.transaction(world.ctx, work)
    await service.decide(
        await _member(world), row["id"], kind, DecisionSurface.WEB,
        seen_version=row["draft_version"])


async def _erase(world) -> None:
    await world.runtime.store.apply_events(world.ctx, world.account.id, (PlatformEvent(
        EventEffect.DELETES, "m-1", datetime.now(timezone.utc),
        external_user_id="p-1"),))


async def _path(ready, ports, what: str) -> SimpleNamespace:
    world = (_Unanswered if what == "unknown" else _World)(ready, private=False)
    await world.build(*ports)
    await _may_stop(world)
    await _rounds(world)
    assert world.sent == [], "sent before anybody approved"
    switch = None
    if what == "stopped":
        base = {"database": ready.app}
        stop = KillSwitchService(PostgresKillSwitch(base), ready.app)
        switch = await stop.engage(await _member(world), KillScope.TENANT, "made up")
    if what == "erased":
        await _erase(world)
    if what in ("web", "web-refused"):
        kind = DecisionKind.APPROVE if what == "web" else DecisionKind.REJECT
        await _decide_on_the_web(world, kind)
    else:
        card = await _value(
            ready, world.ctx,
            "select id::text from channel_approval_cards order by created_at desc limit 1")
        assert card, "no card was sent"
        await world.runtime.desk.receive(world.ctx, _hooked(), _press(card))
    await _rounds(world)
    if switch is not None:
        assert world.sent == [], "sent while everything is stopped"
    return world


@pytest.mark.parametrize(
    ("what", "sends"),
    [("chat", 1), ("web", 1), ("web-refused", 0), ("stopped", 0), ("erased", 0), ("unknown", 1)],
)
def test_the_whole_path(ready, what: str, sends: int) -> None:  # noqa: F811
    async def scenario() -> None:
        model, model_port = await _serve(_model)
        channel, channel_port = await _serve(_channel)
        try:
            world = await _path(ready, (model_port, channel_port), what)
        finally:
            model.close()
            channel.close()
        assert len(world.sent) == sends, (what, await world.stored())

    run(scenario())

