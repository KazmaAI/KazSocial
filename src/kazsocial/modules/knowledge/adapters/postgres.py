"""Knowledge in Postgres: kb_collections to kb_vectors and approved_answers.

Every statement names the tenant, and row security holds it too. A context
bound to a workspace reads that workspace and what is tenant-wide, and writes
its own workspace only. One with no workspace manages every collection, but its
search reads what is tenant-wide only. A collection whose workspace was deleted
keeps ``visibility = 'workspace'`` and so is searched by nobody.

Search reads a chunk only through its document's current version while the
document is indexed and its collection is not archived. So a replaced, removed,
expired or archived document stops being found in the transaction that says so.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Mapping
from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID, uuid4

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.text import fold
from kazsocial.modules.knowledge.ports import (
    AnswerState,
    ApprovedAnswer,
    ApprovedAnswerId,
    Chunk,
    ChunkId,
    ChunkingStrategy,
    Citation,
    CitationKind,
    Collection,
    CollectionId,
    DocumentFormat,
    DocumentId,
    DocumentRef,
    DocumentState,
    DocumentVersion,
    DocumentVersionId,
    IndexedItem,
    IndexedKind,
    IndexQuery,
    KnowledgeAudience,
    KnowledgeHit,
    KnowledgeIndexPort,
    KnowledgeSource,
    KnowledgeSourceId,
    KnowledgeStorePort,
    SearchMode,
    SourceKind,
    SyncReport,
)
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.privacy.ports import DataClass, DataSubject, ErasurePort, ErasureReport
from kazsocial.modules.security.ports import SecretRef, SecretRefId
from kazsocial.modules.tenancy.ports import PageOf, PageRequest

_PAGE_MOST = 200
_BATCH = 500
_QUOTE = 300

# The three workspace rules. Each takes the context's workspace.
_SEEN = "(cast(%s as uuid) is null or c.visibility = 'tenant' or c.workspace_id = %s)"
_OWNED = "(cast(%s as uuid) is null or (c.visibility = 'workspace' and c.workspace_id = %s))"
_SEARCHED = "(c.visibility = 'tenant' or c.workspace_id = %s)"

#: What may stand after an address without being part of it.
_AFTER_ADDRESS = ".,;:!?)]}،؛؟*_`|"
_REST = re.compile(r"[^\s<>\"']*")


def names_address(body: str, address: str) -> bool:
    """Whether *body* names exactly *address*, not a longer one that starts or ends with it."""
    for found in re.finditer(re.escape(address), body):
        before = body[found.start() - 1] if found.start() else " "
        rest = _REST.match(body, found.end()).group()  # type: ignore[union-attr]
        if not (before.isalnum() or before in "./-_=?&#@:%") and not rest.strip(_AFTER_ADDRESS):
            return True
    return False


_ARABIC = re.compile("[\u0621-\u064a]")
_ARTICLES = ("وال", "بال", "كال", "فال", "ال", "لل")


def _tsquery(terms: tuple[str, ...]) -> str:
    """Any of the folded terms, with the forms an Arabic article or an English plural hides.

    Only word characters reach the query text, so nothing in it is an operator.
    """
    forms: dict[str, None] = {}
    for term in terms:
        for word in re.findall(r"\w+", term):
            forms[word] = None
            if _ARABIC.search(word):
                stem = next(
                    (word[len(a):] for a in _ARTICLES if word.startswith(a) and len(word) - len(a) >= 2),
                    word)
                for start in ("", "ال", "وال", "بال", "لل", "و"):
                    forms[start + stem] = None
            elif len(word) > 3 and word.endswith("s"):
                forms[word[:-1]] = None
    return " | ".join(f"'{form}':*" if len(form) >= 3 else f"'{form}'" for form in forms)


def _missing(en: str, ar: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason="not_found")


def _size(page: PageRequest) -> tuple[int, int]:
    try:
        offset = int(page.cursor or 0)
    except ValueError:
        offset = -1
    if offset < 0:
        raise RefusedBeforeEffect("That page cursor is not one. مؤشر الصفحة غير صالح.", reason="bad_cursor")
    return offset, max(1, min(int(page.limit), _PAGE_MOST))


def _vector(values) -> str:
    return "[" + ",".join(repr(float(value)) for value in values) + "]"


def _collection(row: Mapping) -> Collection:
    return Collection(
        id=CollectionId(row["id"]), name=row["name"], audience=KnowledgeAudience(row["audience"]),
        description=row["description"] or "", workspace_id=row["workspace_id"],
        language=None if row["language"] == "both" else row["language"],
        chunking=ChunkingStrategy(row["chunking"]), embedding_model=row["embedding_model"] or "",
        default_expiry_days=row["default_expiry_days"], archived=row["archived"],
    )


def _document(row: Mapping) -> DocumentRef:
    return DocumentRef(
        id=DocumentId(row["id"]), collection_id=CollectionId(row["collection_id"]), title=row["title"],
        format=DocumentFormat(row["format"]), source_kind=SourceKind(row["source_kind"]),
        state=DocumentState(row["status"]), source_uri=row["source_url"], source_id=row["source_id"],
        language=row["language"], current_version=row["current_version"], expires_at=row["expires_at"],
        owner=row["owner_id"],
    )


def _answer(row: Mapping) -> ApprovedAnswer:
    return ApprovedAnswer(
        id=ApprovedAnswerId(row["id"]), questions=tuple(row["questions"]),
        answer=Bilingual(row["answer_en"], row["answer_ar"]), state=AnswerState(row["state"]),
        tags=tuple(row["tags"]), version=row["version"],
        approved_by=None if row["approved_by"] is None else MemberId(row["approved_by"]),
        approved_at=row["approved_at"], expires_at=row["valid_until"], collection_id=row["collection_id"],
    )


def _chunk_hit(row: Mapping) -> KnowledgeHit:
    audience = KnowledgeAudience(row["audience"])
    # Internal words inform an answer and are never offered as a quote.
    quote = row["body"][:_QUOTE] if audience is KnowledgeAudience.PUBLIC else ""
    cited = Citation(
        CitationKind.KNOWLEDGE_CHUNK, str(row["id"]), title=row["title"], quote=quote,
        url=row["source_url"], version=row["version"])
    return KnowledgeHit(
        IndexedKind.CHUNK, row["id"], row["body"], float(row["score"]), cited, audience,
        DocumentId(row["document_id"]))


def _answer_hit(row: Mapping, asked: str) -> KnowledgeHit:
    text = row["answer_ar"] if _ARABIC.search(asked) else row["answer_en"]
    cited = Citation(
        CitationKind.APPROVED_ANSWER, str(row["id"]), title=row["questions"][0], quote=text[:_QUOTE],
        version=row["version"])
    return KnowledgeHit(
        IndexedKind.APPROVED_ANSWER, row["id"], text, float(row["score"]), cited, KnowledgeAudience.PUBLIC)


class PostgresKnowledgeStore(Adapter, KnowledgeStorePort, KnowledgeIndexPort, ErasurePort):
    """Knowledge in Postgres.

    kb_collections, kb_documents, kb_document_versions, kb_chunks, kb_vectors (pgvector) and
    approved_answers, with full-text on folded text; also the knowledge area's ErasurePort.
    """

    option_id = "knowledge.store.postgres"

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The knowledge store needs a database. متجر المعرفة يحتاج قاعدة بيانات.")
        return database

    async def _run(self, ctx: Context, work):
        return await self._database().transaction(ctx, work)

    async def _collection_row(self, session, ctx: Context, collection_id, rule: str) -> Mapping:
        ws = ctx.workspace_id
        row = await session.fetch_one(
            "select c.* from kb_collections c where c.tenant_id = %s and c.id = %s and " + rule,
            (ctx.tenant_id, collection_id, ws, ws))
        if row is None:
            raise _missing("The collection is not there.", "المجموعة غير موجودة.")
        return row

    async def _document_row(self, session, ctx: Context, document_id, rule: str) -> Mapping:
        ws = ctx.workspace_id
        row = await session.fetch_one(
            "select d.* from kb_documents d join kb_collections c "
            "on c.tenant_id = d.tenant_id and c.id = d.collection_id "
            "where d.tenant_id = %s and d.id = %s and " + rule,
            (ctx.tenant_id, document_id, ws, ws))
        if row is None:
            raise _missing("The document is not there.", "المستند غير موجود.")
        return row

    async def _version_row(self, session, ctx: Context, version_id, rule: str) -> Mapping:
        row = await session.fetch_one(
            "select document_id from kb_document_versions where tenant_id = %s and id = %s",
            (ctx.tenant_id, version_id))
        if row is None:
            raise _missing("The version is not there.", "الإصدار غير موجود.")
        await self._document_row(session, ctx, row["document_id"], rule)
        return row

    # -- collections --------------------------------------------------------

    async def collections(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[Collection, ...]:
        async def work(session):
            ws = ctx.workspace_id
            rows = await session.fetch_all(
                "select c.* from kb_collections c where c.tenant_id = %s and " + _SEEN
                + " and (cast(%s as uuid) is null or c.visibility = 'tenant' or c.workspace_id = %s) "
                "order by c.name, c.id",
                (ctx.tenant_id, ws, ws, workspace_id, workspace_id))
            return tuple(_collection(row) for row in rows)

        return await self._run(ctx, work)

    async def save_collection(self, ctx: Context, collection: Collection) -> CollectionId:
        if ctx.workspace_id is not None and collection.workspace_id != ctx.workspace_id:
            raise RefusedBeforeEffect(
                "A workspace changes its own collections only. تغيّر مساحة العمل مجموعاتها فقط.",
                reason="other_workspace")

        async def work(session):
            found = await session.fetch_one(
                "select id from kb_collections where tenant_id = %s and id = %s",
                (ctx.tenant_id, collection.id))
            if found is not None:
                await self._collection_row(session, ctx, collection.id, _OWNED)
            await session.execute(
                "insert into kb_collections (id, tenant_id, workspace_id, name, description, language, "
                "visibility, audience, chunking, default_expiry_days, archived, embedding_model) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set workspace_id = excluded.workspace_id, name = excluded.name, "
                "description = excluded.description, language = excluded.language, "
                "visibility = excluded.visibility, audience = excluded.audience, "
                "chunking = excluded.chunking, default_expiry_days = excluded.default_expiry_days, "
                "archived = excluded.archived, embedding_model = excluded.embedding_model",
                (collection.id, ctx.tenant_id, collection.workspace_id, collection.name,
                 collection.description or None,
                 collection.language if collection.language in ("en", "ar") else "both",
                 "tenant" if collection.workspace_id is None else "workspace",
                 collection.audience.value, collection.chunking.value, collection.default_expiry_days,
                 collection.archived, collection.embedding_model or None))
            return collection.id

        return await self._run(ctx, work)

    async def archive_collection(self, ctx: Context, collection_id: CollectionId) -> None:
        async def work(session):
            ws = ctx.workspace_id
            changed = await session.execute(
                "update kb_collections c set archived = true where c.tenant_id = %s and c.id = %s and "
                + _OWNED, (ctx.tenant_id, collection_id, ws, ws))
            if not changed:
                raise _missing("The collection is not there.", "المجموعة غير موجودة.")

        await self._run(ctx, work)

    # -- documents and versions ---------------------------------------------

    async def documents(
        self, ctx: Context, collection_id: CollectionId, state: DocumentState | None, page: PageRequest
    ) -> PageOf[DocumentRef]:
        offset, size = _size(page)
        wanted = None if state is None else state.value

        async def work(session):
            ws = ctx.workspace_id
            rows = await session.fetch_all(
                "select d.* from kb_documents d join kb_collections c "
                "on c.tenant_id = d.tenant_id and c.id = d.collection_id "
                "where d.tenant_id = %s and d.collection_id = %s "
                "and (cast(%s as text) is null or d.status = %s) and " + _SEEN
                + " order by d.created_at desc, d.id desc offset %s limit %s",
                (ctx.tenant_id, collection_id, wanted, wanted, ws, ws, offset, size + 1))
            return [_document(row) for row in rows]

        found = await self._run(ctx, work)
        return PageOf(tuple(found[:size]), str(offset + size) if len(found) > size else None)

    async def document(self, ctx: Context, document_id: DocumentId) -> DocumentRef:
        async def work(session):
            return _document(await self._document_row(session, ctx, document_id, _SEEN))

        return await self._run(ctx, work)

    async def save_document(self, ctx: Context, document: DocumentRef) -> DocumentId:
        uploader = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None

        async def work(session):
            await self._collection_row(session, ctx, document.collection_id, _OWNED)
            found = await session.fetch_one(
                "select id from kb_documents where tenant_id = %s and id = %s",
                (ctx.tenant_id, document.id))
            if found is not None:
                await self._document_row(session, ctx, document.id, _OWNED)
            await session.execute(
                "insert into kb_documents (id, tenant_id, collection_id, title, source_kind, format, "
                "source_id, source_url, language, status, expires_at, owner_id, current_version, "
                "uploaded_by) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set collection_id = excluded.collection_id, "
                "title = excluded.title, source_kind = excluded.source_kind, format = excluded.format, "
                "source_id = excluded.source_id, source_url = excluded.source_url, "
                "language = excluded.language, status = excluded.status, expires_at = excluded.expires_at, "
                "owner_id = excluded.owner_id, current_version = excluded.current_version, "
                "error_code = case when excluded.status in ('failed', 'quarantined') "
                "then kb_documents.error_code else null end",
                (document.id, ctx.tenant_id, document.collection_id, document.title,
                 document.source_kind.value, document.format.value, document.source_id, document.source_uri,
                 document.language, document.state.value, document.expires_at, document.owner,
                 document.current_version, uploader))
            return document.id

        return await self._run(ctx, work)

    async def add_version(self, ctx: Context, version: DocumentVersion) -> DocumentVersionId:
        async def work(session):
            await self._document_row(session, ctx, version.document_id, _OWNED)
            await session.execute(
                "insert into kb_document_versions (id, tenant_id, document_id, version, sha256, media_key, "
                "mime_type, created_by, note, created_at) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (version.id, ctx.tenant_id, version.document_id, version.version, version.checksum,
                 version.media.key, version.media.mime_type, version.created_by, version.note,
                 version.created_at))
            return version.id

        return await self._run(ctx, work)

    async def versions(self, ctx: Context, document_id: DocumentId) -> tuple[DocumentVersion, ...]:
        async def work(session):
            await self._document_row(session, ctx, document_id, _SEEN)
            rows = await session.fetch_all(
                "select * from kb_document_versions where tenant_id = %s and document_id = %s "
                "order by version desc", (ctx.tenant_id, document_id))
            return tuple(
                DocumentVersion(
                    id=DocumentVersionId(row["id"]), document_id=DocumentId(row["document_id"]),
                    version=row["version"], media=MediaRef(row["media_key"], row["mime_type"]),
                    checksum=row["sha256"], created_at=row["created_at"], created_by=row["created_by"],
                    note=row["note"])
                for row in rows)

        return await self._run(ctx, work)

    async def set_state(
        self, ctx: Context, document_id: DocumentId, state: DocumentState, detail: str
    ) -> None:
        said = detail[:_QUOTE] if state in (DocumentState.FAILED, DocumentState.QUARANTINED) else None

        async def work(session):
            await self._document_row(session, ctx, document_id, _OWNED)
            await session.execute(
                "update kb_documents set status = %s, error_code = %s where tenant_id = %s and id = %s",
                (state.value, said, ctx.tenant_id, document_id))

        await self._run(ctx, work)

    async def save_chunks(self, ctx: Context, chunks: tuple[Chunk, ...]) -> None:
        if not chunks:
            return
        version_id = chunks[0].version_id
        if any(chunk.version_id != version_id for chunk in chunks):
            raise RefusedBeforeEffect(
                "Chunks of one version at a time. مقاطع إصدار واحد في كل مرة.", reason="mixed_versions")

        async def work(session):
            owner = (await self._version_row(session, ctx, version_id, _OWNED))["document_id"]
            # The version's chunks are replaced whole, and their vectors go with them.
            await session.execute(
                "delete from kb_chunks where tenant_id = %s and document_version_id = %s",
                (ctx.tenant_id, version_id))
            rows = [
                (chunk.id, ctx.tenant_id, owner, version_id, chunk.ordinal, chunk.text,
                 fold(" ".join((*chunk.heading_path, chunk.text))), chunk.language, chunk.tokens,
                 chunk.page, list(chunk.heading_path))
                for chunk in chunks
            ]
            for at in range(0, len(rows), _BATCH):
                await session.execute_many(
                    "insert into kb_chunks (id, tenant_id, document_id, document_version_id, seq, body, "
                    "body_folded, language, token_count, page, heading_path) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", rows[at:at + _BATCH])

        await self._run(ctx, work)

    async def chunks(self, ctx: Context, version_id: DocumentVersionId) -> tuple[Chunk, ...]:
        async def work(session):
            await self._version_row(session, ctx, version_id, _SEEN)
            rows = await session.fetch_all(
                "select * from kb_chunks where tenant_id = %s and document_version_id = %s order by seq",
                (ctx.tenant_id, version_id))
            return tuple(
                Chunk(
                    id=ChunkId(row["id"]), document_id=DocumentId(row["document_id"]),
                    version_id=DocumentVersionId(row["document_version_id"]), ordinal=row["seq"],
                    text=row["body"], heading_path=tuple(row["heading_path"]), page=row["page"],
                    language=row["language"], tokens=row["token_count"] or 0)
                for row in rows)

        return await self._run(ctx, work)

    async def document_stamp(self, ctx: Context, document_id: DocumentId) -> datetime:
        async def work(session):
            return (await self._document_row(session, ctx, document_id, _SEEN))["updated_at"]

        return await self._run(ctx, work)

    async def delete_document(
        self, ctx: Context, document_id: DocumentId, version: datetime | None = None,
    ) -> None:
        async def work(session):
            await self._document_row(session, ctx, document_id, _OWNED)
            if version is not None and version != await session.fetch_value(
                "select updated_at from kb_documents where tenant_id = %s and id = %s for update",
                (ctx.tenant_id, document_id),
            ):
                raise RefusedBeforeEffect(
                    "It changed since you read it. تغيّر بعد أن قرأته.", reason="version")
            await session.execute(
                "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, '{}'::jsonb, %s)",
                (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, ctx.workspace_id,
                 "knowledge.document.removed", "kb_document", str(document_id), ctx.trace_id))
            # Versions, chunks and vectors go with it, by their foreign keys.
            await session.execute(
                "delete from kb_documents where tenant_id = %s and id = %s", (ctx.tenant_id, document_id))

        await self._run(ctx, work)

    async def files_to_remove(self, ctx: Context, limit: int) -> tuple[str, ...]:
        async def work(session):
            # Touching the rows sends one that keeps failing to the back of the line.
            rows = await session.fetch_all(
                "update kb_file_deletions set updated_at = now() where tenant_id = %s and id in ("
                "select q.id from kb_file_deletions q where q.tenant_id = %s and not exists ("
                "select 1 from kb_document_versions v where v.tenant_id = q.tenant_id "
                "and v.media_key = q.media_key) order by q.updated_at, q.id limit %s) "
                "returning media_key", (ctx.tenant_id, ctx.tenant_id, max(0, limit)))
            return tuple(row["media_key"] for row in rows)

        return await self._run(ctx, work)

    async def file_gone(self, ctx: Context, media_key: str) -> None:
        async def work(session):
            await session.execute(
                "delete from kb_file_deletions where tenant_id = %s and media_key = %s",
                (ctx.tenant_id, media_key))

        await self._run(ctx, work)

    async def expiring(self, ctx: Context, before: datetime) -> tuple[DocumentRef, ...]:
        async def work(session):
            ws = ctx.workspace_id
            rows = await session.fetch_all(
                "select d.* from kb_documents d join kb_collections c "
                "on c.tenant_id = d.tenant_id and c.id = d.collection_id "
                "where d.tenant_id = %s and d.expires_at <= %s "
                "and d.status not in ('expired', 'archived') and " + _SEEN
                + " order by d.expires_at, d.id limit 1000", (ctx.tenant_id, before, ws, ws))
            return tuple(_document(row) for row in rows)

        return await self._run(ctx, work)

    # -- approved answers ----------------------------------------------------

    async def approved_answers(
        self, ctx: Context, state: AnswerState | None, page: PageRequest
    ) -> PageOf[ApprovedAnswer]:
        offset, size = _size(page)
        wanted = None if state is None else state.value

        async def work(session):
            ws = ctx.workspace_id
            rows = await session.fetch_all(
                "select * from approved_answers where tenant_id = %s "
                "and (cast(%s as text) is null or state = %s) "
                "and (cast(%s as uuid) is null or workspace_id is null or workspace_id = %s) "
                "order by created_at desc, id desc offset %s limit %s",
                (ctx.tenant_id, wanted, wanted, ws, ws, offset, size + 1))
            return [_answer(row) for row in rows]

        found = await self._run(ctx, work)
        return PageOf(tuple(found[:size]), str(offset + size) if len(found) > size else None)

    async def save_approved_answer(self, ctx: Context, answer: ApprovedAnswer) -> ApprovedAnswerId:
        async def work(session):
            found = await session.fetch_one(
                "select workspace_id from approved_answers where tenant_id = %s and id = %s",
                (ctx.tenant_id, answer.id))
            if found is not None and ctx.workspace_id not in (None, found["workspace_id"]):
                raise _missing("The answer is not there.", "الإجابة غير موجودة.")
            if answer.collection_id is not None:
                await self._collection_row(session, ctx, answer.collection_id, _SEEN)
            await session.execute(
                "insert into approved_answers (id, tenant_id, workspace_id, questions, questions_folded, "
                "answer_en, answer_ar, tags, approved_by, approved_at, valid_until, state, version, "
                "collection_id) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set questions = excluded.questions, "
                "questions_folded = excluded.questions_folded, answer_en = excluded.answer_en, "
                "answer_ar = excluded.answer_ar, tags = excluded.tags, approved_by = excluded.approved_by, "
                "approved_at = excluded.approved_at, valid_until = excluded.valid_until, "
                "state = excluded.state, version = excluded.version, "
                "collection_id = excluded.collection_id",
                (answer.id, ctx.tenant_id, ctx.workspace_id, list(answer.questions),
                 [fold(question) for question in answer.questions], answer.answer.en, answer.answer.ar,
                 list(answer.tags), answer.approved_by, answer.approved_at, answer.expires_at,
                 answer.state.value, answer.version, answer.collection_id))
            return answer.id

        return await self._run(ctx, work)

    # -- sources -------------------------------------------------------------

    async def sources(self, ctx: Context, collection_id: CollectionId | None) -> tuple[KnowledgeSource, ...]:
        async def work(session):
            ws = ctx.workspace_id
            rows = await session.fetch_all(
                "select s.* from kb_sources s join kb_collections c "
                "on c.tenant_id = s.tenant_id and c.id = s.collection_id "
                "where s.tenant_id = %s and (cast(%s as uuid) is null or s.collection_id = %s) and " + _SEEN
                + " order by s.created_at, s.id",
                (ctx.tenant_id, collection_id, collection_id, ws, ws))
            return tuple(
                KnowledgeSource(
                    id=KnowledgeSourceId(row["id"]), collection_id=CollectionId(row["collection_id"]),
                    kind=SourceKind(row["kind"]), uri=row["uri"],
                    secret_ref=None if row["secret_ref_id"] is None
                    else SecretRef(SecretRefId(row["secret_ref_id"])),
                    include=tuple(row["include"]), exclude=tuple(row["exclude"]),
                    sync_every_minutes=row["sync_every_minutes"], cursor=row["cursor"],
                    max_items=row["max_items"])
                for row in rows)

        return await self._run(ctx, work)

    async def save_source(self, ctx: Context, source: KnowledgeSource) -> KnowledgeSourceId:
        # A sign-in belongs in the vault, never in an address.
        if "@" in re.split(r"[/?#]", source.uri.partition("://")[2])[0]:
            raise RefusedBeforeEffect(
                "Keep the sign-in in the vault, not in the address. "
                "احفظ بيانات الدخول في الخزنة لا في العنوان.", reason="secret_in_address")
        if source.sync_every_minutes is not None and source.sync_every_minutes < 5:
            raise RefusedBeforeEffect(
                "Sync at most every five minutes. المزامنة كل خمس دقائق على الأكثر.", reason="too_often")

        async def work(session):
            await self._collection_row(session, ctx, source.collection_id, _OWNED)
            found = await session.fetch_one(
                "select collection_id from kb_sources where tenant_id = %s and id = %s",
                (ctx.tenant_id, source.id))
            if found is not None:
                await self._collection_row(session, ctx, found["collection_id"], _OWNED)
            await session.execute(
                "insert into kb_sources (id, tenant_id, collection_id, kind, uri, secret_ref_id, include, "
                "exclude, sync_every_minutes, cursor, max_items) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (id) do update set collection_id = excluded.collection_id, "
                "kind = excluded.kind, "
                "uri = excluded.uri, secret_ref_id = excluded.secret_ref_id, include = excluded.include, "
                "exclude = excluded.exclude, sync_every_minutes = excluded.sync_every_minutes, "
                "cursor = excluded.cursor, max_items = excluded.max_items",
                (source.id, ctx.tenant_id, source.collection_id, source.kind.value, source.uri,
                 None if source.secret_ref is None else source.secret_ref.id, list(source.include),
                 list(source.exclude), source.sync_every_minutes, source.cursor, source.max_items))
            return source.id

        return await self._run(ctx, work)

    async def record_sync(self, ctx: Context, report: SyncReport) -> None:
        async def work(session):
            found = await session.fetch_one(
                "select collection_id from kb_sources where tenant_id = %s and id = %s",
                (ctx.tenant_id, report.source_id))
            if found is None:
                raise _missing("The source is not there.", "المصدر غير موجود.")
            await self._collection_row(session, ctx, found["collection_id"], _OWNED)
            changed = report.added + report.updated + report.removed
            status = "succeeded" if not report.failed else "partial" if changed else "failed"
            await session.execute(
                "insert into kb_sync_runs (id, tenant_id, source_id, status, started_at, finished_at, "
                "items_seen, items_added, items_updated, items_removed) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (uuid4(), ctx.tenant_id, report.source_id, status, report.finished_at, report.finished_at,
                 changed + report.failed, report.added, report.updated, report.removed))
            await session.execute(
                "update kb_sources set last_synced_at = %s, last_error_code = %s "
                "where tenant_id = %s and id = %s",
                (report.finished_at, "sync_failed" if report.failed else None,
                 ctx.tenant_id, report.source_id))

        await self._run(ctx, work)

    # -- the index -----------------------------------------------------------

    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        # Words are searched in the rows themselves. Only a chunk's vector is kept apart.
        wanted = [i for i in items or () if i.kind is IndexedKind.CHUNK and i.vector]
        if not wanted:
            return

        async def work(session):
            ws = ctx.workspace_id
            for item in wanted:
                await session.execute(
                    "insert into kb_vectors (id, tenant_id, chunk_id, model, dimensions, embedding) "
                    "select %s, ch.tenant_id, ch.id, %s, %s, %s::vector from kb_chunks ch "
                    "join kb_documents d on d.tenant_id = ch.tenant_id and d.id = ch.document_id "
                    "join kb_collections c on c.tenant_id = d.tenant_id and c.id = d.collection_id "
                    "where ch.tenant_id = %s and ch.id = %s and " + _OWNED
                    + " on conflict (tenant_id, chunk_id, model) do update "
                    "set embedding = excluded.embedding, dimensions = excluded.dimensions",
                    (uuid4(), item.embedding_model, len(item.vector), _vector(item.vector),
                     ctx.tenant_id, item.id, ws, ws))

        await self._run(ctx, work)

    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        wanted = list(ids or ())
        if not wanted:
            return 0

        async def work(session):
            ws = ctx.workspace_id
            chunks = await session.execute(
                "delete from kb_chunks ch using kb_documents d, kb_collections c "
                "where ch.tenant_id = %s and ch.id = any(%s) and d.tenant_id = ch.tenant_id "
                "and d.id = ch.document_id and c.tenant_id = d.tenant_id and c.id = d.collection_id and "
                + _OWNED, (ctx.tenant_id, wanted, ws, ws))
            answers = await session.execute(
                "update approved_answers set state = 'retired' where tenant_id = %s and id = any(%s) "
                "and state <> 'retired' and (cast(%s as uuid) is null or workspace_id = %s)",
                (ctx.tenant_id, wanted, ws, ws))
            return chunks + answers

        return await self._run(ctx, work)

    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        if not isinstance(query, IndexQuery) or not query.audiences or query.limit < 1:
            return ()
        words = _tsquery(query.folded_terms)
        now = query.as_of or datetime.now(timezone.utc)
        vector = None
        if query.vector and query.mode is not SearchMode.FULL_TEXT:
            vector = _vector(query.vector)
        limit = min(query.limit, _PAGE_MOST)
        audiences = sorted(a.value for a in query.audiences)
        among = list(query.collection_ids)

        columns = "ch.id, ch.body, ch.document_id, d.title, d.source_url, v.version, c.audience"
        tables = (
            "kb_chunks ch join kb_document_versions v on v.tenant_id = ch.tenant_id "
            "and v.id = ch.document_version_id and v.document_id = ch.document_id "
            "join kb_documents d on d.tenant_id = v.tenant_id and d.id = v.document_id "
            "and d.current_version = v.version "
            "join kb_collections c on c.tenant_id = d.tenant_id and c.id = d.collection_id")
        live = (
            "(d.status = 'indexed' or (%s and d.status = 'expired')) "
            "and (%s or d.expires_at is null or d.expires_at > %s) "
            "and not c.archived and c.audience = any(%s) and " + _SEARCHED)
        live_args: list = [query.include_expired, query.include_expired, now, audiences, ctx.workspace_id]
        if among:
            live += " and c.id = any(%s)"
            live_args.append(among)
        if query.language:
            live += " and (ch.language is null or ch.language = %s)"
            live_args.append(query.language)

        async def work(session):
            by_words: list[tuple[float, int, KnowledgeHit]] = []
            by_meaning: list[KnowledgeHit] = []
            chunked = IndexedKind.CHUNK in query.kinds
            if words and chunked:
                rows = await session.fetch_all(
                    "select " + columns + ", ts_rank(to_tsvector('simple', ch.body_folded), q) as score from "
                    + tables + " cross join to_tsquery('simple', %s) as q "
                    "where ch.tenant_id = %s and " + live
                    + " and to_tsvector('simple', ch.body_folded) @@ q order by score desc, ch.id limit %s",
                    (words, ctx.tenant_id, *live_args, limit))
                by_words.extend((float(r["score"]), 1, _chunk_hit(r)) for r in rows)
            if words and IndexedKind.APPROVED_ANSWER in query.kinds:
                narrowed = " and a.collection_id = any(%s)" if among else ""
                rows = await session.fetch_all(
                    "select a.id, a.questions, a.answer_en, a.answer_ar, a.version, "
                    "ts_rank(to_tsvector('simple', array_to_string(a.questions_folded, ' ')), q) as score "
                    "from approved_answers a left join kb_collections c "
                    "on c.tenant_id = a.tenant_id and c.id = a.collection_id "
                    "cross join to_tsquery('simple', %s) as q "
                    "where a.tenant_id = %s and a.state = 'approved' "
                    "and (a.valid_until is null or a.valid_until > %s) "
                    "and (a.workspace_id is null or a.workspace_id = %s) "
                    # An answer in no collection is signed off to be said, so it is public.
                    "and ((a.collection_id is null and %s) or (not c.archived and c.audience = any(%s) "
                    "and " + _SEARCHED + ")) "
                    "and to_tsvector('simple', array_to_string(a.questions_folded, ' ')) @@ q" + narrowed
                    + " order by score desc, a.id limit %s",
                    (words, ctx.tenant_id, now, ctx.workspace_id,
                     KnowledgeAudience.PUBLIC.value in audiences, audiences, ctx.workspace_id,
                     *([among] if among else []), limit))
                by_words.extend((float(r["score"]), 0, _answer_hit(r, query.text)) for r in rows)
            if vector and chunked:
                # Only vectors of one model are compared: the one written last with these dimensions.
                rows = await session.fetch_all(
                    "select " + columns + ", 1 - (vec.embedding <=> %s::vector) as score from "
                    + tables + " join kb_vectors vec on vec.tenant_id = ch.tenant_id "
                    "and vec.chunk_id = ch.id "
                    "where ch.tenant_id = %s and vec.dimensions = %s and vec.model = ("
                    "select m.model from kb_vectors m where m.tenant_id = %s and m.dimensions = %s "
                    "order by m.updated_at desc, m.id desc limit 1) and " + live
                    + " order by vec.embedding <=> %s::vector, ch.id limit %s",
                    (vector, ctx.tenant_id, len(query.vector), ctx.tenant_id, len(query.vector), *live_args,
                     vector, limit))
                by_meaning.extend(_chunk_hit(r) for r in rows)
            by_words.sort(key=lambda found: (-found[0], found[1]))
            return [hit for _, _, hit in by_words], by_meaning

        # Reciprocal rank fusion: the two lists' scores are not on one scale.
        scores: dict[tuple[IndexedKind, UUID], float] = {}
        held: dict[tuple[IndexedKind, UUID], KnowledgeHit] = {}
        for ranked in await self._run(ctx, work):
            for rank, hit in enumerate(ranked):
                key = (hit.kind, hit.id)
                scores[key] = scores.get(key, 0.0) + 1.0 / (61 + rank)
                held[key] = hit
        best = sorted(scores, key=lambda key: -scores[key])[:limit]
        return tuple(replace(held[key], score=scores[key]) for key in best)

    async def holds_address(self, ctx: Context, address: str) -> bool:
        """Whether a live public document or approved answer names exactly *address*.

        The link check asks this of an address the agent wrote.
        """
        if not address:
            return False
        ws = ctx.workspace_id
        now = datetime.now(timezone.utc)

        async def work(session):
            return await session.fetch_all(
                "select ch.body as body from kb_chunks ch "
                "join kb_document_versions v on v.tenant_id = ch.tenant_id "
                "and v.id = ch.document_version_id and v.document_id = ch.document_id "
                "join kb_documents d on d.tenant_id = v.tenant_id and d.id = v.document_id "
                "and d.current_version = v.version "
                "join kb_collections c on c.tenant_id = d.tenant_id and c.id = d.collection_id "
                "where ch.tenant_id = %s and d.status = 'indexed' "
                "and (d.expires_at is null or d.expires_at > %s) "
                "and not c.archived and c.audience = 'public' and " + _SEARCHED
                + " and strpos(ch.body, %s) > 0 "
                "union all "
                "select a.answer_en || ' ' || a.answer_ar from approved_answers a "
                "left join kb_collections c on c.tenant_id = a.tenant_id and c.id = a.collection_id "
                "where a.tenant_id = %s and a.state = 'approved' "
                "and (a.valid_until is null or a.valid_until > %s) "
                "and (a.workspace_id is null or a.workspace_id = %s) "
                "and (a.collection_id is null or (not c.archived and c.audience = 'public' and "
                + _SEARCHED + ")) "
                "and strpos(a.answer_en || ' ' || a.answer_ar, %s) > 0 limit 50",
                (ctx.tenant_id, now, ws, address, ctx.tenant_id, now, ws, ws, address))

        rows = await self._run(ctx, work)
        return any(names_address(str(row["body"]), address) for row in rows)

    # -- privacy -------------------------------------------------------------
    # The table register marks no knowledge table as holding a person's data: this
    # is the organisation's own words, and no row is keyed to a subject.

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        return []

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        async def nothing() -> AsyncIterator[bytes]:
            return
            yield b""  # makes this an async generator

        return nothing()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        return []

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return 0

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return 0

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        if data_class is not DataClass.KNOWLEDGE:
            return ErasureReport(data_class, "kb_documents", 0)

        async def work(session):
            ws = ctx.workspace_id
            return await session.execute(
                "delete from kb_documents d using kb_collections c where d.tenant_id = %s "
                "and c.tenant_id = d.tenant_id and c.id = d.collection_id and d.updated_at < %s and "
                + _OWNED, (ctx.tenant_id, before, ws, ws))

        return ErasureReport(data_class, "kb_documents", await self._run(ctx, work))

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["kb_documents", "kb_document_versions", "kb_chunks", "kb_vectors"]
