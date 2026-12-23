"""Setting an organisation up through public calls. Real Postgres, both database roles."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.effects import Outcome
from kazmax.kernel.errors import ConfigError, KazmaXError, NotPermitted, NotWired, PolicyRefused
from kazmax.kernel.i18n import Bilingual, Locale
from kazmax.kernel.ids import MemberId, new_id
from kazmax.kernel.paging import PageRequest
from kazmax.modules.effects.ports import EffectId
from kazmax.modules.identity.adapters.users_postgres import PostgresUserStore
from kazmax.modules.networks.x.adapters.network import XNetwork
from kazmax.modules.networks.x.adapters.simulator import FakeX
from kazmax.modules.storage.adapters.postgres import PostgresDatabase
from kazmax.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazmax.modules.storage.ports import RouteKind
from kazmax.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazmax.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazmax.modules.tenancy.ports import (
    GrantId,
    MemberStatus,
    Principal,
    PrincipalKind,
    RoleGrant,
    Scope,
    ScopeKind,
    TenantKind,
    TenantRequest,
    TenantStatus,
)
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_start import MemoryVault, run


def _stores(ready):
    owner = PostgresDatabase(dict(ready.migrator.config))
    app = {"database": ready.app}

    class Stores:
        owner_tenants = PostgresTenantStore({"database": owner})
        tenants = PostgresTenantStore(app)
        org = PostgresOrgStore(app)
        members = PostgresMemberStore(app)
        roles = PostgresRoleStore(app)
        users = PostgresUserStore(app)

    return Stores


def _as(ctx: Context, member_id) -> Context:
    return Context(tenant_id=ctx.tenant_id, actor=Actor(ActorKind.MEMBER, member_id), trace_id="setup")


def _system(tenant_id) -> Context:
    return Context(tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="setup")


async def _organisation(s, email: str | None = None):
    """A new organisation, its context and its first member's context."""
    slug = f"s-{uuid4().hex[:12]}"
    email = email or f"owner-{slug}@example.test"
    tenant = await s.owner_tenants.create_tenant(TenantRequest(
        name="Made Up", name_ar="وهمية", slug=slug, kind=TenantKind.COMPANY, owner_email=email,
    ))
    ctx = _system(tenant.id)
    user = await s.users.find_by_email(email.upper())
    first = await s.members.member_for_user(ctx, user.id)
    return tenant, ctx, _as(ctx, first.id)


async def _member(s, admin: Context, *role_keys: str):
    email = f"m-{uuid4().hex[:12]}@example.test"
    user = await s.users.create_user(email, "lee", Locale.EN)
    member = await s.members.add_member(admin, user.id, email=email, display_name="lee")
    for key in role_keys:
        await _grant(s, admin, member.id, (await s.roles.role_by_key(admin, key)).id)
    return member


async def _grant(s, actor: Context, member_id, role_id, **more) -> RoleGrant:
    return await s.roles.grant(actor, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member_id),
        role_id=role_id, scope=more.pop("scope", Scope(ScopeKind.TENANT)), **more,
    ))


async def _may(ready, ctx: Context, member_id, permission: str) -> bool:
    async def work(session):
        return await session.fetch_value(
            "select kazmax_member_may(%s, %s, %s)", (ctx.tenant_id, member_id, permission))

    return await ready.app.transaction(ctx, work)


async def _actions(ready, ctx: Context) -> list[str]:
    found = await ready.migrator.fetch_text(
        "select coalesce(string_agg(action, ',' order by seq), '') from audit_log "
        f"where tenant_id = '{ctx.tenant_id}'")
    return [item for item in str(found).split(",") if item]


async def _count(ready, table: str, ctx: Context) -> int:
    return int(await ready.migrator.fetch_text(
        f"select count(*)::text from {table} where tenant_id = '{ctx.tenant_id}'"))


def test_the_runtime_role_cannot_create_an_organisation(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        slug = f"no-{uuid4().hex[:12]}"
        with pytest.raises(NotPermitted):
            await s.tenants.create_tenant(TenantRequest(
                name="No", slug=slug, kind=TenantKind.COMPANY, owner_email="no@example.test"))

        async def raw(session):
            await session.execute(
                "insert into tenants (id, slug, name_en, name_ar) values (%s, %s, 'x', 'س')",
                (uuid4(), slug))

        with pytest.raises(Exception, match="row-level security"):
            await ready.app.transaction(_system(uuid4()), raw)
        assert await ready.migrator.fetch_text(
            f"select count(*)::text from tenants where slug = '{slug}'") == "0"

    run(scenario())


def test_one_organisation_does_not_read_another_and_the_runtime_still_routes(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        one, first_ctx, _ = await _organisation(s)
        two, second_ctx, _ = await _organisation(s)

        async def seen(session):
            return await session.fetch_all("select id from tenants")

        rows = await ready.app.transaction(first_ctx, seen)
        assert [row["id"] for row in rows] == [one.id]
        assert await ready.app.dispatcher_transaction(seen) == []
        assert {one.id, two.id} <= set(await ready.app.tenant_ids())
        assert (await s.tenants.get_tenant(second_ctx)).slug == two.slug

        routes = PostgresTenantRoutes({"database": ready.app})
        key = uuid4().hex
        await routes.add(first_ctx, RouteKind.CHANNEL_WEBHOOK, key)
        assert await routes.resolve(RouteKind.CHANNEL_WEBHOOK, key) == one.id
        # Only the database's owner changes an organisation's status.
        with pytest.raises(NotPermitted):
            await s.tenants.set_status(first_ctx, TenantStatus.SUSPENDED, "made up")
        held = await s.owner_tenants.set_status(first_ctx, TenantStatus.SUSPENDED, "made up")
        assert held.status is TenantStatus.SUSPENDED
        assert await routes.resolve(RouteKind.CHANNEL_WEBHOOK, key) is None
        assert "tenant.status_changed" in await _actions(ready, first_ctx)

    run(scenario())


def test_the_first_member_administers_and_every_change_is_audited(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        for permission in ("member.invite", "member.manage", "role.assign", "approval.decide"):
            assert await _may(ready, ctx, owner.actor.id, permission), permission
        workspace = await s.org.create_workspace(owner, "Main desk", name_ar="المكتب")
        assert (await s.org.get_workspace(ctx, workspace.id)).name == "Main desk"
        page = await s.org.list_workspaces(ctx, PageRequest())
        assert [item.id for item in page.items] == [workspace.id]
        member = await _member(s, owner, "reviewer")
        assert (await s.members.get_member(ctx, member.id)).status is MemberStatus.ACTIVE
        assert (await s.members.member_for_user(ctx, member.user_id)).id == member.id
        assert member.id in [m.id for m in (await s.members.list_members(ctx, PageRequest())).items]
        role = await s.roles.create_role(
            owner, "greeter", Bilingual("Greeter", "المرحّب"), frozenset({"draft.view"}))
        assert await s.roles.get_role(ctx, role.id) == role
        assert role in await s.roles.list_roles(ctx)
        held = await _grant(
            s, owner, member.id, role.id, scope=Scope(ScopeKind.WORKSPACE, workspace.id))
        grants = await s.roles.grants_of(ctx, Principal(PrincipalKind.MEMBER, member.id))
        assert held.id in [g.id for g in grants]
        await s.roles.revoke(owner, held.id)
        await s.members.set_member_status(owner, member.id, MemberStatus.SUSPENDED, "made up")
        assert await _actions(ready, ctx) == [
            "tenant.created", "workspace.created", "member.added", "role.granted",
            "role.created", "role.granted", "role.revoked", "member.status_changed",
        ]

    run(scenario())


def test_a_change_needs_a_member_who_holds_the_permission(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        plain = await _member(s, owner, "viewer")
        other = await _member(s, owner)
        viewer = (await s.roles.role_by_key(ctx, "viewer")).id
        before = await _actions(ready, ctx)
        user = await s.users.create_user(f"n-{uuid4().hex}@example.test", "n", Locale.EN)
        for actor in (_as(ctx, plain.id), ctx, _as(ctx, uuid4())):
            with pytest.raises(NotPermitted):
                await s.members.add_member(actor, user.id, email="n@example.test", display_name="n")
            with pytest.raises(NotPermitted):
                await _grant(s, actor, other.id, viewer)
            with pytest.raises(NotPermitted):
                await s.members.set_member_status(actor, other.id, MemberStatus.SUSPENDED, "x")
            with pytest.raises(NotPermitted):
                await s.org.create_workspace(actor, "Nope")
            with pytest.raises(NotPermitted):
                await s.roles.create_role(
                    actor, "nope", Bilingual("Nope", "لا"), frozenset({"draft.view"}))
        assert await _actions(ready, ctx) == before

    run(scenario())


def test_nobody_hands_out_a_permission_they_do_not_hold(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        granting = await s.roles.create_role(
            owner, "granter", Bilingual("Granter", "المانح"),
            frozenset({"role.assign", "role.manage", "member.manage"}))
        clerk = await _member(s, owner)
        await _grant(s, owner, clerk.id, granting.id)
        acting = _as(ctx, clerk.id)
        reviewer = (await s.roles.role_by_key(ctx, "reviewer")).id
        with pytest.raises(NotPermitted):
            await _grant(s, acting, clerk.id, reviewer)
        with pytest.raises(NotPermitted):
            await s.roles.create_role(
                acting, "sneaky", Bilingual("Sneaky", "خفي"), frozenset({"approval.decide"}))
        # Nor by waking a suspended member who holds it, nor by taking it away.
        approver = await _member(s, owner, "reviewer")
        held = (await s.roles.grants_of(ctx, Principal(PrincipalKind.MEMBER, approver.id)))[0]
        with pytest.raises(NotPermitted):
            await s.roles.revoke(acting, held.id)
        await s.members.set_member_status(owner, approver.id, MemberStatus.SUSPENDED, "x")
        with pytest.raises(NotPermitted):
            await s.members.set_member_status(acting, approver.id, MemberStatus.ACTIVE, "x")
        # A grant held for an hour cannot be turned into one held for ever.
        soon = datetime.now(timezone.utc) + timedelta(hours=1)
        temp = await _member(s, owner)
        await _grant(s, owner, temp.id, (await s.roles.role_by_key(ctx, "admin")).id,
                     expires_at=soon)
        with pytest.raises(NotPermitted):
            await _grant(s, _as(ctx, temp.id), clerk.id, reviewer)
        await _grant(s, _as(ctx, temp.id), clerk.id, reviewer, expires_at=soon)

    run(scenario())


def test_unknown_permissions_and_unwired_grants_are_refused(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        for name in ("made.up", "operator.tenants.manage"):
            with pytest.raises(PolicyRefused):
                await s.roles.create_role(
                    owner, "odd", Bilingual("Odd", "غريب"), frozenset({name}))
        assert await s.roles.role_by_key(ctx, "odd") is None
        viewer = (await s.roles.role_by_key(ctx, "viewer")).id
        member = await _member(s, owner)
        with pytest.raises(NotWired):
            await _grant(s, owner, member.id, viewer, scope=Scope(ScopeKind.ACCOUNT, uuid4()))
        with pytest.raises(PolicyRefused):
            await _grant(s, owner, member.id, viewer, scope=Scope(ScopeKind.WORKSPACE, uuid4()))

    run(scenario())


def test_the_last_administrator_stays(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        first = MemberId(owner.actor.id)
        held = (await s.roles.grants_of(ctx, Principal(PrincipalKind.MEMBER, first)))[0]
        # A second administrator whose grant runs out does not count.
        second = await _member(s, owner)
        admin = (await s.roles.role_by_key(ctx, "admin")).id
        temporary = await _grant(
            s, owner, second.id, admin,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
        for attempt in (
            s.members.set_member_status(owner, first, MemberStatus.SUSPENDED, "x"),
            s.members.set_member_status(owner, first, MemberStatus.REMOVED, "x"),
            s.roles.revoke(owner, held.id),
        ):
            with pytest.raises(PolicyRefused) as refused:
                await attempt
            assert refused.value.policy_id == "tenancy.last_administrator"
        assert await _may(ready, ctx, first, "role.assign")
        await s.roles.revoke(owner, temporary.id)
        await _grant(s, owner, second.id, admin)
        await s.members.set_member_status(owner, first, MemberStatus.REMOVED, "x")
        assert not await _may(ready, ctx, first, "role.assign")
        assert await s.roles.grants_of(ctx, Principal(PrincipalKind.MEMBER, first)) == ()

    run(scenario())


def test_two_administrators_suspending_each_other_leave_one(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        for _ in range(5):
            _, ctx, owner = await _organisation(s)
            second = await _member(s, owner, "admin")
            done = await asyncio.gather(
                s.members.set_member_status(owner, second.id, MemberStatus.SUSPENDED, "x"),
                s.members.set_member_status(
                    _as(ctx, second.id), MemberId(owner.actor.id), MemberStatus.SUSPENDED, "x"),
                return_exceptions=True,
            )
            assert len([item for item in done if isinstance(item, NotPermitted)]) == 1, done
            assert await ready.migrator.fetch_text(
                "select count(*)::text from members where status = 'active' "
                f"and tenant_id = '{ctx.tenant_id}'") == "1"

    run(scenario())


def test_a_suspended_member_holds_nothing_and_a_removed_one_returns_bare(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        member = await _member(s, owner, "reviewer")
        assert await _may(ready, ctx, member.id, "approval.decide")
        await s.members.set_member_status(owner, member.id, MemberStatus.SUSPENDED, "x")
        assert not await _may(ready, ctx, member.id, "approval.decide")
        await s.members.set_member_status(owner, member.id, MemberStatus.ACTIVE, "x")
        assert await _may(ready, ctx, member.id, "approval.decide")
        await s.members.set_member_status(owner, member.id, MemberStatus.REMOVED, "x")
        with pytest.raises(PolicyRefused):
            await s.members.set_member_status(owner, member.id, MemberStatus.ACTIVE, "x")
        back = await s.members.add_member(
            owner, member.user_id, email=member.email, display_name="lee")
        assert back.id == member.id and back.status is MemberStatus.ACTIVE
        assert not await _may(ready, ctx, member.id, "approval.decide")
        with pytest.raises(PolicyRefused):
            await s.members.add_member(
                owner, member.user_id, email=member.email, display_name="lee")

    run(scenario())


def test_an_address_is_never_logged_and_one_of_two_creations_wins(ready, caplog) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        address = f"Secret.Person-{uuid4().hex}@example.test"
        done = await asyncio.gather(
            s.users.create_user(address, "a", Locale.EN),
            s.users.create_user(address.lower(), "b", Locale.AR),
            return_exceptions=True,
        )
        errors = [item for item in done if isinstance(item, BaseException)]
        assert len(errors) == 1 and isinstance(errors[0], PolicyRefused), done
        assert "secret.person" not in str(errors[0]).lower()
        assert errors[0].__cause__ is None
        winner = next(item for item in done if not isinstance(item, BaseException))
        assert (await s.users.find_by_email(address)).id == winner.id
        assert (await s.users.get_user(winner.id)).email == winner.email
        assert await s.users.find_by_email("nobody@example.test") is None
        for bad in ("", "no-at-sign", "two words@example.test"):
            with pytest.raises(KazmaXError) as refused:
                await s.users.create_user(bad, "x", Locale.EN)
            assert not bad or bad not in str(refused.value)

    with caplog.at_level(logging.DEBUG):
        run(scenario())
    assert "secret.person" not in caplog.text.lower()


# -- an adapter is lent what it declares of the runtime --------------------------------


def _runtime(ready, **module_config):
    from kazmax.composition import RuntimeNeeds, build_runtime

    return build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=MemoryVault({}), models=None, module_config=module_config or None,
    ))


def test_an_adapter_is_lent_only_what_it_declares_before_the_first_call(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        workspace = await s.org.create_workspace(owner, "Desk")
        ctx = ctx.in_workspace(workspace.id)
        api = FakeX()
        runtime = _runtime(ready, **{"x.network": {"api": api}})
        network = runtime.registry.network("x.network")
        lent = {name: network.config[name] for name in ("store", "journal", "flows")}
        for name, calls in XNetwork.runtime_needs.items():
            public = {item for item in dir(lent[name]) if not item.startswith("_")}
            assert public == set(calls), name
        assert set(XNetwork.runtime_needs["journal"]) == {"get"}
        assert not hasattr(lent["journal"], "begin")
        assert not hasattr(lent["flows"], "create")
        # An adapter that declares nothing gets nothing new.
        other = runtime.registry.channel("channel.telegram")
        assert not {"store", "journal", "flows"} & set(other.config)
        # The first calls run with nothing patched in afterwards.
        await api.sim_seed_account(ctx, "madeup")
        begun = await network.start_connect(ctx, workspace.id, "http://127.0.0.1/back")
        account = await network.finish_connect(ctx, begun.state, "made-up-code")
        assert account.handle == "madeup"
        record = await network.reconcile(ctx, account.id, EffectId(new_id()))
        assert record.outcome is Outcome.UNKNOWN

    run(scenario())


def test_what_the_caller_configured_is_kept_and_an_unknown_need_is_refused(
    ready, monkeypatch,
) -> None:
    mine = object()
    runtime = _runtime(ready, **{"x.network": {"store": mine}})
    assert runtime.registry.network("x.network").config["store"] is mine
    for needs in ({"governor": ("permit",)}, {"journal": ("begin",)}, {"store": "get_account"}):
        monkeypatch.setattr(XNetwork, "runtime_needs", needs)
        with pytest.raises(ConfigError):
            _runtime(ready)


# -- the runtime's role, and the whole path -------------------------------------------


def test_the_runtime_role_is_prepared_by_a_public_call(ready) -> None:
    from kazmax.composition import prepare_runtime_role

    async def scenario() -> None:
        name = f"kazmax_r_{uuid4().hex[:8]}"
        for _ in range(2):  # a second call only changes the password
            await prepare_runtime_role(ready.migrator, name, "it's made up")
        assert await ready.migrator.fetch_text(
            "select rolsuper::text || rolbypassrls::text || rolcanlogin::text "
            f"from pg_roles where rolname = '{name}'") == "falsefalsetrue"
        assert await ready.migrator.fetch_text(
            f"select has_table_privilege('{name}', 'tenants', 'insert')::text "
            f"|| has_table_privilege('{name}', 'members', 'insert')::text") == "falsetrue"
        owner = await ready.migrator.fetch_text("select current_user")
        for bad, password in ((owner, "x"), ("a; drop table users", "x"), (name, "a\\b")):
            with pytest.raises(ConfigError) as refused:
                await prepare_runtime_role(ready.migrator, bad, password)
            assert refused.value.__cause__ is None
        assert await ready.migrator.fetch_text(
            f"select rolsuper::text from pg_roles where rolname = '{owner}'") == "true"

    run(scenario())


def test_a_reviewer_suspended_after_the_card_cannot_approve(ready, tmp_path, monkeypatch) -> None:
    """The printed script, with the reviewer suspended between the card and the press."""
    spec = importlib.util.spec_from_file_location(
        "first_reply_suspended", Path(__file__).resolve().parents[1] / "scripts" / "first_reply.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    name = f"kazmax_test_suspend_{uuid4().hex[:8]}"
    admin = ready.migrator.config["secrets"]
    seen: dict[str, object] = {}
    built, waited = script.build_runtime, script.until

    def build(needs):
        seen["runtime"], seen["database"] = built(needs), needs.database
        seen["api"] = needs.module_config["x.network"]["api"]
        return seen["runtime"]

    async def until(found):
        press = await waited(found)

        async def ids(session):
            return await session.fetch_all(
                "select m.tenant_id, m.id, r.key from members m join member_roles g "
                "on g.member_id = m.id join roles r on r.id = g.role_id")

        for tenant in await seen["database"].tenant_ids():
            ctx = _system(tenant)
            rows = await seen["database"].transaction(ctx, ids)
            held = {row["key"]: row["id"] for row in rows}
            await PostgresMemberStore({"database": seen["database"]}).set_member_status(
                _as(ctx, held["owner"]), held["reviewer"], MemberStatus.SUSPENDED, "made up")
            seen["ctx"] = ctx
        return press

    monkeypatch.setattr(script, "build_runtime", build)
    monkeypatch.setattr(script, "until", until)

    async def scenario() -> None:
        dsn = await admin.reveal_connection(ready.migrator.config["dsn_ref"])
        await ready.migrator.execute(f"create database {name}")
        try:
            with pytest.raises(psycopg.errors.RaiseException, match="the member is not active"):
                await script.main(make_conninfo(dsn, dbname=name), tmp_path / "master.key")

            async def account(session):
                return await session.fetch_value("select id from conv_accounts")

            ctx = seen["ctx"]
            found = await seen["database"].transaction(ctx, account)
            await asyncio.sleep(2)  # several of the worker's idle checks
            assert await seen["api"].sim_published(ctx, found) == ()
        finally:
            await seen["runtime"].stop()
            await ready.migrator.execute(f"drop database {name} with (force)")

    run(scenario())
