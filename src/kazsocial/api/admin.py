"""Handlers that change what an administrator sets up: model providers and keys, routes and
budgets, roles, workspaces, documents, subjects, word lists and the settings file.

A change names the version it was made from in ``If-Match``; the service compares it.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.desk import _seen, _workspace
from kazsocial.api.handlers import _need, _reads, route
from kazsocial.api.http import ApiError, reply
from kazsocial.api.library import _ask
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.ports import SubjectPolicy
from kazsocial.modules.models.ports import (
    ModelBudget, ModelRole, ModelTarget, ProviderKind,
)

_MODELS = ("model.view", "model.manage")
_MONEY = ("model.view", "budget.manage")


def _optional(r, name: str, most: int) -> str | None:
    """None when the body does not give it."""
    return r.text(name, most) if name in r.json() else None


def _extra(r) -> dict | None:
    value = r.json().get("extra")
    if value is None:
        return None
    if not isinstance(value, dict) or len(value) > 20 or not all(
            isinstance(v, str) and len(v) <= 1000 for v in value.values()):
        raise ApiError(400, "field.extra")
    return value


def _switch(r, name: str) -> bool | None:
    value = r.json().get(name)
    if value is not None and not isinstance(value, bool):
        raise ApiError(400, f"field.{name}")
    return value


# --- the Web Risk key ---------------------------------------------------------


@route("GET", "moderation/web-risk", asks=("moderation.view",))
async def web_risk(deps, r):
    """Whether a key is stored and used. The key itself is never read back."""
    state = await _need(deps, r, "web_risk").state(r.ctx)
    tagged = [("etag", f'"{state.version.isoformat()}"')] if state.version else []
    return reply(state, headers=tagged)


@route("POST", "moderation/web-risk", secret_body=True, asks=("moderation.manage",))
async def set_web_risk_key(deps, r):
    """``If-Match`` when a key is stored already: without it, or with an old one, nothing changes."""
    version = _seen(r) if "if-match" in r.headers else None
    await _need(deps, r, "web_risk").set_key(r.ctx, r.text("key", 200), version)
    return reply()


@route("DELETE", "moderation/web-risk", seen=True, asks=("moderation.manage",))
async def turn_web_risk_off(deps, r):
    await _need(deps, r, "web_risk").turn_off(r.ctx, _seen(r))
    return reply()


# --- model providers, routes and budgets -------------------------------------


@route("POST", "models/providers", secret_body=True, asks=_MODELS)
async def add_provider(deps, r):
    """The key goes to the vault once; no answer holds it."""
    service = _need(deps, r, "model_admin")
    found = await service.add_provider(
        r.ctx, r.text("option_id", 100), r.text("name", 200),
        kind=common.chosen(ProviderKind, r.text("kind", 20), "kind"),
        base_url=_optional(r, "base_url", 500), region=_optional(r, "region", 100),
        key=_optional(r, "key", 4096), extra=_extra(r))
    return reply({"id": found}, 201)


@route("PATCH", "models/providers/{id}", secret_body=True, seen=True, asks=_MODELS)
async def change_provider(deps, r):
    await _need(deps, r, "model_admin").change_provider(
        r.ctx, r.id(), _seen(r), name=_optional(r, "name", 200),
        base_url=_optional(r, "base_url", 500), region=_optional(r, "region", 100),
        enabled=_switch(r, "enabled"), key=_optional(r, "key", 4096), extra=_extra(r))
    return reply()


@route("DELETE", "models/providers/{id}", seen=True, asks=_MODELS)
async def remove_provider(deps, r):
    """A provider in use is not removed without ``confirm=true``."""
    stopped = await _need(deps, r, "model_admin").remove_provider(
        r.ctx, r.id(), _seen(r), confirm=r.query.get("confirm") == "true")
    return reply({"stopped": stopped})


def _target(value) -> ModelTarget:
    if not isinstance(value, dict):
        raise ApiError(400, "field.primary")
    return build(ModelTarget, value, ("provider_id", "model"))


async def _set_route(deps, r, role, current=None, **named):
    data = r.json()
    primary = _target(data["primary"]) if "primary" in data else current and current.primary
    if primary is None:
        raise ApiError(400, "field.primary")
    others = data.get("fallbacks")
    if others is None:
        fallbacks = current.fallbacks if current else ()
    elif isinstance(others, list) and len(others) <= 5:
        fallbacks = tuple(_target(item) for item in others)
    else:
        raise ApiError(400, "field.fallbacks")
    most = data.get("max_output_tokens", current.max_output_tokens if current else 1024)
    if type(most) is not int or not 0 < most <= 1_000_000:
        raise ApiError(400, "field.max_output_tokens")
    return await _need(deps, r, "model_admin").set_route(
        r.ctx, role, primary, fallbacks, max_output_tokens=most, **named)


@route("POST", "models/routes", asks=_MODELS)
async def add_route(deps, r):
    role = common.chosen(ModelRole, r.text("role", 40), "role")
    found = await _set_route(
        deps, r, role, workspace_id=r.uuid_field("workspace_id", required=False))
    return reply({"id": found}, 201)


@route("PATCH", "models/routes/{id}", seen=True, asks=_MODELS)
async def change_route(deps, r):
    routes = await _ask(deps, r, "model.view", "model_store", "routes",
                        common.given(r, "workspace_id", required=False))
    current = common.one(routes, r.id())
    await _set_route(
        deps, r, current.role, current, route_id=current.id, version=_seen(r),
        workspace_id=current.workspace_id)
    return reply()


@route("DELETE", "models/routes/{id}", seen=True, asks=_MODELS)
async def remove_route(deps, r):
    await _need(deps, r, "model_admin").remove_route(r.ctx, r.id(), _seen(r))
    return reply()


_BUDGET = ("period", "limit_micros", "currency", "action", "warn_at_percent", "workspace_id", "role")


async def _budget(deps, r):
    return common.one(await _ask(deps, r, "model.view", "model_store", "budgets"), r.id())


@route("GET", "models/budgets/{id}", asks=("model.view",))
async def budget(deps, r):
    found = await _budget(deps, r)
    service = _need(deps, r, "model_admin")
    return common.dated(found, (await service.versions(r.ctx))[found.id])


@route("POST", "models/budgets", asks=_MONEY)
async def add_budget(deps, r):
    service = _need(deps, r, "model_admin")
    record = build(ModelBudget, r.json(), _BUDGET, id=new_id())
    return reply({"id": await service.save_budget(r.ctx, record)}, 201)


@route("PATCH", "models/budgets/{id}", seen=True, asks=_MONEY)
async def change_budget(deps, r):
    service = _need(deps, r, "model_admin")
    changed = replace(await _budget(deps, r), **fields(ModelBudget, r.json(), _BUDGET))
    await service.save_budget(r.ctx, changed, _seen(r))
    return reply()


@route("DELETE", "models/budgets/{id}", seen=True, asks=_MONEY)
async def remove_budget(deps, r):
    await _need(deps, r, "model_admin").remove_budget(r.ctx, r.id(), _seen(r))
    return reply()


# --- documents ---------------------------------------------------------------


@route("DELETE", "knowledge/documents/{id}", seen=True,
       asks=("knowledge.view", "knowledge.manage"))
async def remove_document(deps, r):
    await _need(deps, r, "knowledge_admin").remove_document(r.ctx, r.id(), _seen(r))
    return reply()


# --- roles and workspaces ----------------------------------------------------


def _title(r, name: str, most: int) -> Bilingual | None:
    """Both languages or neither."""
    if f"{name}_en" not in r.json() and f"{name}_ar" not in r.json():
        return None
    return Bilingual(r.text(f"{name}_en", most), r.text(f"{name}_ar", most))


@route("PATCH", "roles/{id}", seen=True)
async def change_role(deps, r):
    permissions = frozenset(r.texts("permissions", 500)) if "permissions" in r.json() else None
    await _need(deps, r, "access").update_custom_role(
        r.ctx, r.id(), _seen(r), title=_title(r, "title", 100), permissions=permissions,
        description=_title(r, "description", 500))
    return reply()


@route("PUT", "roles/{role_id}/permissions", seen=True)
async def set_role_permissions(deps, r):
    await _need(deps, r, "access").update_custom_role(
        r.ctx, r.id("role_id"), _seen(r), permissions=frozenset(r.texts("permissions", 500)))
    return reply()


@route("DELETE", "roles/{id}", seen=True)
async def delete_role(deps, r):
    await _need(deps, r, "access").delete_custom_role(r.ctx, r.id(), _seen(r))
    return reply()


@route("PATCH", "workspaces/{id}", seen=True)
async def change_workspace(deps, r):
    """Names, language or time zone; the service refuses anything else."""
    data = r.json()
    if not all(isinstance(value, str) and len(value) <= 200 for value in data.values()):
        raise ApiError(400, "field.invalid")
    return reply(await _need(deps, r, "org").update_workspace(r.ctx, r.id(), _seen(r), data))


# --- the settings file -------------------------------------------------------


@route("GET", "settings/export", asks=("settings.view", "settings.manage"))
async def export_settings(deps, r):
    return reply(await _need(deps, r, "settings").export_settings(r.ctx))


@route("POST", "settings/import", asks=("settings.view", "settings.manage"))
async def import_settings(deps, r):
    """``version`` is the one the export gave of what is being replaced."""
    changed = await _need(deps, r, "settings").import_settings(
        r.ctx, r.json(), r.text("version", 64))
    return reply({"changed": changed})


# --- subjects ----------------------------------------------------------------

_SUBJECT = ("subject", "terms", "level", "note", "applies_to_incoming", "applies_to_outgoing")
_STANCE_RIGHTS = ("moderation.view", "moderation.manage")


async def _subjects(deps, r):
    """The policies of the bound workspace."""
    r.ctx = r.ctx.in_workspace(await _workspace(deps, r))
    return await _ask(deps, r, "behaviour.view", "policy_store", "subject_policies")


@route("GET", "subject-policies", asks=("moderation.view",))
async def subject_policies(deps, r):
    return common.paged(r, await _subjects(deps, r))


@route("GET", "subject-policies/{id}", asks=("moderation.view",))
async def subject_policy(deps, r):
    found = common.one(await _subjects(deps, r), r.id())
    service = _need(deps, r, "subject_policies")
    return common.dated(found, (await service.policy_versions(r.ctx))[found.id])


@route("POST", "subject-policies", asks=_STANCE_RIGHTS)
async def add_subject_policy(deps, r):
    """``workspace_id`` is in the query, as for reading."""
    service = _need(deps, r, "subject_policies")
    r.ctx = r.ctx.in_workspace(await _workspace(deps, r))
    record = build(SubjectPolicy, r.json(), _SUBJECT, id=new_id())
    return reply({"id": await service.save_policy(r.ctx, record)}, 201)


async def _save_subject(deps, r, **changes):
    service = _need(deps, r, "subject_policies")
    current = common.one(await _subjects(deps, r), r.id())
    await service.save_policy(r.ctx, replace(current, **changes), _seen(r))
    return reply()


@route("PATCH", "subject-policies/{id}", seen=True, asks=_STANCE_RIGHTS)
async def change_subject_policy(deps, r):
    return await _save_subject(deps, r, **fields(SubjectPolicy, r.json(), _SUBJECT))


@route("DELETE", "subject-policies/{id}", seen=True, asks=_STANCE_RIGHTS)
async def archive_subject_policy(deps, r):
    """It stops counting; the record stays."""
    return await _save_subject(deps, r, archived=True)


# --- word lists and trying a text --------------------------------------------


def _word_id(word: str) -> str:
    """A word stands in an address as a digest: the word itself is not put in one."""
    return hashlib.sha256(word.encode()).hexdigest()[:32]


async def _words(deps, r):
    service = _need(deps, r, "blocklists")
    found = await service.entries(r.ctx, r.id("blocklist_id"))
    return [{"id": _word_id(word), "value": word} for word in found]


async def _word(deps, r):
    found = next((w for w in await _words(deps, r) if w["id"] == r.params["id"]), None)
    if found is None:
        raise ApiError(404, "not_found")
    return found


@route("GET", "blocklists/{blocklist_id}/entries", asks=("moderation.view",))
async def words(deps, r):
    return common.paged(r, await _words(deps, r))


@route("GET", "blocklists/{blocklist_id}/entries/{id}", asks=("moderation.view",))
async def word(deps, r):
    return reply(await _word(deps, r))


@route("DELETE", "blocklists/{blocklist_id}/entries/{id}",
       asks=("moderation.view", "moderation.manage"))
async def remove_word(deps, r):
    found = await _word(deps, r)
    await deps.blocklists.remove(r.ctx, r.id("blocklist_id"), (found["value"],))
    return reply()


@route("POST", "drafts/{id}/check", asks=("moderation.view",))
async def check_draft(deps, r):
    """What the outgoing checks say of the newest words. Nothing is kept or sent."""
    checks = _need(deps, r, "draft_moderation")
    _, versions = await _reads(deps, r, "drafts").draft(r.ctx, r.id())
    if not versions:
        raise ApiError(404, "not_found")
    newest = max(versions, key=lambda v: v.number)
    if not newest.text:
        raise ApiError(409, "no_words")
    return reply(await checks.try_text(r.ctx, newest.text, newest.language))
