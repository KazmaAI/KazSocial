"""Setting an organisation up through public calls. Real Postgres, both database roles."""

from __future__ import annotations

import itertools
import asyncio
import importlib.util
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import (
    ConfigError, KazSocialError, KillSwitchEngaged, NotPermitted, NotWired, PolicyRefused,
)
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import MemberId, new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazsocial.modules.effects.ports import EffectId, EffectIntent
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.networks.x.adapters.network import XNetwork
from kazsocial.modules.networks.x.adapters.simulator import FakeX, _box
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.storage.ports import RouteKind
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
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
from conftest import CheckedDrafts
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_start import MemoryVault, run

#: This file's own range of simulator ids: no two of its simulators share one.
_SIMULATOR_IDS = itertools.count(11_000_000, 10_000)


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
        database = ready.app
        switches = PostgresKillSwitch(app)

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
    admin = _as(ctx, first.id)

    async def held(session):
        return await session.fetch_value(
            "select id from kill_switches where tenant_id = %s and scope = 'tenant'", (tenant.id,))

    # A new organisation starts held. Its first member starts it.
    await s.switches.release(admin, await s.database.transaction(admin, held), "Start")
    return tenant, ctx, admin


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
            "select kazsocial_member_may(%s, %s, %s)", (ctx.tenant_id, member_id, permission))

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
            with pytest.raises(KazSocialError) as refused:
                await s.users.create_user(bad, "x", Locale.EN)
            assert not bad or bad not in str(refused.value)

    with caplog.at_level(logging.DEBUG):
        run(scenario())
    assert "secret.person" not in caplog.text.lower()


# -- an adapter is lent what it declares of the runtime --------------------------------


def _runtime(ready, **module_config):
    from kazsocial.composition import RuntimeNeeds, build_runtime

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
        # One organisation holds a platform account: no two simulators of this
        # module may hand out the same ids.
        _box(api)["n"] = next(_SIMULATOR_IDS)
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
    from kazsocial.composition import prepare_runtime_role

    async def scenario() -> None:
        name = f"kazsocial_r_{uuid4().hex[:8]}"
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


# -- a suspended organisation stops acting --------------------------------------------


async def _suspend(s, ctx: Context, status=TenantStatus.SUSPENDED) -> None:
    await s.owner_tenants.set_status(ctx, status, "made up")


async def _world(ready, tmp_path, *, during_generation=None):
    """The printed script's world on the module's database, driven by hand.

    The worker is not started: each test runs its passes itself.
    """
    from kazsocial.composition import RuntimeNeeds, build_runtime
    from kazsocial.modules.models.adapters.ollama import OllamaProvider
    from kazsocial.modules.networks.x.ports import XPostRef
    from kazsocial.modules.networks.x.services.mentions import XMentionService
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
    from kazsocial.modules.security.adapters.http import PinnedHttpClient
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import SecretValue

    spec = importlib.util.spec_from_file_location(
        "first_reply_world", Path(__file__).resolve().parents[1] / "scripts" / "first_reply.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    script.Stand.cards = []
    server = script.ThreadingHTTPServer(("127.0.0.1", 0), script.Stand)
    script.threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    s = _stores(ready)
    tenant, ctx, owner = await _organisation(s)
    profiles = load_registered(ready.started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, ready.started.modules, ready.started.registries,
        str(tenant.id), written.append,
    )
    await ready.migrator.execute(written[0])
    workspace = await s.org.create_workspace(owner, "Main")
    ctx = ctx.in_workspace(workspace.id)
    reviewer = await _member(s, owner, "reviewer")

    key_file = tmp_path / "master.key"
    key_file.write_bytes(bytes(range(32)))
    vault = BuiltinVault({"database": ready.app, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(script.BOT_TOKEN), purpose="channel")
    hook = await vault.put(
        ctx, "chat-webhook", SecretValue(script.HOOK_SECRET), purpose="channel")
    http = PinnedHttpClient()
    api = FakeX()
    # One organisation holds a platform account: no two simulators of this
    # module may hand out the same ids.
    _box(api)["n"] = next(_SIMULATOR_IDS)
    model = OllamaProvider({"base_url": stand, "model": "local", "http": http})
    generations: list[int] = []
    chat = model.complete

    async def complete(*args, **kwargs):
        generations.append(1)
        answer = await chat(*args, **kwargs)
        if during_generation is not None and len(generations) == 1:
            await during_generation(s, ctx)
        return answer

    model.complete = complete
    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=vault, http=http, allow_private=True, models=model,
        module_config={"channel.telegram": {"base_url": stand}, "x.network": {"api": api}},
    ))
    runtime.flow._drafting = CheckedDrafts(runtime.flow._drafting)
    network = runtime.registry.network("x.network")
    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, reviewer.id)
    number = int(uuid4().int % 10**8) + 1
    person = {"id": number, "is_bot": False, "first_name": "lee"}
    room = {"id": number, "type": "private"}
    assert await desk.receive(ctx, *script.chat_update(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": person, "text": f"/link {code}",
    }))
    handle = f"made{uuid4().hex[:8]}"
    await api.sim_seed_account(ctx, handle)
    begun = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, begun.state, "made-up-code")
    may = replace(ctx, permissions=frozenset({"behaviour.manage"}))
    await runtime.flow.create(may, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
    ))
    post = await api.sim_inject_post(ctx, "sam", "A made-up post.")
    await api.sim_inject_mention(
        ctx, account.id, "nina", f"Please help, @{handle}.",
        in_reply_to=XPostRef(str(post.id)))
    mentions = XMentionService(api, None, None, None, None, None, None, runtime.store)
    await mentions.poll(ctx, account.id)

    class World:
        pass

    world = World()
    world.s, world.ctx, world.owner, world.reviewer = s, ctx, owner, reviewer
    world.runtime, world.api, world.account, world.desk = runtime, api, account, desk
    world.generations, world.server, world.script = generations, server, script

    def buttons() -> list[str]:
        return [
            button["callback_data"]
            for card in script.Stand.cards if "reply_markup" in card
            for row in card["reply_markup"]["inline_keyboard"]
            for button in row if button["callback_data"].startswith("approve:")
        ]

    async def turn(times: int = 3) -> None:
        for _ in range(times):
            runtime.worker.wake(ctx, account.id)
            await runtime.worker.pass_once()

    async def press() -> bool:
        return await desk.receive(ctx, *script.chat_update(2, callback_query={
            "id": "made-up-press", "from": person, "data": buttons()[0],
            "message": {"message_id": 2, "chat": room, "date": 0},
        }))

    async def published():
        return await api.sim_published(ctx, account.id)

    async def request_status() -> str:
        return await ready.migrator.fetch_text(
            "select string_agg(status, ',' order by status) from approval_requests "
            f"where tenant_id = '{ctx.tenant_id}'")

    world.buttons, world.turn, world.press = buttons, turn, press
    world.published, world.request_status = published, request_status
    return world


def test_a_suspended_organisation_is_not_served_and_loses_nothing(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await _suspend(world.s, world.ctx)
            await world.turn()
            # Nothing drafted, no card, nothing sent, and the work is still stored.
            assert (world.generations, world.buttons()) == ([], [])
            assert await world.runtime.host.drain(world.ctx, world.account.id) == 0
            assert not await world.runtime.host.account_open(world.ctx, world.account.id)
            assert await world.runtime.host.poll(world.ctx, world.account.id) == 0
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            await world.turn()
            assert world.buttons()
        finally:
            world.server.shutdown()

    run(scenario())


def test_a_suspension_during_generation_stops_the_send(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path, during_generation=_suspend)
        try:
            await world.turn()
            assert world.generations == [1]
            assert world.buttons() == []
            assert await world.published() == ()
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            await world.turn()
            assert world.buttons()
            assert await world.press()
            await world.turn()
            assert len(await world.published()) == 1
        finally:
            world.server.shutdown()

    run(scenario())


def test_an_approved_reply_waits_for_the_organisation_to_resume(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            assert await world.press()
            await _suspend(world.s, world.ctx)
            await world.turn()
            assert await world.published() == ()
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            await world.turn()
            assert len(await world.published()) == 1
        finally:
            world.server.shutdown()

    run(scenario())


def test_a_suspension_after_the_permit_stops_the_approved_send(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            assert await world.press()
            governor = world.runtime.governor
            claimed = governor.permit

            async def permit(ctx, decision_id):
                found = await claimed(ctx, decision_id)
                await _suspend(world.s, world.ctx)
                return found

            governor.permit = permit
            await world.turn(1)
            governor.permit = claimed
            assert await world.published() == ()
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            # The completion's lease ends by the database's clock.
            await ready.migrator.execute(
                "update domain_events set next_attempt_at = now() - interval '1 second' "
                f"where tenant_id = '{world.ctx.tenant_id}' and status = 'pending'")
            await world.turn()
            assert len(await world.published()) == 1
        finally:
            world.server.shutdown()

    run(scenario())


def test_a_suspended_organisation_accepts_no_press_and_no_change(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            assert world.buttons()
            await _suspend(world.s, world.ctx)
            assert not await world.press()
            assert await world.request_status() == "pending"
            assert not await _may(ready, world.ctx, world.owner.actor.id, "member.invite")
            with pytest.raises(NotPermitted):
                await world.s.org.create_workspace(world.owner, "Late")
            with pytest.raises(PolicyRefused):
                await world.desk.issue_code(world.ctx, world.reviewer.id)
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            assert await world.press()
            await world.turn()
            assert len(await world.published()) == 1
        finally:
            world.server.shutdown()

    run(scenario())


def test_an_approval_that_expired_while_suspended_stays_expired(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            assert world.buttons()
            await _suspend(world.s, world.ctx)
            await ready.migrator.execute(
                "update approval_requests set expires_at = now() - interval '1 second' "
                f"where tenant_id = '{world.ctx.tenant_id}'")
            await world.turn()
            assert await world.request_status() == "pending"  # not even marked yet
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            await world.turn()
            # The request is closed first, so the card is no longer open.
            # The press is taken and the presser is told it was not counted.
            assert await world.press()
            assert any(
                "this card is not open for you" in str(sent.get("text", ""))
                for sent in world.script.Stand.cards if "callback_query_id" in sent
            )
            await world.turn()
            assert await world.request_status() == "expired"
            assert await world.published() == ()
        finally:
            world.server.shutdown()

    run(scenario())


def test_a_suspension_just_before_the_platform_is_called_stops_the_send(ready, tmp_path) -> None:
    """The last gate is inside the send: the journal row is already claimed."""

    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            assert await world.press()
            store = world.runtime.store
            written = store.record_publication

            async def record_publication(ctx, publication):
                await written(ctx, publication)
                await _suspend(world.s, world.ctx)

            store.record_publication = record_publication
            await world.turn(1)
            store.record_publication = written
            assert await world.published() == ()
            await _suspend(world.s, world.ctx, TenantStatus.ACTIVE)
            await ready.migrator.execute(
                "update domain_events set next_attempt_at = null "
                f"where tenant_id = '{world.ctx.tenant_id}' and status = 'pending'")
            await world.turn()
            assert len(await world.published()) == 1
        finally:
            world.server.shutdown()

    run(scenario())


def test_a_member_cannot_start_a_reply_for_a_suspended_organisation(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            await world.turn()
            found = await ready.migrator.fetch_text(
                "select interaction_id::text || ' ' || draft_id::text from flow_runs "
                f"where tenant_id = '{world.ctx.tenant_id}'")
            interaction_id, draft_id = (UUID(part) for part in found.split())
            await _suspend(world.s, world.ctx)
            before = await _count(ready, "governor_decisions", world.ctx)
            assert await world.runtime.flow._resume_completed(world.ctx) == 0
            with pytest.raises(KillSwitchEngaged):
                await world.runtime.flow.reply_now(world.owner, interaction_id, draft_id)
            assert await _count(ready, "governor_decisions", world.ctx) == before
        finally:
            world.server.shutdown()

    run(scenario())


def test_an_unread_status_is_neither_active_nor_suspended(ready, tmp_path) -> None:
    from kazsocial.modules.storage.ports import CouldNotTell, tenant_active

    class Silent:
        async def transaction(self, ctx, work):
            raise OSError("made up")

    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            with pytest.raises(CouldNotTell):
                await tenant_active(Silent(), world.ctx)
            effects = world.runtime.effects
            gate = effects._kill_switches
            gate._database = Silent()
            with pytest.raises(KillSwitchEngaged) as stopped:
                await effects.perform(
                    world.ctx, EffectIntent(
                        kind="channel.card", target=str(world.account.id),
                        idempotency_key=uuid4().hex, request_digest="d", summary="made up",
                    ), None, autonomous=True,
                )
            assert stopped.value.scope == "unknown"
        finally:
            world.server.shutdown()

    run(scenario())


def test_cleaning_and_asking_go_on_while_suspended(ready, tmp_path) -> None:
    async def scenario() -> None:
        world = await _world(ready, tmp_path)
        try:
            worker = world.runtime.worker
            cleared: list[str] = []
            asked: list[str] = []

            async def maintenance(ctx):
                cleared.append(str(ctx.tenant_id))

            async def reconcile_due(ctx):
                asked.append(str(ctx.tenant_id))
                return 0

            worker._maintenance = maintenance
            world.runtime.host.reconcile_due = reconcile_due
            await _suspend(world.s, world.ctx)
            await world.turn(1)
            await worker.reconciled()
            await asyncio.sleep(0.1)
            assert str(world.ctx.tenant_id) in cleared
            assert str(world.ctx.tenant_id) in asked
        finally:
            world.server.shutdown()

    run(scenario())


# -- what the runtime's role can reach without an organisation -------------------------


class _Connection:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    async def reveal_connection(self, ref: str) -> str:
        return self.dsn


async def _prepared(ready):
    """A role made by the public call, and the database as that role."""
    from kazsocial.composition import prepare_runtime_role

    name = f"kazsocial_n_{uuid4().hex[:8]}"
    await prepare_runtime_role(ready.migrator, name, "made-up-password")
    admin = await ready.migrator.config["secrets"].reveal_connection(
        ready.migrator.config["dsn_ref"])
    dsn = make_conninfo(admin, user=name, password="made-up-password")
    return name, PostgresDatabase({"dsn_ref": "secret://role", "secrets": _Connection(dsn)})


def test_the_runtime_role_reads_no_address_and_identity_still_works(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        tenant, ctx, owner = await _organisation(s)
        _, database = await _prepared(ready)

        async def listing(session):
            return await session.fetch_all("select email from users")

        with pytest.raises(Exception, match="permission denied"):
            await database.transaction(ctx, listing)
        users = PostgresUserStore({"database": database})
        email = f"n-{uuid4().hex[:12]}@Example.test"
        made = await users.create_user(email, "lee", Locale.EN)
        assert (await users.find_by_email(email.upper())).id == made.id
        assert (await users.get_user(made.id)).email == email
        member = await PostgresMemberStore({"database": database}).add_member(
            owner, made.id, email=email, display_name="lee")
        assert member.user_id == made.id

    run(scenario())


def test_the_runtime_role_writes_no_table_without_an_organisation(ready) -> None:
    """Every such table is shared by all: the rules, the floors, the migrations."""

    async def scenario() -> None:
        name, _ = await _prepared(ready)
        tables = (
            "select c.oid from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'public' and c.relkind in ('r', 'p') and not exists ("
            "select 1 from pg_attribute a where a.attrelid = c.oid "
            "and a.attname = 'tenant_id' and not a.attisdropped)"
        )
        written = await ready.migrator.fetch_text(
            "select coalesce(string_agg(t.oid::regclass::text, ',' order by 1), '') "
            f"from ({tables}) t where has_table_privilege('{name}', t.oid, 'insert') "
            f"or has_table_privilege('{name}', t.oid, 'update') "
            f"or has_table_privilege('{name}', t.oid, 'delete')")
        assert written == ""
        unread = await ready.migrator.fetch_text(
            "select coalesce(string_agg(t.oid::regclass::text, ','), '') "
            f"from ({tables}) t where not has_table_privilege('{name}', t.oid, 'select')")
        assert sorted(unread.split(",")) == [
            "user_credentials", "user_identities", "user_sessions", "users"]

    run(scenario())


def test_a_temporary_table_does_not_answer_for_the_real_one(ready) -> None:
    """A function that runs as the owner must not read what its caller made up."""

    async def scenario() -> None:
        _, database = await _prepared(ready)
        ctx = _system(uuid4())

        async def work(session):
            await session.execute("create temp table tenants (id uuid, status text)")
            await session.execute(
                "create temp table users (id uuid, email text, display_name text, locale text, "
                "status text, email_verified_at timestamptz, created_at timestamptz, "
                "email_folded text)")
            await session.execute(
                "insert into pg_temp.tenants values (%s, 'active')", (ctx.tenant_id,))
            await session.execute(
                "insert into pg_temp.users (id, email_folded) values (%s, 'x')", (uuid4(),))
            active = await session.fetch_value(
                "select kazsocial_tenant_active(%s)", (ctx.tenant_id,))
            found = await session.fetch_value(
                "select count(*) from kazsocial_find_user(null, 'x')")
            await session.execute("drop table pg_temp.tenants")
            await session.execute("drop table pg_temp.users")
            return active, found

        assert await database.transaction(ctx, work) == (False, 0)

    run(scenario())


def test_a_reviewer_suspended_after_the_card_cannot_approve(ready, tmp_path, monkeypatch) -> None:
    """The printed script, with the reviewer suspended between the card and the press."""
    spec = importlib.util.spec_from_file_location(
        "first_reply_suspended", Path(__file__).resolve().parents[1] / "scripts" / "first_reply.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    name = f"kazsocial_test_suspend_{uuid4().hex[:8]}"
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

        # tenant_ids also lists the platform tenant, which has no members.
        # Suspend the reviewer only in the organisation that has both roles.
        suspended = False
        for tenant in await seen["database"].tenant_ids():
            ctx = _system(tenant)
            rows = await seen["database"].transaction(ctx, ids)
            held = {row["key"]: row["id"] for row in rows}
            if "owner" not in held or "reviewer" not in held:
                continue
            await PostgresMemberStore({"database": seen["database"]}).set_member_status(
                _as(ctx, held["owner"]), held["reviewer"], MemberStatus.SUSPENDED, "made up")
            seen["ctx"] = ctx
            suspended = True
        assert suspended
        return press

    monkeypatch.setattr(script, "build_runtime", build)
    monkeypatch.setattr(script, "until", until)

    async def scenario() -> None:
        dsn = await admin.reveal_connection(ready.migrator.config["dsn_ref"])
        await ready.migrator.execute(f"create database {name}")
        try:
            # The script's press is taken and counts for nothing: it waits for a
            # reply that never leaves, and fails on its own "one reply" check.
            with pytest.raises(AssertionError, match=r"^\(\)$"):
                await script.main(make_conninfo(dsn, dbname=name), tmp_path / "master.key")
            assert any(
                "your membership is not active" in str(sent.get("text", ""))
                for sent in script.Stand.cards if "callback_query_id" in sent
            )
        finally:
            await seen["runtime"].stop()
            await ready.migrator.execute(f"drop database {name} with (force)")

    run(scenario())
