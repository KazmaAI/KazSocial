"""Handlers of the agent's voice, the audit record, the models and the content checks."""

from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.handlers import _need, _reads, route
from kazsocial.api.http import ApiError, Response, reply
from kazsocial.api.library import _ask, gathered
from kazsocial.kernel.ids import new_id
from kazsocial.modules.audit.ports import AuditQuery
from kazsocial.modules.behaviour.ports import BrandVoice, Persona, Stance
from kazsocial.modules.models.ports import (
    ChatMessage, ChatRequest, ContentPart, MessageRole, ModelRole, ModelRoute, ModelTarget, PartKind,
    UsageGrouping,
)
from kazsocial.modules.moderation.ports import (
    Blocklist, BlocklistEntry, ModerationPolicy, ModerationStage,
)

# --- the agent's voice -------------------------------------------------------

_PERSONA = (
    "name", "description", "account_ids", "brand_voice_id", "default_language", "reply_language",
    "dialect_reply", "formality", "automation_disclosure", "workspace_id",
)
_STANCE = ("subject", "terms", "view", "disclosure", "valid_from", "valid_to")


def _records(path: str, name: str, cls: type, allowed: tuple, service: str, save: str,
             mine=None) -> None:
    """List, read, add, change and archive one kind of behaviour record."""

    async def all_of(deps, r):
        return await _ask(deps, r, "behaviour.view", "behaviour_store", name)

    async def found(deps, r):
        return common.one(await all_of(deps, r), r.id())

    async def version(deps, r) -> str:
        return common.tag(await found(deps, r))

    async def listed(deps, r):
        return common.paged(r, await all_of(deps, r))

    async def read(deps, r):
        return common.shown(await found(deps, r))

    async def add(deps, r):
        target = _need(deps, r, service)
        record = build(cls, r.json(), allowed, id=new_id(), **(mine(r) if mine else {}))
        return reply({"id": await getattr(target, save)(r.ctx, record)}, 201)

    async def change(deps, r):
        target = _need(deps, r, service)
        changes = {**fields(cls, r.json(), allowed), **(mine(r) if mine else {})}
        await getattr(target, save)(r.ctx, replace(await found(deps, r), **changes))
        return reply()

    async def archive(deps, r):
        await _need(deps, r, "behaviour").archive(r.ctx, name, r.id())
        return reply()

    route("GET", path)(listed)
    route("GET", path + "/{id}")(read)
    route("POST", path)(add)
    route("PATCH", path + "/{id}", version=version)(change)
    route("DELETE", path + "/{id}")(archive)


_VOICE = (
    "name", "guidelines", "preferred_words", "avoided_words", "examples", "emoji", "hashtags",
    "approved_hashtags", "links", "link_allowlist", "signature", "occasion",
)

_records("brand-voices", "brand_voices", BrandVoice, _VOICE, "behaviour", "save_brand_voice")
_records("personas", "personas", Persona, _PERSONA, "behaviour", "save_persona")
_records("stances", "stances", Stance, _STANCE, "stances", "declare",
         mine=lambda r: {"declared_by": r.ctx.actor.id})


# --- the audit record --------------------------------------------------------


def _line(record) -> dict:
    return {"id": record.id, "seq": record.seq, **asdict(record.entry)}


def _number(value: str, name: str) -> int | None:
    if not value:
        return None
    if not value.isdigit() or len(value) > 18:
        raise ApiError(400, f"field.{name}")
    return int(value)


def _moment(value: str, name: str) -> datetime | None:
    if not value:
        return None
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        raise ApiError(400, f"field.{name}") from None
    if found.tzinfo is None:
        raise ApiError(400, f"field.{name}")
    return found


@route("GET", "audit-log")
async def audit(deps, r):
    service = _need(deps, r, "audit")
    limit = r.page().limit
    action, target = r.query.get("action"), r.query.get("target_type")
    found = await service.search(r.ctx, AuditQuery(
        since=_moment(r.query.get("since", ""), "since"),
        until=_moment(r.query.get("until", ""), "until"),
        actions=(action,) if action else (), actor_id=common.given(r, "actor_id", required=False),
        target_type=target or None, after_seq=_number(r.query.get("cursor", ""), "cursor"),
        limit=limit))
    return reply({"items": [_line(item) for item in found],
                  "next_cursor": str(found[-1].seq) if len(found) == limit else None})


@route("GET", "audit-log/verify")
async def verify_audit(deps, r):
    return reply(await _need(deps, r, "audit").verify_chain(r.ctx))


@route("POST", "audit-log/export")
async def export_audit(deps, r):
    """Given once and not stored for a repeat: the file holds what the record holds."""
    service = _need(deps, r, "audit")
    query = AuditQuery(
        since=_moment(r.text("since", 40, required=False), "since"),
        until=_moment(r.text("until", 40, required=False), "until"), limit=10_000)
    form = r.text("format", 4, required=False) or "csv"
    if form == "csv":
        data = await gathered(service.export_csv(r.ctx, query))
        return Response(200, data, "text/csv; charset=utf-8",
                        [("content-disposition", 'attachment; filename="audit.csv"')], secret=True)
    if form != "json":
        raise ApiError(400, "field.format")
    data = await gathered(service.export_json(r.ctx, query))
    return Response(200, data, "application/x-ndjson",
                    [("content-disposition", 'attachment; filename="audit.ndjson"')], secret=True)


# --- models ------------------------------------------------------------------


def _provider(found) -> dict:
    """Never the key, nor where it is kept."""
    return {
        "id": found.id, "option_id": found.option_id, "name": found.name, "kind": found.kind,
        "base_url": found.base_url, "region": found.region, "residency": found.residency,
        "enabled": found.enabled, "has_key": found.secret_ref is not None,
    }


async def _dated_model(deps, r, found, shown=None):
    """With the version a change names."""
    shown = found if shown is None else shown
    if deps.model_admin is None:
        return common.shown(shown)
    return common.dated(shown, (await deps.model_admin.versions(r.ctx))[found.id])


async def _providers(deps, r):
    return await _ask(deps, r, "model.view", "model_store", "providers")


@route("GET", "models/providers")
async def providers(deps, r):
    return common.paged(r, [_provider(p) for p in await _providers(deps, r)])


@route("GET", "models/providers/{id}", asks=("model.view",))
async def provider(deps, r):
    found = common.one(await _providers(deps, r), r.id())
    return await _dated_model(deps, r, found, _provider(found))


@route("POST", "models/providers/{id}/test")
async def test_model(deps, r):
    """One short call to this provider's model, counted against the budget like any other."""
    service = _need(deps, r, "gateway")
    found = common.one(await _providers(deps, r), r.id())
    target = ModelTarget(found.id, r.text("model", 200))
    answer = await service.call_with_fallbacks(
        r.ctx, ModelRoute(new_id(), ModelRole.DRAFTING, target, notify_on_fallback=False),
        ChatRequest(
            (ChatMessage(MessageRole.USER, (ContentPart(PartKind.TEXT, "Answer with OK."),)),),
            role=ModelRole.DRAFTING, max_output_tokens=16))
    return reply({"ok": True, "model": answer.model})


async def _model_routes(deps, r):
    return await _ask(deps, r, "model.view", "model_store", "routes",
                      common.given(r, "workspace_id", required=False))


@route("GET", "models/routes")
async def model_routes(deps, r):
    return common.paged(r, await _model_routes(deps, r))


@route("GET", "models/routes/{id}", asks=("model.view",))
async def model_route(deps, r):
    return await _dated_model(deps, r, common.one(await _model_routes(deps, r), r.id()))


@route("GET", "models/budgets")
async def budgets(deps, r):
    return common.paged(r, await _ask(deps, r, "model.view", "model_store", "budgets"))


@route("GET", "models/usage")
async def usage(deps, r):
    service = _need(deps, r, "gateway")
    end = _moment(r.query.get("end", ""), "end") or datetime.now(timezone.utc)
    start = _moment(r.query.get("start", ""), "start") or end - timedelta(days=30)
    group = common.chosen(UsageGrouping, r.query.get("group_by", "model"), "group_by")
    found = await _reads(deps, r).of(r.ctx, "model.view", service.usage_report, start, end, group)
    return reply({"items": found, "next_cursor": None})


# --- content checks ----------------------------------------------------------

_POLICY = ("stage", "rules", "workspace_id", "account_id", "languages")
_LIST = ("name", "kind", "workspace_id", "action")
_WRITE = ("moderation.view", "moderation.manage")


async def _policies(deps, r):
    stage = r.query.get("stage")
    return await _ask(deps, r, "moderation.view", "moderation_store", "policies",
                      common.chosen(ModerationStage, stage, "stage") if stage else None)


async def _lists(deps, r):
    return await _ask(deps, r, "moderation.view", "moderation_store", "blocklists")


def _checks(path: str, all_of, cls: type, allowed: tuple, service: str, save: str, drop: str) -> None:
    async def found(deps, r):
        return common.one(await all_of(deps, r), r.id())

    async def version(deps, r) -> str:
        return common.tag(await found(deps, r))

    async def listed(deps, r):
        return common.paged(r, await all_of(deps, r))

    async def read(deps, r):
        return common.shown(await found(deps, r))

    async def add(deps, r):
        target = _need(deps, r, service)
        record = build(cls, r.json(), allowed, id=new_id())
        return reply({"id": await getattr(target, save)(r.ctx, record)}, 201)

    async def change(deps, r):
        target = _need(deps, r, service)
        changes = fields(cls, r.json(), allowed)
        await getattr(target, save)(r.ctx, replace(await found(deps, r), **changes))
        return reply()

    async def remove(deps, r):
        await getattr(_need(deps, r, service), drop)(r.ctx, (await found(deps, r)).id)
        return reply()

    route("GET", path)(listed)
    route("GET", path + "/{id}")(read)
    route("DELETE", path + "/{id}", asks=_WRITE)(remove)
    route("POST", path, asks=_WRITE)(add)
    route("PATCH", path + "/{id}", version=version, asks=_WRITE)(change)


_checks("moderation/policies", _policies, ModerationPolicy, _POLICY, "moderation_policies",
        "save_policy", "delete_policy")
_checks("blocklists", _lists, Blocklist, _LIST, "blocklists", "save_list", "delete_list")


@route("POST", "blocklists/{blocklist_id}/entries", asks=_WRITE)
async def add_words(deps, r):
    service = _need(deps, r, "blocklists")
    held = common.one(await _lists(deps, r), r.id("blocklist_id"))
    note = r.text("note", 500, required=False)
    added = await service.add(r.ctx, tuple(
        BlocklistEntry(held.id, value, note, added_by=r.ctx.actor.id) for value in r.texts("values")))
    return reply({"added": added}, 201)
