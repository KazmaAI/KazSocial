"""Handlers of knowledge, memory and privacy. A change asks a service; a list is
read through ``Reads.of`` behind its right."""

from __future__ import annotations

import base64
import binascii
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.handlers import _need, _reads, route
from kazsocial.api.http import ApiError, Response, reply
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.modules.knowledge.ports import (
    AnswerState, Collection, DocumentFormat, DocumentState, SearchMode,
)
from kazsocial.modules.memory.ports import (
    ChangeReason, FactCandidate, ForgetReason, Provenance, Speaker,
)
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.privacy.ports import (
    ConsentRecord, DataClass, DataSubject, DsrKind, DsrStatus, LegalHoldRecord, RetentionRule,
    SubjectKind,
)
from kazsocial.modules.storage.ports import PutOptions

#: The largest file, the ingest service's own limit, and its size as base64 in JSON.
UPLOAD_BYTES = 20 * 1024 * 1024
UPLOAD_BODY = UPLOAD_BYTES * 4 // 3 + 4096
EXPORT_BYTES = 10 * 1024 * 1024
_DSR = ("privacy.view", "dsr.manage")


async def _ask(deps, r, permission: str, name: str, method: str, *args, **kwargs):
    """``deps.<name>.<method>`` behind *permission*."""
    store = _need(deps, r, name)
    return await _reads(deps, r).of(r.ctx, permission, getattr(store, method), *args, **kwargs)


async def gathered(stream) -> bytes:
    parts, size = [], 0
    async for part in stream:
        size += len(part)
        if size > EXPORT_BYTES:
            raise ApiError(413, "too_large")
        parts.append(part)
    return b"".join(parts)


# --- knowledge ---------------------------------------------------------------

_COLLECTION = ("name", "audience", "description", "workspace_id", "language", "default_expiry_days")


async def _collections(deps, r, workspace_id=None):
    return await _ask(deps, r, "knowledge.view", "knowledge_store", "collections", workspace_id)


async def _collection(deps, r):
    return common.one(await _collections(deps, r), r.id())


@route("GET", "knowledge/collections")
async def collections(deps, r):
    workspace = common.given(r, "workspace_id", required=False)
    return common.paged(r, await _collections(deps, r, workspace))


@route("GET", "knowledge/collections/{id}")
async def collection(deps, r):
    return common.shown(await _collection(deps, r))


@route("POST", "knowledge/collections")
async def add_collection(deps, r):
    service = _need(deps, r, "collections")
    found = build(Collection, r.json(), _COLLECTION, id=new_id())
    return reply({"id": await service.save(r.ctx, found)}, 201)


async def _collection_version(deps, r) -> str:
    return common.tag(await _collection(deps, r))


@route("PATCH", "knowledge/collections/{id}", version=_collection_version)
async def change_collection(deps, r):
    service = _need(deps, r, "collections")
    changes = fields(Collection, r.json(), _COLLECTION)
    await service.save(r.ctx, replace(await _collection(deps, r), **changes))
    return reply()


@route("DELETE", "knowledge/collections/{id}")
async def archive_collection(deps, r):
    await _need(deps, r, "collections").archive(r.ctx, r.id())
    return reply()


@route("GET", "knowledge/documents")
async def documents(deps, r):
    state = r.query.get("state")
    found = await _ask(
        deps, r, "knowledge.view", "knowledge_store", "documents", common.given(r, "collection_id"),
        common.chosen(DocumentState, state, "state") if state else None, r.page())
    return reply(found)


@route("GET", "knowledge/documents/{id}", asks=("knowledge.view",))
async def document(deps, r):
    """With its state of processing."""
    found = await _ask(deps, r, "knowledge.view", "knowledge_store", "document", r.id())
    if deps.knowledge_admin is None:
        return common.shown(found)
    return common.dated(found, await deps.knowledge_admin.version(r.ctx, r.id()))


@route("GET", "knowledge/documents/{document_id}/versions")
async def document_versions(deps, r):
    found = await _ask(deps, r, "knowledge.view", "knowledge_store", "versions", r.id("document_id"))
    return common.paged(r, found)


@route("GET", "knowledge/documents/search")
async def search(deps, r):
    """A test search, as the agent would search."""
    service = _need(deps, r, "search")
    question = r.query.get("question", "")
    if not 0 < len(question) <= 2000:
        raise ApiError(400, "field.question")
    wanted = common.given(r, "collection_id", required=False)
    ids = tuple(c.id for c in await _collections(deps, r)
                if not c.archived and wanted in (None, c.id))
    mode = common.chosen(SearchMode, r.query.get("mode", "hybrid"), "mode")
    hits = () if not ids else await service.search(
        r.ctx, question, ids, mode, r.query.get("language") or None, min(r.page().limit, 20))
    return reply({"items": hits, "next_cursor": None})


@route("POST", "knowledge/documents", body_limit=UPLOAD_BODY)
async def add_document(deps, r):
    """A web page by its address, or a file as base64. A refused file is not kept."""
    service = _need(deps, r, "ingest")
    if "url" in r.json():
        found = await service.import_page(r.ctx, r.uuid_field("collection_id"), r.text("url", 2000))
        return reply({"id": found}, 201)
    objects, store = _need(deps, r, "objects", "knowledge_store")
    collection_id, title = r.uuid_field("collection_id"), r.text("title", 300)
    kind = common.chosen(DocumentFormat, r.text("format", 20), "format")
    try:
        data = base64.b64decode(r.text("content_base64", UPLOAD_BODY), validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "field.content_base64") from None
    if not 0 < len(data) <= UPLOAD_BYTES:
        raise ApiError(413, "too_large")
    media = MediaRef(f"knowledge/{uuid4()}.{kind.value}", "application/octet-stream")
    await objects.put(r.ctx, media.key, data, PutOptions(content_type=media.mime_type))
    kept = False
    try:
        if not await service.scan(r.ctx, media):
            raise ApiError(409, "file_not_clean")
        found = await service.upload(r.ctx, collection_id, media, title, kind)
        # Unchanged, quarantined or failed: no version holds these bytes.
        kept = any(v.media.key == media.key for v in await store.versions(r.ctx, found))
    finally:
        if not kept:
            await objects.delete(r.ctx, media.key)
    return reply({"id": found}, 201)


@route("POST", "knowledge/documents/{id}/reindex")
async def reindex(deps, r):
    await _need(deps, r, "ingest").reindex(r.ctx, r.id())
    return reply()


@route("GET", "knowledge/approved-answers")
async def answers(deps, r):
    state = r.query.get("state")
    return reply(await _ask(
        deps, r, "knowledge.view", "knowledge_store", "approved_answers",
        common.chosen(AnswerState, state, "state") if state else None, r.page()))


@route("POST", "knowledge/approved-answers")
async def propose(deps, r):
    service = _need(deps, r, "answers")
    found = await service.propose(
        r.ctx, r.texts("questions"), Bilingual(r.text("answer_en", 8000), r.text("answer_ar", 8000)))
    return reply({"id": found}, 201)


@route("POST", "knowledge/approved-answers/{id}/approve")
async def approve_answer(deps, r):
    await _need(deps, r, "answers").approve(r.ctx, r.id(), r.ctx.actor.id)
    return reply()


@route("DELETE", "knowledge/approved-answers/{id}")
async def withdraw_answer(deps, r):
    await _need(deps, r, "answers").withdraw(r.ctx, r.id())
    return reply()


# --- what is remembered about one person -------------------------------------


@route("GET", "memory/facts")
async def facts(deps, r):
    found = await _ask(
        deps, r, "memory.view", "memory_store", "facts", common.given(r, "person_id"), None,
        r.query.get("include_ended") == "true")
    return common.paged(r, found)


async def _fact(deps, r):
    return await _ask(deps, r, "memory.view", "memory_store", "get_fact", r.id())


@route("GET", "memory/facts/{id}")
async def fact(deps, r):
    return common.shown(await _fact(deps, r))


@route("GET", "memory/facts/{fact_id}/history")
async def fact_history(deps, r):
    found = await _ask(deps, r, "memory.view", "memory_store", "fact_history", r.id("fact_id"))
    return common.paged(r, found)


async def _fact_version(deps, r) -> str:
    return common.tag(await _fact(deps, r))


@route("PATCH", "memory/facts/{id}", version=_fact_version)
async def correct(deps, r):
    """A member's correction, kept with the history and past the same guards."""
    writer = _need(deps, r, "writer")
    old = await _fact(deps, r)
    value = r.text("value", 2000)
    new = await writer.apply_change(r.ctx, old, FactCandidate(
        old.topic, old.subject, old.predicate, value, value, Speaker("a_member"),
        Provenance("member_note"), 1.0, polarity=old.polarity), ChangeReason("correction"))
    return reply({"id": new})


@route("DELETE", "memory/facts/{id}")
async def forget_fact(deps, r):
    count = await _need(deps, r, "forget").forget_fact(r.ctx, r.id(), ForgetReason("member_request"))
    return reply({"forgotten": count})


@route("GET", "memory/episodes")
async def episodes(deps, r):
    found = await _ask(deps, r, "memory.view", "memory_store", "episodes",
                       common.given(r, "person_id"), None, r.page().limit)
    return reply({"items": found, "next_cursor": None})


@route("DELETE", "memory/episodes/{id}")
async def forget_episode(deps, r):
    service = _need(deps, r, "forget")
    count = await service.forget_episode(r.ctx, r.id(), ForgetReason("member_request"))
    return reply({"forgotten": count})


@route("POST", "memory/forget-ledger/forget")
async def forget_person(deps, r):
    service = _need(deps, r, "forget")
    given = r.text("reason", 40, required=False) or "member_request"
    reason = common.chosen(ForgetReason, given, "reason")
    count = await service.forget_person(r.ctx, r.uuid_field("person_id"), reason)
    return reply({"forgotten": count})


# --- privacy -----------------------------------------------------------------


@route("GET", "privacy/requests")
async def requests(deps, r):
    status = r.query.get("status")
    found = await _ask(deps, r, "privacy.view", "privacy_store", "list_dsrs",
                       status=common.chosen(DsrStatus, status, "status") if status else None)
    return common.paged(r, found)


async def _request(deps, r):
    found = await _ask(deps, r, "privacy.view", "privacy_store", "get_dsr", r.id())
    if found is None:
        raise ApiError(404, "not_found")
    return found


@route("GET", "privacy/requests/{id}")
async def request(deps, r):
    return common.shown(await _request(deps, r))


def _subject(r) -> DataSubject:
    given = fields(DataSubject, r.json().get("subject"), ("kind", "key"))
    if set(given) != {"kind", "key"} or not given["key"]:
        raise ApiError(400, "field.subject")
    return DataSubject(**given)


@route("POST", "privacy/requests", asks=_DSR)
async def receive(deps, r):
    service = _need(deps, r, "subjects")
    kind = common.chosen(DsrKind, r.text("kind", 20), "kind")
    return reply({"id": await service.receive(r.ctx, kind, _subject(r), channel="web")}, 201)


async def _request_version(deps, r) -> str:
    return common.tag(await _request(deps, r))


@route("PATCH", "privacy/requests/{id}", version=_request_version, asks=_DSR)
async def verify_request(deps, r):
    """The evidence that the person is who the request is about."""
    service = _need(deps, r, "subjects")
    return reply({"verified": await service.verify_identity(
        r.ctx, r.id(), evidence=r.text("evidence", 2000))})


@route("POST", "privacy/requests/{id}/fulfil", asks=_DSR)
async def fulfil(deps, r):
    service = _need(deps, r, "subjects")
    kind = (await _request(deps, r)).kind
    if kind is DsrKind.EXPORT:
        data = await gathered(service.export(r.ctx, r.id()))
        return Response(200, data, "application/octet-stream", secret=True)
    if kind is DsrKind.ACCESS:
        return reply({"items": await service.access(r.ctx, r.id())}, secret=True)
    if kind is DsrKind.DELETE:
        return reply(await service.erase(r.ctx, r.id()))
    if kind is DsrKind.RECTIFY:
        changes = r.json().get("changes")
        if not isinstance(changes, dict) or not changes or len(changes) > 20:
            raise ApiError(400, "field.changes")
        return reply({"changed": await service.rectify(r.ctx, r.id(), changes)})
    if kind is DsrKind.RESTRICT:
        return reply({"changed": await service.restrict(r.ctx, r.id())})
    return reply({"changed": await service.object_to_processing(r.ctx, r.id())})


@route("GET", "privacy/consents")
async def consents(deps, r):
    subject = DataSubject(
        common.chosen(SubjectKind, r.query.get("kind"), "kind"), r.query.get("key", ""))
    found = await _ask(deps, r, "privacy.view", "privacy_store", "consents", subject)
    return common.paged(r, found)


@route("POST", "privacy/consents", asks=("privacy.view", "consent.manage"))
async def consent(deps, r):
    """``granted`` false withdraws."""
    service = _need(deps, r, "consent")
    subject, purpose, granted = _subject(r), r.text("purpose", 100), r.json().get("granted")
    if granted is False:
        await service.withdraw(r.ctx, subject, purpose, method="web")
    elif granted is True:
        await service.grant(r.ctx, ConsentRecord(
            subject, purpose, True, datetime.now(timezone.utc), method="web",
            policy_version=r.text("policy_version", 40, required=False)))
    else:
        raise ApiError(400, "field.granted")
    return reply()


@route("GET", "privacy/legal-holds")
async def holds(deps, r):
    return common.paged(r, await _ask(deps, r, "privacy.view", "privacy_store", "active_holds"))


@route("POST", "privacy/legal-holds", asks=("privacy.view", "legal_hold.place"))
async def place_hold(deps, r):
    service = _need(deps, r, "holds")
    hold = build(LegalHoldRecord, r.json(), ("reason", "data_classes", "subject", "case_ref"),
                 id=new_id(), placed_at=datetime.now(timezone.utc))
    return reply({"id": await service.place(r.ctx, hold)}, 201)


@route("POST", "privacy/legal-holds/{id}/release", asks=("privacy.view", "legal_hold.release"))
async def release_hold(deps, r):
    await _need(deps, r, "holds").release(r.ctx, r.id(), reason=r.text("reason", 1000))
    return reply()


_RULE = ("data_class", "keep_days", "action", "precedence", "legal_basis")


async def _rules(deps, r):
    return await _ask(deps, r, "privacy.view", "privacy_store", "retention_rules")


async def _rule(deps, r):
    """The rule of one kind of data: ``{id}`` is the kind."""
    wanted = common.chosen(DataClass, r.params["id"], "data_class")
    found = next((rule for rule in await _rules(deps, r) if rule.data_class is wanted), None)
    if found is None:
        raise ApiError(404, "not_found")
    return found


@route("GET", "privacy/retention-policies")
async def retention_rules(deps, r):
    return common.paged(r, await _rules(deps, r))


@route("GET", "privacy/retention-policies/{id}")
async def retention_rule(deps, r):
    return common.shown(await _rule(deps, r))


@route("POST", "privacy/retention-policies", asks=("retention.manage",))
async def add_rule(deps, r):
    """A kind of data that has a rule is changed with PATCH, so no change is lost."""
    service = _need(deps, r, "retention")
    rule = build(RetentionRule, r.json(), _RULE)
    if any(held.data_class is rule.data_class for held in await _rules(deps, r)):
        raise ApiError(409, "already_there")
    await service.set_rule(r.ctx, rule)
    return reply(status=201)


async def _rule_version(deps, r) -> str:
    return common.tag(await _rule(deps, r))


@route("PATCH", "privacy/retention-policies/{id}", version=_rule_version,
       asks=("retention.manage",))
async def change_rule(deps, r):
    service = _need(deps, r, "retention")
    changes = fields(RetentionRule, r.json(), _RULE[1:])
    await service.set_rule(r.ctx, replace(await _rule(deps, r), **changes))
    return reply()


@route("GET", "privacy/deletion-receipts")
async def receipts(deps, r):
    found = await _ask(deps, r, "privacy.view", "privacy_store", "receipts", common.given(r, "dsr_id"))
    return common.paged(r, found)
