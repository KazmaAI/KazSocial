"""Handlers of the organisation itself: profile, workspaces, roles, settings,
preferences and keys."""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.api import common
from kazsocial.api.decode import build
from kazsocial.api.handlers import _need, _reads, route
from kazsocial.api.http import ApiError, reply
from kazsocial.api.library import _ask
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.identity.ports import MfaPolicy
from kazsocial.modules.tenancy.ports import Principal, PrincipalKind, Scope, ScopeKind

_EVERYWHERE = Scope(ScopeKind.TENANT)


def _me(r) -> Principal:
    return Principal(PrincipalKind.MEMBER, r.ctx.actor.id)


def _when(r, name: str) -> datetime | None:
    value = r.text(name, 40, required=False)
    if not value:
        return None
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        raise ApiError(400, f"field.{name}") from None
    if found.tzinfo is None:
        raise ApiError(400, f"field.{name}")
    return found


# --- the organisation's profile ----------------------------------------------


async def _tenant(deps, r):
    return await _ask(deps, r, "tenant.view", "tenant_store", "get_tenant")


@route("GET", "tenant")
async def tenant(deps, r):
    return common.shown(await _tenant(deps, r))


async def _tenant_version(deps, r) -> str:
    return common.tag(await _tenant(deps, r))


@route("PATCH", "tenant", version=_tenant_version)
async def change_tenant(deps, r):
    return reply(await _need(deps, r, "tenants").update_profile(r.ctx, r.json()))


@route("POST", "tenant/schedule-deletion")
async def schedule_deletion(deps, r):
    return reply(await _need(deps, r, "tenants").schedule_deletion(r.ctx))


@route("POST", "tenant/cancel-deletion")
async def cancel_deletion(deps, r):
    return reply(await _need(deps, r, "tenants").cancel_deletion(r.ctx))


@route("POST", "tenant/transfer-ownership")
async def transfer_ownership(deps, r):
    await _need(deps, r, "tenants").transfer_ownership(r.ctx, r.uuid_field("member_id"))
    return reply()


# --- workspaces --------------------------------------------------------------


@route("GET", "workspaces")
async def workspaces(deps, r):
    service = _need(deps, r, "org")
    archived = r.query.get("archived") == "true"
    return reply(await service.list_workspaces(r.ctx, r.page(), archived))


@route("GET", "workspaces/{id}")
async def workspace(deps, r):
    found = await _ask(deps, r, "workspace.view", "org_store", "get_workspace", r.id())
    if deps.org is None:
        return reply(found)
    return common.dated(found, await deps.org.workspace_version(r.ctx, r.id()))


@route("POST", "workspaces")
async def add_workspace(deps, r):
    service = _need(deps, r, "org")
    found = await service.create_workspace(
        r.ctx, r.text("name", 200), r.uuid_field("org_unit_id", required=False),
        r.text("name_ar", 200, required=False))
    return reply(found, 201)


@route("POST", "workspaces/{id}/archive")
async def archive_workspace(deps, r):
    return reply(await _need(deps, r, "org").archive_workspace(r.ctx, r.id()))


@route("POST", "workspaces/{id}/restore")
async def restore_workspace(deps, r):
    return reply(await _need(deps, r, "org").restore_workspace(r.ctx, r.id()))


@route("DELETE", "workspaces/{id}")
async def delete_workspace(deps, r):
    """``name`` is the workspace's own name, typed again."""
    await _need(deps, r, "org").delete_workspace(r.ctx, r.id(), r.text("name", 200))
    return reply()


def _policies(deps, r):
    return _need(deps, r, "sign_in").policies


async def _mfa(deps, r) -> dict:
    found = await _policies(deps, r).get_policies(r.ctx)
    return {"required": found.mfa.required}


@route("GET", "security/mfa-policy")
async def second_step(deps, r):
    return common.shown(await _mfa(deps, r))


async def _mfa_version(deps, r) -> str:
    return common.tag(await _mfa(deps, r))


@route("PATCH", "security/mfa-policy", version=_mfa_version)
async def require_second_step(deps, r):
    """For sessions already open too: from the next request."""
    required = r.json().get("required")
    if not isinstance(required, bool):
        raise ApiError(400, "field.invalid")
    await _policies(deps, r).set_mfa_policy(r.ctx, MfaPolicy(required=required))
    return reply()


# --- settings and one's own preferences --------------------------------------


async def _settings(deps, r):
    return await _need(deps, r, "settings").tenant_settings(r.ctx)


async def _workspace_settings(deps, r):
    return await _need(deps, r, "settings").workspace_settings(r.ctx, r.id("workspace_id"))


async def _preferences(deps, r):
    return await _need(deps, r, "settings").preferences(r.ctx, r.ctx.actor.id)


async def _notices(deps, r):
    return await _need(deps, r, "settings").notices(r.ctx)


def _versioned(path: str, read, method: str = "PATCH"):
    """GET *path* with its version, and the decorator of the change that needs it."""

    async def shown(deps, r):
        return common.shown(await read(deps, r))

    async def version(deps, r) -> str:
        return common.tag(await read(deps, r))

    route("GET", path)(shown)
    return route(method, path, version=version)


@_versioned("settings", _settings)
async def change_settings(deps, r):
    await _need(deps, r, "settings").update_tenant_settings(r.ctx, r.json())
    return reply()


@_versioned("workspaces/{workspace_id}/settings", _workspace_settings)
async def change_workspace_settings(deps, r):
    service = _need(deps, r, "settings")
    await service.update_workspace_settings(r.ctx, r.id("workspace_id"), r.json())
    return reply()


@_versioned("me/preferences", _preferences)
async def change_preferences(deps, r):
    service = _need(deps, r, "settings")
    return reply(await service.update_preferences(r.ctx, r.ctx.actor.id, r.json()))


@_versioned("me/notification-preferences", _notices, "PUT")
async def change_notices(deps, r):
    service = _need(deps, r, "settings")
    return reply(await service.update_notices(r.ctx, frozenset(r.texts("muted_events"))))


# --- roles -------------------------------------------------------------------


async def _roles(deps, r):
    return await _ask(deps, r, "role.view", "role_store", "list_roles")


@route("GET", "me/permissions")
async def my_permissions(deps, r):
    service = _need(deps, r, "access")
    found = await service.effective_permissions(r.ctx, _me(r), _EVERYWHERE)
    return reply({"items": sorted(found), "next_cursor": None})


async def _dated_role(deps, r, record, role_id):
    """With the version a change of the role names."""
    if deps.access is None:
        return common.shown(record)
    return common.dated(record, await deps.access.role_version(r.ctx, role_id))


@route("GET", "roles")
async def roles(deps, r):
    return common.paged(r, await _roles(deps, r))


@route("GET", "roles/{id}")
async def role(deps, r):
    return await _dated_role(deps, r, common.one(await _roles(deps, r), r.id()), r.id())


@route("GET", "roles/{role_id}/permissions")
async def role_permissions(deps, r):
    found = common.one(await _roles(deps, r), r.id("role_id"))
    listed = {"items": sorted(found.permissions), "next_cursor": None}
    return await _dated_role(deps, r, listed, r.id("role_id"))


@route("POST", "roles")
async def add_role(deps, r):
    service = _need(deps, r, "access")
    title = Bilingual(r.text("title_en", 100), r.text("title_ar", 100))
    found = await service.create_custom_role(
        r.ctx, r.text("key", 60), title, frozenset(r.texts("permissions", 500)))
    return reply(found, 201)


async def _grants(deps, r):
    store = _need(deps, r, "role_store")
    member = Principal(PrincipalKind.MEMBER, r.id("member_id"))
    return await _reads(deps, r).of(r.ctx, "role.view", store.grants_of, member)


@route("GET", "members/{member_id}/roles")
async def member_roles(deps, r):
    return common.paged(r, await _grants(deps, r))


@route("POST", "members/{member_id}/roles")
async def grant(deps, r):
    """For the whole organisation, or for one workspace when it is named."""
    service = _need(deps, r, "access")
    workspace = r.uuid_field("workspace_id", required=False)
    scope = Scope(ScopeKind.WORKSPACE, workspace) if workspace else _EVERYWHERE
    found = await service.grant_role(
        r.ctx, Principal(PrincipalKind.MEMBER, r.id("member_id")), r.uuid_field("role_id"), scope,
        expires_at=_when(r, "expires_at"))
    return reply(found, 201)


@route("DELETE", "members/{member_id}/roles/{id}")
async def revoke(deps, r):
    service = _need(deps, r, "access")
    # The grant must be this member's: the address names both.
    held = await _ask(
        deps, r, "role.assign", "role_store", "grants_of",
        Principal(PrincipalKind.MEMBER, r.id("member_id")))
    common.one(held, r.id())
    await service.revoke_role(r.ctx, r.id())
    return reply()


# --- API keys ----------------------------------------------------------------


async def _keys(deps, r, *, own: bool):
    """Every key the caller may see; with *own*, only theirs."""
    service = _need(deps, r, "machine_access")
    found, cursor = [], None
    while True:
        page = await service.list_api_keys(r.ctx, PageRequest(limit=200, cursor=cursor))
        found += [k for k in page.items if not own or k.member_id == r.ctx.actor.id]
        cursor = page.next_cursor
        if not cursor:
            return found


def _new_key(made):
    """The key itself, this once."""
    key, secret = made
    return reply({"key": key, "secret": secret}, 201, secret=True)


def _key_fields(r):
    return r.text("name", 100), frozenset(r.texts("scopes", 200)), _when(r, "expires_at")


def _versioned_key(key) -> dict:
    """With the version a change names in ``If-Match``."""
    found = {name: getattr(key, name) for name in key.__dataclass_fields__}
    return {**found, "version": common.tag(key).strip('"')}


@route("GET", "api-keys")
async def api_keys(deps, r):
    page = await _need(deps, r, "machine_access").list_api_keys(r.ctx, r.page())
    return reply({"items": [_versioned_key(k) for k in page.items], "next_cursor": page.next_cursor})


@route("GET", "api-keys/{id}")
async def api_key(deps, r):
    return common.shown(common.one(await _keys(deps, r, own=False), r.id()))


@route("POST", "api-keys")
async def add_key(deps, r):
    service = _need(deps, r, "machine_access")
    name, scopes, expires = _key_fields(r)
    return _new_key(await service.create_api_key(
        r.ctx, name, scopes, r.uuid_field("workspace_id", required=False), expires_at=expires))


@route("POST", "api-keys/{id}/rotate")
async def rotate_key(deps, r):
    service = _need(deps, r, "machine_access")
    hours = r.json().get("overlap_hours", 0)
    if type(hours) is not int or not 0 <= hours <= 168:
        raise ApiError(400, "field.overlap_hours")
    return _new_key(await service.rotate_api_key(r.ctx, r.id(), timedelta(hours=hours)))


@route("DELETE", "api-keys/{id}")
async def revoke_key(deps, r):
    await _need(deps, r, "machine_access").revoke_api_key(r.ctx, r.id())
    return reply()


@route("GET", "me/api-keys")
async def my_keys(deps, r):
    return common.paged(r, [_versioned_key(k) for k in await _keys(deps, r, own=True)])


@route("POST", "me/api-keys")
async def add_my_key(deps, r):
    service = _need(deps, r, "machine_access")
    name, scopes, expires = _key_fields(r)
    return _new_key(await service.create_personal_key(r.ctx, name, scopes, expires))


@route("DELETE", "me/api-keys/{id}")
async def revoke_my_key(deps, r):
    service = _need(deps, r, "machine_access")
    common.one(await _keys(deps, r, own=True), r.id())
    await service.revoke_api_key(r.ctx, r.id())
    return reply()


async def _key_version(deps, r) -> str:
    return common.tag(common.one(await _keys(deps, r, own=False), r.id()))


async def _my_key_version(deps, r) -> str:
    return common.tag(common.one(await _keys(deps, r, own=True), r.id()))


async def _change_key(deps, r):
    name, scopes, expires = _key_fields(r)
    if expires is None:
        raise ApiError(400, "field.expires_at")
    service = _need(deps, r, "machine_access")
    return reply(_versioned_key(await service.change_api_key(r.ctx, r.id(), name, scopes, expires)))


route("PATCH", "api-keys/{id}", version=_key_version)(_change_key)
# Its version is found among one's own keys only, so another's key is not found.
route("PATCH", "me/api-keys/{id}", version=_my_key_version)(_change_key)
