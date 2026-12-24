"""One setting is changed after a profile is applied. Real Postgres, the app role."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.profiles.adapters.settings import (
    OrganisationSettings,
    OrganisationSettingsChange,
)
from kazsocial.modules.profiles.ports import ProfileRefused
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresSettingsStore
from kazsocial.modules.tenancy.ports import SettingScope
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_start import run

_DAYS = "conversations.private_text.max_days"
_APPROVAL = "governor.public_approval"
_CIRCUIT = "governor.circuit.default"


async def _organisation(ready, *, profile: str | None = "profiles.company") -> Context:
    tenant = uuid4()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 's-{tenant.hex[:12]}', 'Settings', 'إعدادات', 'company')"
    )
    if profile is not None:
        profiles = load_registered(ready.started.modules)
        written: list[str] = []
        apply_profile(
            profiles[profile], profiles, ready.started.modules, ready.started.registries,
            str(tenant), written.append,
        )
        await ready.migrator.execute(written[0])
    return Context(
        tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="change",
    )


async def _member(ready, ctx: Context, permission: str = "settings.manage") -> Context:
    tenant, user, member, role = ctx.tenant_id, new_id(), new_id(), new_id()
    for statement in (
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'lee')",
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{tenant}', '{user}', 'active', 'lee')",
        "insert into roles (id, tenant_id, key, name_en, name_ar) values "
        f"('{role}', '{tenant}', 'r-{str(role)[-8:]}', 'Admin', 'مدير')",
        "insert into role_permissions (id, tenant_id, role_id, permission) values "
        f"('{new_id()}', '{tenant}', '{role}', '{permission}')",
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{new_id()}', '{tenant}', '{member}', '{role}', 'tenant')",
    ):
        await ready.migrator.execute(statement)
    return Context(
        tenant_id=ctx.tenant_id, actor=Actor(ActorKind.MEMBER, member), trace_id="change",
    )


def _parts(ready) -> SimpleNamespace:
    store = PostgresSettingsStore({"database": ready.app}, registries=ready.started.registries)
    change = OrganisationSettingsChange(
        {"database": ready.app, "modules": ready.started.modules, "store": store},
        registries=ready.started.registries,
    )
    return SimpleNamespace(store=store, change=change)


async def _read(ready, ctx: Context, setting_id: str, module_id: str):
    reader = OrganisationSettings(
        {"database": ready.app, "modules": ready.started.modules, "module_id": module_id},
        registries=ready.started.registries,
    )
    return await reader.value(ctx, setting_id)


async def _audit(ready, ctx: Context) -> list[str]:
    found = await ready.migrator.fetch_text(
        "select coalesce(string_agg(target_id || ' ' || (details->>'old') || '>' || "
        "(details->>'new') || ' ' || actor_id::text, ';' order by seq), '') from audit_log "
        f"where tenant_id = '{ctx.tenant_id}' and action = 'settings.changed'"
    )
    return [item for item in str(found).split(";") if item]


def test_a_member_changes_one_setting_and_both_values_are_audited(ready) -> None:
    async def scenario() -> None:
        ctx = await _organisation(ready)
        admin = await _member(ready, ctx)
        parts = _parts(ready)
        await parts.change.change(admin, _DAYS, 10)
        assert await _read(ready, ctx, _DAYS, "conversations") == 10
        # The same value again is no change and writes no entry.
        await parts.change.change(admin, _DAYS, 10)
        await parts.change.change(admin, _DAYS, 30)
        await parts.change.change(admin, _CIRCUIT, "closed")
        who = str(admin.actor.id)
        assert await _audit(ready, ctx) == [
            f"{_DAYS} 30>10 {who}", f"{_DAYS} 10>30 {who}", f"{_CIRCUIT} open>closed {who}",
        ]
        assert await _read(ready, ctx, _CIRCUIT, "governor") == "closed"
        # Each entry's hash follows the one before it.
        assert await ready.migrator.fetch_text(
            "select count(*)::text from audit_log a join audit_log b "
            "on b.tenant_id = a.tenant_id and b.seq = a.seq + 1 "
            f"where a.tenant_id = '{ctx.tenant_id}' and b.prev_hash <> a.row_hash"
        ) == "0"

    run(scenario())


@pytest.mark.parametrize(
    ("setting_id", "value", "code"),
    [
        (_DAYS, 31, "beyond_floor"),
        (_DAYS, -1, "beyond_floor"),
        (_DAYS, "10", "beyond_floor"),
        (_APPROVAL, "none", "profile_limit"),
        (_APPROVAL, "sometimes", "bad_type"),
        ("governor.nothing", "x", "unknown_id"),
    ],
    ids=["past-the-floor", "negative", "wrong-type", "looser-than-profile", "no-choice", "undeclared"],
)
def test_a_value_the_floor_or_the_profile_forbids_is_refused(ready, setting_id, value, code) -> None:
    async def scenario() -> None:
        ctx = await _organisation(ready)
        admin = await _member(ready, ctx)
        before = await ready.migrator.fetch_text(
            f"select kazsocial_tenant_settings_json('{ctx.tenant_id}')::text")
        with pytest.raises(ProfileRefused) as refused:
            await _parts(ready).change.change(admin, setting_id, value)
        assert refused.value.problem.code == code
        assert await ready.migrator.fetch_text(
            f"select kazsocial_tenant_settings_json('{ctx.tenant_id}')::text") == before
        assert await _audit(ready, ctx) == []

    run(scenario())


def test_only_a_member_with_the_permission_and_only_after_a_profile(ready) -> None:
    async def scenario() -> None:
        ctx = await _organisation(ready)
        viewer = await _member(ready, ctx, "settings.view")
        admin = await _member(ready, ctx)
        parts = _parts(ready)
        for actor in (ctx, viewer):
            with pytest.raises(NotPermitted):
                await parts.change.change(actor, _DAYS, 10)
            with pytest.raises(NotPermitted):
                await parts.store.set_setting(actor, SettingScope.TENANT, _DAYS, 10)
        # Another organisation's admin has no right here.
        other = await _organisation(ready)
        outsider = Context(tenant_id=other.tenant_id, actor=admin.actor, trace_id="change")
        with pytest.raises(NotPermitted):
            await parts.change.change(outsider, _DAYS, 10)
        assert await _audit(ready, ctx) == [] == await _audit(ready, other)
        bare = await _organisation(ready, profile=None)
        with pytest.raises(ProfileRefused) as refused:
            await parts.change.change(await _member(ready, bare), _DAYS, 10)
        assert refused.value.problem.code == "no_profile"

    run(scenario())
