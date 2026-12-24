"""A person records what they found about an unknown send.

The send is left unknown the way it happens: the platform cannot answer and the
asking reaches its bound. Real Postgres, the runtime-repair world.
"""

from __future__ import annotations

import asyncio
import dataclasses
from uuid import UUID

import pytest

from kazsocial.kernel.context import Actor, ActorKind
from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.effects.ports import EffectStatus

import test_runtime_repair as repair
import test_send_records as records
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


async def _unknown(ready, label: str, *, ended: bool = True):
    """An approved reply the platform cannot answer for. *ended* stops the asking."""
    world = await records._world(ready)
    await records._with_effects(ready, world)
    case = await records._approved(ready, world, label)
    await records._die_during_send(world, delivered=True)
    world.sender.answer = "cannot"
    await records._make_stale(ready, case)
    await records._passes(ready, world, case, 12 if ended else 2)
    effect = UUID(await records._value(
        ready,
        "select id::text from effect_journal where idempotency_key = "
        f"'conversations.reply:{case['interaction']}:1'",
    ))
    return world, case, effect


async def _member(ready, world, *, may: bool = True):
    """The context of an active member, with or without effect.resolve."""
    tenant, user, member, role = repair._RESUME_TENANT, new_id(), new_id(), new_id()
    for statement in (
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'sam')",
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'sam')",
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'r-{str(role)[-8:]}', 'Resolver', 'حاسم')",
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{tenant}', '{role}', "
        f"'{'effect.resolve' if may else 'effect.view'}')",
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{tenant}', '{member}', '{role}', 'tenant')",
    ):
        await ready.migrator.execute(statement)
    return dataclasses.replace(world.ctx, actor=Actor(ActorKind.MEMBER, member))


def _service(world):
    return world.flows._effects


async def _audit(ready, effect) -> str:
    return await records._value(
        ready,
        "select coalesce(string_agg(action || '|' || (details->>'old_status') || '|' || "
        "(details->>'new_status') || '|' || (details->>'reason') || '|' || actor_kind, ';'), '') "
        f"from audit_log where target_id = '{effect}'",
    )


@pytest.mark.parametrize("happened", [True, False], ids=["it-was-sent", "it-was-not-sent"])
def test_a_finding_settles_all_four_and_sends_nothing(ready, happened) -> None:
    async def scenario() -> None:
        world, case, effect = await _unknown(ready, f"found-{happened}")
        ctx = await _member(ready, world)
        sent = list(world.sender.sent)
        record = await _service(world).resolve_by_person(
            ctx, effect, happened=happened, note="Read on the account's own page.",
        )
        expected = (
            {**records._SENT, "effect": "reconciled_done"} if happened else {
                "executed": "false", "claimed": "true", "run": "refused",
                "effect": "reconciled_absent", "publication": "failed",
            }
        )
        assert record.status is EffectStatus(expected["effect"])
        assert await records._story(ready, case) == expected
        assert await _audit(ready, effect) == (
            f"effect.resolved_by_person|unknown|{expected['effect']}|"
            "Read on the account's own page.|member"
        )
        # Nothing sends it again, however long the worker goes on.
        await records._passes(ready, world, case, 3)
        assert world.sender.sent == sent
        assert await records._story(ready, case) == expected

    run(scenario())


def test_only_a_member_with_the_permission_and_a_reason(ready) -> None:
    async def scenario() -> None:
        world, case, effect = await _unknown(ready, "refused-finding")
        may = await _member(ready, world)
        may_not = await _member(ready, world, may=False)
        before = await records._story(ready, case)
        for ctx, error, note in (
            (may_not, NotPermitted, "a reason"),
            (world.ctx, NotPermitted, "a reason"),
            (may, PolicyRefused, "   "),
        ):
            with pytest.raises(error):
                await _service(world).resolve_by_person(ctx, effect, happened=True, note=note)
        assert await records._story(ready, case) == before
        assert await _audit(ready, effect) == ""

    run(scenario())


def test_not_while_the_network_is_still_asked_and_not_a_settled_send(ready) -> None:
    async def scenario() -> None:
        world, case, effect = await _unknown(ready, "still-asked", ended=False)
        ctx = await _member(ready, world)
        with pytest.raises(PolicyRefused):
            await _service(world).resolve_by_person(ctx, effect, happened=False, note="early")
        await records._passes(ready, world, case, 10)
        await _service(world).resolve_by_person(ctx, effect, happened=True, note="seen")
        with pytest.raises(PolicyRefused):
            await _service(world).resolve_by_person(ctx, effect, happened=False, note="again")
        assert (await records._story(ready, case))["effect"] == "reconciled_done"

    run(scenario())


def test_of_two_people_at_once_one_records(ready) -> None:
    from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase

    async def scenario() -> None:
        world, case, effect = await _unknown(ready, "two-people")
        people = [await _member(ready, world), await _member(ready, world)]
        journals = [
            PostgresEffectJournal({"database": PostgresDatabase(
                {"dsn_ref": repair._APP_REF, "secrets": ready.vault},
            )})
            for _ in people
        ]
        results = await asyncio.gather(*(
            journal.resolve_by_person(ctx, effect, happened=found, note="I looked.")
            for journal, ctx, found in zip(journals, people, (True, False))
        ), return_exceptions=True)
        refused = [item for item in results if isinstance(item, PolicyRefused)]
        assert len(refused) == 1, results
        assert (await _audit(ready, effect)).count("effect.resolved_by_person") == 1
        story = await records._story(ready, case)
        assert (story["effect"], story["run"]) in (
            ("reconciled_done", "done"), ("reconciled_absent", "refused"),
        )

    run(scenario())
