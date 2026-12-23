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


# -- finding 3: the runtime's role is changed whole or not at all -------------

_OWNER_TABLES = ("users", "user_identities", "user_credentials", "user_sessions")


class _Interrupted:
    """The migrator, failing right after the statement that grants every table."""

    def __init__(self, migrator) -> None:
        self._migrator = migrator

    async def fetch_text(self, sql):
        return await self._migrator.fetch_text(sql)

    async def execute(self, sql):
        grant = "grant select, insert, update, delete on all tables in schema public to "
        at = sql.find(grant)
        if at >= 0:
            end = sql.find(";", at)
            end = len(sql) if end < 0 else end
            sql = f"{sql[:end]};\nselect 1/0{sql[end:]}"
        await self._migrator.execute(sql)


async def _rights(migrator, name: str) -> str:
    """Every table right the role has in effect, and whether it may use the schema."""
    return await migrator.fetch_text(
        "select coalesce(string_agg(c.relname || ':' || p.wanted, ',' order by 1), '') "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "cross join (values ('select'), ('insert'), ('update'), ('delete'), ('truncate')) "
        "as p(wanted) where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm') "
        f"and has_table_privilege('{name}', c.oid, p.wanted)"
    )


async def _role_exists(migrator, name: str) -> bool:
    return await migrator.fetch_text(
        f"select count(*) from pg_roles where rolname = '{name}'") == "1"


def test_an_interrupted_role_change_leaves_nothing_behind(ready) -> None:
    from kazmax.composition import prepare_runtime_role
    from kazmax.kernel.errors import ConfigError

    async def scenario() -> None:
        name = "role_cut_new"
        with pytest.raises(ConfigError):
            await prepare_runtime_role(_Interrupted(ready.migrator.migrator), name, "made-up-pass")
        assert not await _role_exists(ready.migrator, name)

        name = "role_cut_upgrade"
        await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        before = await _rights(ready.migrator, name)
        with pytest.raises(ConfigError):
            await prepare_runtime_role(_Interrupted(ready.migrator.migrator), name, "made-up-pass")
        assert await _rights(ready.migrator, name) == before
        for table in _OWNER_TABLES:
            assert f"{table}:" not in before

    run(scenario())


def test_a_prepared_role_holds_exactly_the_narrow_rights(ready) -> None:
    from kazmax.composition import prepare_runtime_role

    async def scenario() -> None:
        name = "role_exact"
        await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        expected = await ready.migrator.fetch_text(
            "select coalesce(string_agg(c.relname || ':' || p.wanted, ',' order by 1), '') "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "cross join (values ('select'), ('insert'), ('update'), ('delete')) as p(wanted) "
            "where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm') "
            "and c.relname not in ('users', 'user_identities', 'user_credentials', "
            "'user_sessions') and (p.wanted = 'select' or c.relkind in ('v', 'm') or exists ("
            "select 1 from pg_attribute a where a.attrelid = c.oid "
            "and a.attname = 'tenant_id' and not a.attisdropped))"
        )
        assert await _rights(ready.migrator, name) == expected

    run(scenario())


def test_a_role_that_would_still_reach_sign_ins_is_refused_unchanged(ready) -> None:
    from kazmax.composition import prepare_runtime_role
    from kazmax.kernel.errors import ConfigError

    async def scenario() -> None:
        name = "role_reads_all"
        await ready.migrator.execute(
            f"create role {name} nologin;\ngrant pg_read_all_data to {name}")
        with pytest.raises(ConfigError):
            await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        assert await ready.migrator.fetch_text(
            f"select rolcanlogin from pg_roles where rolname = '{name}'") == "f"

    run(scenario())
