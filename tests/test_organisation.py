"""What an organisation uses to run itself: the services, over fakes."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.api.routes import ROUTES
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.conversations.services.accounts import AccountConnectService
from kazsocial.modules.identity.services.access import AuthzService
from kazsocial.modules.identity.services.machine import MachineAccessService
from kazsocial.modules.tenancy.ports import (
    MemberPreferences,
    Principal,
    PrincipalKind,
    Scope,
    ScopeKind,
    SettingScope,
)
from kazsocial.modules.tenancy.services.org import OrgService
from kazsocial.modules.tenancy.services.settings import SettingsService
from kazsocial.modules.tenancy.services.tenants import TenantService

TENANT = uuid4()


def ctx(kind: ActorKind = ActorKind.MEMBER, who=None) -> Context:
    return Context(tenant_id=TENANT, actor=Actor(kind, who or uuid4()), trace_id="test")


class Recorder:
    """Records every call; answers what was set for the method."""

    def __init__(self, **answers) -> None:
        self.calls: list[tuple] = []
        self.answers = answers

    def __getattr__(self, name):
        async def call(_ctx, *args, **kwargs):
            self.calls.append((name, args, kwargs))
            answer = self.answers.get(name)
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call

    def names(self) -> list[str]:
        return [name for name, _, _ in self.calls]


def tenants(**parts) -> TenantService:
    given = {key: Recorder() for key in ("tenants", "orgs", "members", "roles", "settings", "flags")}
    given.update(parts)
    return TenantService(**given)


def test_a_workspace_is_archived_restored_and_deleted_by_name() -> None:
    orgs = Recorder()
    service, where = OrgService(orgs, Recorder()), uuid4()
    asyncio.run(service.archive_workspace(ctx(), where))
    asyncio.run(service.restore_workspace(ctx(), where))
    asyncio.run(service.delete_workspace(ctx(), where, "Desk"))
    assert orgs.calls == [
        ("set_archived", (where, True), {}),
        ("set_archived", (where, False), {}),
        ("delete_workspace", (where, "Desk"), {}),
    ]


def test_purge_needs_the_system_and_removes_secrets_and_files_first() -> None:
    refs = [type("Meta", (), {"ref": object()})()]
    store, secrets, objects = Recorder(), Recorder(list_secrets=refs), Recorder()
    service = tenants(tenants=store, secrets=secrets, objects=objects)
    with pytest.raises(NotPermitted):
        asyncio.run(service.purge_due(ctx()))
    assert store.calls == []
    asyncio.run(service.purge_due(ctx(ActorKind.SYSTEM)))
    assert store.names() == ["begin_purge", "purge"]
    assert secrets.names() == ["list_secrets", "delete"]
    assert objects.calls == [("delete_prefix", ("",), {})]


def test_a_legal_hold_stops_the_purge_before_anything_is_removed() -> None:
    held = PolicyRefused("held", policy_id="tenancy.legal_hold")
    secrets, objects = Recorder(list_secrets=[]), Recorder()
    service = tenants(tenants=Recorder(begin_purge=held), secrets=secrets, objects=objects)
    with pytest.raises(PolicyRefused):
        asyncio.run(service.purge_due(ctx(ActorKind.SYSTEM)))
    assert secrets.calls == [] and objects.calls == []


def test_purge_without_a_vault_does_not_begin() -> None:
    store = Recorder()
    with pytest.raises(ConfigError):
        asyncio.run(tenants(tenants=store).purge_due(ctx(ActorKind.SYSTEM)))
    assert store.calls == []


def test_deletion_waits_thirty_days_and_suspension_needs_a_reason() -> None:
    store = Recorder()
    service = tenants(tenants=store)
    asyncio.run(service.schedule_deletion(ctx()))
    due = store.calls[0][1][0]
    assert due - datetime.now(timezone.utc) >= timedelta(days=30)
    with pytest.raises(ConfigError):
        asyncio.run(service.suspend(ctx(), "  "))


def test_a_setting_goes_through_the_profile_checks_one_at_a_time() -> None:
    changer, store = Recorder(), Recorder()
    service, where = SettingsService(store, Recorder(), changer=changer), uuid4()
    asyncio.run(service.update_tenant_settings(ctx(), {"a.b": 1}))
    asyncio.run(service.update_workspace_settings(ctx(), where, {"a.b": 2}))
    assert changer.calls == [("change", ("a.b", 1), {}), ("change", ("a.b", 2), {"workspace_id": where})]
    with pytest.raises(ConfigError):
        asyncio.run(service.update_tenant_settings(ctx(), {"a.b": 1, "c.d": 2}))
    assert store.calls == []
    asyncio.run(service.workspace_settings(ctx(), where))
    assert store.calls == [("get_settings", (SettingScope.WORKSPACE, where), {})]


def test_preferences_are_the_members_own() -> None:
    me = uuid4()
    store = Recorder(get_preferences=MemberPreferences())
    service = SettingsService(store, Recorder())
    with pytest.raises(NotPermitted):
        asyncio.run(service.update_preferences(ctx(who=me), uuid4(), {"locale": "ar"}))
    with pytest.raises(ConfigError):
        asyncio.run(service.update_preferences(ctx(who=me), me, {"theme": "dark"}))
    with pytest.raises(ConfigError):
        asyncio.run(service.update_preferences(ctx(who=me), me, {"time_zone": "Nowhere/None"}))
    assert store.calls == []
    saved = asyncio.run(service.update_preferences(ctx(who=me), me, {"locale": "ar"}))
    assert str(saved.locale) == "ar" and store.names() == ["get_preferences", "set_preferences"]


def test_someone_elses_rights_need_role_view() -> None:
    roles = Recorder(may=False)
    service = AuthzService(roles, Recorder(), Recorder())
    other = Principal(PrincipalKind.MEMBER, uuid4())
    with pytest.raises(NotPermitted):
        asyncio.run(service.explain(ctx(), other, "tenant.view", Scope(ScopeKind.TENANT)))
    assert roles.names() == ["may"]


def test_require_refuses_what_the_database_does_not_allow() -> None:
    service = AuthzService(Recorder(may=False), Recorder(), Recorder())
    with pytest.raises(NotPermitted):
        asyncio.run(service.require(ctx(), "tenant.delete", Scope(ScopeKind.TENANT)))


def test_a_key_has_an_end_date_and_an_owner() -> None:
    store = Recorder()
    service = MachineAccessService(store, Recorder())
    later = datetime.now(timezone.utc) + timedelta(days=1)
    with pytest.raises(ConfigError):
        asyncio.run(service.create_personal_key(ctx(), "k", frozenset({"tenant.view"})))
    with pytest.raises(ConfigError):
        asyncio.run(service.create_api_key(ctx(), "k", frozenset({"tenant.view"}), expires_at=later))
    assert store.calls == []


def test_a_member_lists_only_what_they_may_see() -> None:
    orgs, store, me = Recorder(), Recorder(), uuid4()
    workspaces = OrgService(orgs, Recorder())
    accounts = AccountConnectService(Recorder(), store, Recorder())
    asyncio.run(workspaces.list_workspaces(ctx(who=me), PageRequest()))
    asyncio.run(accounts.list_accounts(ctx(who=me)))
    assert orgs.calls[0][2]["viewer"] == me and store.calls[0][1] == (None, None, me)
    asyncio.run(workspaces.list_workspaces(ctx(ActorKind.SYSTEM), PageRequest()))
    assert orgs.calls[1][2]["viewer"] is None
    for call in (
        workspaces.list_workspaces(ctx(ActorKind.API_KEY), PageRequest()),
        accounts.list_accounts(ctx(ActorKind.API_KEY)),
    ):
        with pytest.raises(NotPermitted):
            asyncio.run(call)


def test_the_screens_have_their_routes() -> None:
    found = {(r.method.value, r.path): r.permission for r in ROUTES}
    assert found["GET", "/v1/network-accounts"] == "network_account.view"
    assert found["POST", "/v1/networks/{network_id}/accounts/keys"] == "network_account.connect"
    assert found["GET", "/v1/workspaces/{workspace_id}/contents"] == "workspace.delete"
    assert found["PATCH", "/v1/api-keys/{id}"] == "api_key.manage"
