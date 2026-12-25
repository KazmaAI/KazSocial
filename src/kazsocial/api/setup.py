"""Handlers of setting an organisation up: what is still missing, what each setting means,
the rights a key can have, the X apps, who linked a chat app, trying a text, and one
person's consents (asked for in a body, so no identifier stands in an address)."""

from __future__ import annotations

import asyncio
import logging

from kazsocial.api.handlers import _need, _reads, network_desk, route
from kazsocial.api.http import ApiError, reply
from kazsocial.api.library import _ask, _subject
from kazsocial.api.setting_words import ABOUT
from kazsocial.kernel.errors import NotPermitted, NotWired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.kernel.registry import RegistryKind, registries_at_start
from kazsocial.modules.networks.x.ports import XApiPlan, XAppId, XAppKind, XAppRecord, XSecretRef
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.tenancy.ports import PERMISSIONS

logger = logging.getLogger(__name__)

# --- what is still to set up -------------------------------------------------


async def _has_model(deps, r):
    return bool(await _ask(deps, r, "model.view", "model_store", "providers")) and bool(
        await _ask(deps, r, "model.view", "model_store", "routes", r.ctx.workspace_id))


async def _has_account(deps, r):
    found = await _need(deps, r, "account_connect").list_accounts(r.ctx)
    return any(account.status == "connected" for account in found)


async def _has_chat(deps, r):
    return bool(await _reads(deps, r, "channel_store").connections(r.ctx))


async def _has_documents(deps, r):
    found = await _ask(deps, r, "knowledge.view", "knowledge_store", "documents",
                       None, None, PageRequest(limit=1))
    return bool(found.items)


async def _has_voice(deps, r):
    return bool(await _ask(deps, r, "behaviour.view", "behaviour_store", "personas")) or bool(
        await _ask(deps, r, "behaviour.view", "behaviour_store", "brand_voices"))


async def _has_approvers(deps, r):
    """Someone who may approve. The first two hundred members are looked at."""
    page = await _reads(deps, r, "members").members_page(r.ctx, PageRequest(limit=200))
    for member in page.items:
        if member.status == "active" and await deps.may(r.ctx, member.id, "approval.decide", None):
            return True
    return False


_STEPS = (
    ("model", _has_model), ("account", _has_account), ("chat_app", _has_chat),
    ("documents", _has_documents), ("voice", _has_voice), ("approvers", _has_approvers),
)


@route("GET", "setup", asks=("settings.view",))
async def setup_state(deps, r):
    """``done`` is null for a step this member may not see or the server cannot answer."""
    items = []
    for step, done in _STEPS:
        try:
            found = await done(deps, r)
        except (NotPermitted, NotWired):
            found = None
        except Exception as exc:
            # One step that cannot be answered is unknown. It does not
            # fail the page: the member still sees the other steps.
            logger.warning("A setup step was not answered: %s", type(exc).__name__)
            found = None
        items.append({"id": step, "done": found})
    return reply({"items": items, "next_cursor": None})


# --- settings and rights, in both languages ----------------------------------


@route("GET", "settings/definitions", asks=("settings.view",))
async def setting_definitions(deps, r):
    """Every setting a module declares. Reading the declarations reads files."""
    found = await asyncio.to_thread(registries_at_start)
    settings = [e.value for e in found.entries if e.kind is RegistryKind.SETTINGS]
    return reply({"items": [
        {"id": s.id, "name": s.title, "about": ABOUT.get(s.id), "type": s.value_type,
         "choices": getattr(s, "choices", ())}
        for s in settings], "next_cursor": None})


@route("GET", "permissions")
async def permissions(deps, r):
    """The rights a role or an API key can name. The installation's own are not listed."""
    return reply({"items": [
        {"id": name, "name": words} for name, words in PERMISSIONS.items()
        if not name.startswith("operator.")], "next_cursor": None})


# --- X apps ------------------------------------------------------------------


def _app(app) -> dict:
    """Never the references to what is kept in the vault."""
    return {"id": app.id, "kind": app.kind, "name": app.name, "client_id": app.client_id,
            "callback_urls": app.callback_urls}


async def _apps(deps, r):
    _network, services = network_desk(deps, r)
    records = services.get("records")
    if records is None:
        raise NotWired(r.route.option_id)
    found = await _reads(deps, r).of(r.ctx, "network_app.view", records.list_apps)
    return [_app(app) for app in found]


@route("GET", "x-apps")
async def x_apps(deps, r):
    return reply({"items": await _apps(deps, r), "next_cursor": None})


@route("GET", "x-apps/{id}")
async def x_app(deps, r):
    wanted = r.id()
    found = next((app for app in await _apps(deps, r) if app["id"] == wanted), None)
    if found is None:
        raise ApiError(404, "not_found")
    return reply(found)


@route("POST", "x-apps", secret_body=True)
async def add_x_app(deps, r):
    """The organisation's own developer app, as ``add-x-app`` records it."""
    _network, services = network_desk(deps, r)
    service, vault = services["accounts"], _need(deps, r, "secrets")
    name, client = r.text("name", 100), r.text("client_id", 200)
    secret = r.text("client_secret", 4096)
    plans = {str(plan) for plan in XApiPlan if plan is not XApiPlan.UNKNOWN}
    plan = r.text("plan", 40)
    if plan not in plans:
        raise ApiError(400, "field.plan")
    callback = f"{deps.public_origin}/v1/x-accounts/callback"
    app_id = XAppId(new_id())
    held = await vault.put(
        r.ctx, f"x.app.{app_id}", SecretValue(secret), purpose="x.app.client_secret")
    await service.register_own_app(r.ctx, XAppRecord(
        id=app_id, kind=XAppKind.OWN, name=name, client_id=client, plan=XApiPlan(plan),
        client_secret_ref=XSecretRef(held.uri()), callback_urls=(callback,)))
    return reply({"id": app_id, "callback_url": callback}, status=201)


# --- who linked a chat app ---------------------------------------------------


def _link(link) -> dict:
    """Without the person's identifiers on the chat app."""
    return {"id": link.id, "member_id": link.member_id, "kind": link.kind,
            "status": link.status, "linked_at": link.linked_at,
            "connection_id": link.connection_id}


@route("GET", "channel-links")
async def chat_links(deps, r):
    page = await _ask(deps, r, "channel.view", "channel_links", "list_links", r.page(),
                      r.query.get("kind") or None)
    return reply({"items": [_link(item) for item in page.items], "next_cursor": page.next_cursor})


@route("DELETE", "channel-links/{id}", asks=("channel.view", "channel.manage"))
async def remove_chat_link(deps, r):
    service = _need(deps, r, "channel_service")
    await _reads(deps, r).of(r.ctx, "channel.manage", service.unlink, r.id())
    return reply()


# --- trying a text, and one person's consents --------------------------------


@route("POST", "moderation/try", asks=("moderation.view",))
async def try_text(deps, r):
    """What the outgoing checks say of a text. Nothing is kept or sent."""
    checks = _need(deps, r, "draft_moderation")
    return reply(await checks.try_text(
        r.ctx, r.text("text", 25000), r.text("language", 10, required=False) or None))


@route("POST", "privacy/consents/lookup", asks=("privacy.view",))
async def consents(deps, r):
    found = await _ask(deps, r, "privacy.view", "privacy_store", "consents", _subject(r))
    return reply({"items": found, "next_cursor": None}, secret=True)
