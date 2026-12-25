"""Ingestion: files, web pages, sitemaps and connectors, into versions, chunks and vectors.

Every file is scanned for malware before it is opened (the objects area),
parsed, cut into chunks, embedded on the tenant's embeddings route, and
indexed. Web pages are read only through the pinned fetch. What a document
says is outside text.

A version becomes the one that is searched in a single last step, so a file
that cannot be read leaves what was there before in place. A document is
indexed by words without an embedding model: nothing from a restricted
collection, or from one that names a model of its own, is sent to be embedded.

Sitemaps, connector sync and OCR are not wired. There is no parsing sandbox
yet: the wired parsers run in this process.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4, uuid5

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.text import fold
from kazsocial.modules.models.ports import LanguageDetectorPort
from kazsocial.modules.knowledge.ports import (
    Chunk,
    ChunkId,
    ChunkingStrategy,
    Collection,
    CollectionId,
    DocumentFormat,
    DocumentId,
    DocumentParserPort,
    DocumentRef,
    DocumentState,
    DocumentVersion,
    DocumentVersionId,
    IndexedItem,
    IndexedKind,
    KnowledgeAudience,
    KnowledgeConnectorPort,
    KnowledgeIndexPort,
    KnowledgeSourceId,
    KnowledgeStorePort,
    OcrPort,
    OcrResult,
    ParsedDocument,
    SourceKind,
    SyncReport,
)
from kazsocial.modules.models.ports import EmbeddingPort, EmbeddingPurpose, EmbeddingRequest, MediaRef
from kazsocial.modules.storage.ports import MalwareScannerPort, ObjectStorePort, PutOptions, ScanStatus
from kazsocial.modules.security.ports import UrlReaderPort
from kazsocial.modules.tenancy.ports import PageRequest

#: The largest file taken, page imported, chunk and number of chunks of one version.
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGE_CHARS = 1_000_000
CHUNK_CHARS = 1200
MAX_CHUNKS = 2000
_EMBED_BATCH = 64

#: The strategies that cut, and where each one starts in the levels below.
_STRATEGIES = {
    ChunkingStrategy.STRUCTURE: 0,
    ChunkingStrategy.TABLE_ROWS: 1,
    ChunkingStrategy.SENTENCES: 2,
    ChunkingStrategy.FIXED_TOKENS: 3,
}
#: Paragraphs, lines, sentences, words: how a long text is split, and joined again.
_LEVELS = (
    (r"\n\s*\n", "\n\n"), (r"\n", "\n"), (r"(?<=[.!?؟۔])\s+", " "), (r"\s+", " "))

_ARABIC = re.compile("[\u0621-\u064a]")
_LATIN = re.compile("[A-Za-z]")


def _cut(text: str, level: int) -> list[str]:
    """*text* in pieces of at most ``CHUNK_CHARS``, split as gently as it allows."""
    text = text.strip()
    if len(text) <= CHUNK_CHARS:
        return [text] if text else []
    if level >= len(_LEVELS):
        return [text[at:at + CHUNK_CHARS] for at in range(0, len(text), CHUNK_CHARS)]
    pattern, joiner = _LEVELS[level]
    out: list[str] = []
    held = ""
    for part in re.split(pattern, text):
        for piece in _cut(part, level + 1):
            if held and len(held) + len(joiner) + len(piece) > CHUNK_CHARS:
                out.append(held)
                held = ""
            held = held + joiner + piece if held else piece
    if held:
        out.append(held)
    return out


def _language(text: str) -> str | None:
    arabic, latin = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    if not arabic and not latin:
        return None
    return "ar" if arabic >= latin else "en"


def _refused(en: str, ar: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason=reason)


def _not_clean() -> RefusedBeforeEffect:
    return _refused("The file was not scanned clean.", "لم يثبت خلو الملف من البرمجيات الخبيثة.",
                    "not_scanned_clean")


class IngestService:
    """Brings documents in and keeps them searchable."""

    def __init__(
        self,
        store: KnowledgeStorePort,
        index: KnowledgeIndexPort,
        parsers: Mapping[DocumentFormat, DocumentParserPort],
        ocr: OcrPort,
        reader: UrlReaderPort,
        connectors: Mapping[SourceKind, KnowledgeConnectorPort],
        embeddings: EmbeddingPort,
        language: LanguageDetectorPort,
        scanner: MalwareScannerPort,
        objects: ObjectStorePort,
    ) -> None:
        self._store = store
        self._index = index
        self._parsers = parsers
        self._ocr = ocr
        self._reader = reader
        self._connectors = connectors
        self._embeddings = embeddings
        self._language = language
        self._scanner = scanner
        self._objects = objects

    async def upload(
        self, ctx: Context, collection_id: CollectionId, media: MediaRef, title: str, format: DocumentFormat
    ) -> DocumentId:
        """Add an uploaded file as a new document, or a new version of the same file.

        The same file is the collection's upload with the same title and format.
        """
        collection = await self._open(ctx, collection_id, format)
        data = await self._bytes(ctx, media)
        wanted = fold(title)
        if not wanted:
            raise _refused("Give the document a title.", "اكتب عنوانًا للمستند.", "no_title")
        existing = await self._find(
            ctx, collection_id,
            lambda d: d.source_kind is SourceKind.UPLOAD and d.format is format and fold(d.title) == wanted)
        checksum = hashlib.sha256(data).hexdigest()
        if await self._unchanged(ctx, existing, checksum):
            return existing.id
        document = existing or self._new(
            collection, title.strip(), format, SourceKind.UPLOAD, None)
        return await self._take(ctx, collection, document, existing is None, media, data, checksum)

    async def scan(self, ctx: Context, media: MediaRef) -> bool:
        """Whether a file is clean; an infected or unscanned file is quarantined, never opened."""
        return await self._clean(ctx, await self._bytes(ctx, media))

    async def import_page(self, ctx: Context, collection_id: CollectionId, url: str) -> DocumentId:
        """Import one web page through the pinned fetch."""
        collection = await self._open(ctx, collection_id, DocumentFormat.TXT)
        asked = urlsplit(url)
        if asked.scheme not in ("http", "https") or not asked.hostname or "@" in asked.netloc:
            raise _refused("Give a web address with no sign-in in it.",
                           "اكتب عنوان ويب لا يحمل بيانات دخول.", "bad_address")
        page = await self._reader.read_url(ctx, url, MAX_PAGE_CHARS + 1)
        if not 200 <= page.status < 300 or not page.text.strip():
            raise _refused("The page could not be read.", "تعذّرت قراءة الصفحة.", "page_not_read")
        if len(page.text) > MAX_PAGE_CHARS:
            raise _refused("The page is too large.", "الصفحة أكبر من المسموح.", "too_large")
        final = urlsplit(page.final_url)
        address = urlunsplit(
            (final.scheme, final.netloc.rpartition("@")[2], final.path, final.query, ""))
        data = page.text.replace("\x00", " ").encode("utf-8")
        checksum = hashlib.sha256(data).hexdigest()
        existing = await self._find(
            ctx, collection_id,
            lambda d: d.source_kind is SourceKind.WEB_PAGE and d.source_uri == address)
        if await self._unchanged(ctx, existing, checksum):
            return existing.id
        media = MediaRef(f"knowledge/{uuid4()}.txt", "text/plain")
        await self._objects.put(ctx, media.key, data, PutOptions(content_type="text/plain"))
        document = existing or self._new(
            collection, page.title.strip() or address, DocumentFormat.TXT, SourceKind.WEB_PAGE, address)
        return await self._take(ctx, collection, document, existing is None, media, data, checksum)

    async def crawl_sitemap(
        self, ctx: Context, collection_id: CollectionId, sitemap_url: str, limit: int
    ) -> tuple[DocumentId, ...]:
        """Import the pages a sitemap lists, within the limit, robots rules respected."""
        not_wired("knowledge.ingest.sitemap")

    async def sync_source(self, ctx: Context, source_id: KnowledgeSourceId) -> SyncReport:
        """Bring a connector's changes in, and remove what it deleted."""
        not_wired("knowledge.ingest.sync")

    async def new_version(self, ctx: Context, document_id: DocumentId, media: MediaRef) -> DocumentVersionId:
        """Add a version; search moves to it, the old one is kept."""
        document = await self._store.document(ctx, document_id)
        if document.state is DocumentState.ARCHIVED:
            raise _refused("The document is archived.", "المستند مؤرشف.", "archived")
        collection = await self._open(ctx, document.collection_id, document.format)
        data = await self._bytes(ctx, media)
        if not await self._clean(ctx, data):
            raise _not_clean()
        return await self._publish(ctx, collection, document, media, hashlib.sha256(data).hexdigest())

    async def parse(self, ctx: Context, version: DocumentVersion, format: DocumentFormat) -> ParsedDocument:
        """Read a version with the parser for its format."""
        parser = self._parser(format)
        hint = "ar" if ctx.locale is Locale.AR else None
        try:
            return await parser.parse_document(ctx, version.media, format, hint)
        except KazSocialError:
            raise
        except Exception:  # noqa: BLE001 - one broken file fails alone, and its text stays out of errors
            raise _refused("The file could not be read.", "تعذّرت قراءة الملف.",
                           "unreadable_document") from None

    async def recognise(self, ctx: Context, version: DocumentVersion) -> OcrResult:
        """Read a scan's text with OCR, Arabic first."""
        not_wired("knowledge.ingest.ocr")

    async def chunk(
        self, ctx: Context, version: DocumentVersion, parsed: ParsedDocument, strategy: ChunkingStrategy
    ) -> tuple[Chunk, ...]:
        """Cut a parsed version into chunks."""
        level = self._level(strategy)
        if strategy is ChunkingStrategy.STRUCTURE:
            parts = [(s.heading_path, s.page, s.text) for s in parsed.sections]
        else:
            joiner = _LEVELS[level][1]
            parts = [((), None, joiner.join(s.text for s in parsed.sections))]
        pieces = [(path, page, text) for path, page, whole in parts for text in _cut(whole, level)]
        if len(pieces) > MAX_CHUNKS:
            raise _refused("The document is too large.", "المستند أكبر من المسموح.", "too_large")
        # The id follows the version and the place, so indexing again keeps citations pointing right.
        return tuple(
            Chunk(
                id=ChunkId(uuid5(version.id, str(at))), document_id=version.document_id,
                version_id=version.id, ordinal=at, text=text, heading_path=path, page=page,
                language=_language(text), tokens=len(text) // 4 + 1)
            for at, (path, page, text) in enumerate(pieces))

    async def embed(self, ctx: Context, chunks: tuple[Chunk, ...]) -> tuple[IndexedItem, ...]:
        """Fold and embed chunks of one document for the index."""
        if not chunks:
            return ()
        document = await self._store.document(ctx, chunks[0].document_id)
        collection = await self._collection(ctx, document.collection_id)
        texts = [" ".join((*c.heading_path, c.text)) for c in chunks]
        vectors: list[tuple[float, ...] | None] = [None] * len(chunks)
        model = ""
        # The index cannot say which model a question was embedded with, so only the route's own is used.
        if collection.audience is not KnowledgeAudience.RESTRICTED and not collection.embedding_model:
            try:
                found: list[tuple[float, ...]] = []
                for at in range(0, len(texts), _EMBED_BATCH):
                    batch = tuple(texts[at:at + _EMBED_BATCH])
                    result = await self._embeddings.embed(
                        ctx, EmbeddingRequest(batch, purpose=EmbeddingPurpose.DOCUMENT))
                    if len(result.vectors) != len(batch):
                        break
                    found.extend(result.vectors)
                    model = result.model
                else:
                    vectors = list(found)
            except KazSocialError:
                pass  # Words still find it; reindex once a model answers.
        return tuple(
            IndexedItem(
                kind=IndexedKind.CHUNK, id=c.id, collection_id=collection.id, text=c.text,
                folded=fold(text), vector=vector, embedding_model=model if vector else "",
                language=c.language, audience=collection.audience, expires_at=document.expires_at)
            for c, text, vector in zip(chunks, texts, vectors))

    async def reindex(self, ctx: Context, document_id: DocumentId) -> None:
        """Index a document again (a new embedding model, a new chunking)."""
        document = await self._store.document(ctx, document_id)
        collection = await self._open(ctx, document.collection_id, document.format)
        current = next(
            (v for v in await self._store.versions(ctx, document_id)
             if v.version == document.current_version), None)
        if current is None:
            raise _refused("The document has no version to index.", "لا إصدار لفهرسته في هذا المستند.",
                           "no_version")
        chunks = await self._chunks_of(ctx, current, document.format, collection.chunking)
        await self._store.save_chunks(ctx, chunks)
        await self._index.index_items(ctx, await self.embed(ctx, chunks))

    # -- shared steps ---------------------------------------------------------

    def _parser(self, format: DocumentFormat) -> DocumentParserPort:
        parser = self._parsers.get(format)
        if parser is None:
            raise _refused("This format cannot be read.", "هذه الصيغة لا يمكن قراءتها.", "unsupported_format")
        return parser

    @staticmethod
    def _level(strategy: ChunkingStrategy) -> int:
        level = _STRATEGIES.get(strategy)
        if level is None:
            not_wired(f"knowledge.chunking.strategy.{strategy.value}")
        return level

    async def _collection(self, ctx: Context, collection_id: CollectionId) -> Collection:
        for found in await self._store.collections(ctx, None):
            if found.id == collection_id:
                return found
        raise _refused("The collection is not there.", "المجموعة غير موجودة.", "not_found")

    async def _open(self, ctx: Context, collection_id: CollectionId, format: DocumentFormat) -> Collection:
        """A collection that can take this format, checked before anything is kept."""
        collection = await self._collection(ctx, collection_id)
        if collection.archived:
            raise _refused("The collection is archived.", "المجموعة مؤرشفة.", "archived")
        self._parser(format)
        self._level(collection.chunking)
        return collection

    async def _bytes(self, ctx: Context, media: MediaRef) -> bytes:
        found = await self._objects.head(ctx, media.key)
        if found is None:
            raise _refused("The file is not there.", "الملف غير موجود.", "not_found")
        if found.size_bytes > MAX_BYTES:
            raise _refused("The file is too large.", "الملف أكبر من المسموح.", "too_large")
        return await self._objects.get(ctx, media.key)

    async def _clean(self, ctx: Context, data: bytes) -> bool:
        verdict = await self._scanner.scan(ctx, data)
        return verdict.status is ScanStatus.CLEAN

    async def _find(
        self, ctx: Context, collection_id: CollectionId, same: Callable[[DocumentRef], bool]
    ) -> DocumentRef | None:
        cursor = None
        while True:
            page = await self._store.documents(
                ctx, collection_id, None, PageRequest(limit=200, cursor=cursor))
            for document in page.items:
                if document.state is not DocumentState.ARCHIVED and same(document):
                    return document
            cursor = page.next_cursor
            if not cursor:
                return None

    async def _unchanged(self, ctx: Context, document: DocumentRef | None, checksum: str) -> bool:
        if document is None or document.state is not DocumentState.INDEXED:
            return False
        return any(
            v.version == document.current_version and v.checksum == checksum
            for v in await self._store.versions(ctx, document.id))

    @staticmethod
    def _expiry(collection: Collection) -> datetime | None:
        if not collection.default_expiry_days:
            return None
        return datetime.now(timezone.utc) + timedelta(days=collection.default_expiry_days)

    def _new(
        self, collection: Collection, title: str, format: DocumentFormat, kind: SourceKind, uri: str | None
    ) -> DocumentRef:
        return DocumentRef(
            id=DocumentId(uuid4()), collection_id=collection.id, title=title, format=format,
            source_kind=kind, state=DocumentState.PARSING, source_uri=uri,
            expires_at=self._expiry(collection))

    async def _take(
        self, ctx: Context, collection: Collection, document: DocumentRef, new: bool,
        media: MediaRef, data: bytes, checksum: str,
    ) -> DocumentId:
        """Scan, then publish. A new or never-indexed document keeps why it failed."""
        if not await self._clean(ctx, data):
            if not new:
                raise _not_clean()
            await self._store.save_document(ctx, replace(document, state=DocumentState.QUARANTINED))
            await self._store.set_state(
                ctx, document.id, DocumentState.QUARANTINED, _not_clean().safe_message)
            return document.id
        if new:
            await self._store.save_document(ctx, document)
        try:
            await self._publish(ctx, collection, document, media, checksum)
        except RefusedBeforeEffect as refused:
            if document.state is DocumentState.INDEXED:
                raise  # What was searchable stays so.
            await self._store.set_state(ctx, document.id, DocumentState.FAILED, refused.safe_message)
        return document.id

    async def _chunks_of(
        self, ctx: Context, version: DocumentVersion, format: DocumentFormat, strategy: ChunkingStrategy
    ) -> tuple[Chunk, ...]:
        chunks = await self.chunk(ctx, version, await self.parse(ctx, version, format), strategy)
        if not chunks:
            raise _refused("No text was found. A scan needs OCR.",
                           "لم يُعثر على نص. الصورة الممسوحة تحتاج تعرفًا ضوئيًا.", "no_text")
        return chunks

    async def _publish(
        self, ctx: Context, collection: Collection, document: DocumentRef, media: MediaRef, checksum: str
    ) -> DocumentVersionId:
        held = await self._store.versions(ctx, document.id)
        number = max((v.version for v in held), default=0) + 1
        version = DocumentVersion(
            id=DocumentVersionId(uuid4()), document_id=document.id, version=number, media=media,
            checksum=checksum, created_at=datetime.now(timezone.utc),
            created_by=ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None)
        chunks = await self._chunks_of(ctx, version, document.format, collection.chunking)
        await self._store.add_version(ctx, version)
        await self._store.save_chunks(ctx, chunks)
        await self._index.index_items(ctx, await self.embed(ctx, chunks))
        expires = document.expires_at
        if expires is not None and expires <= datetime.now(timezone.utc):
            expires = self._expiry(collection)
        # Last: from this one statement search reads the new version and no longer the old.
        await self._store.save_document(
            ctx, replace(document, state=DocumentState.INDEXED, current_version=number, expires_at=expires))
        return version.id
