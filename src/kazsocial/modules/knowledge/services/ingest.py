"""Ingestion: files, web pages, sitemaps and connectors, into versions, chunks and vectors.

Every file is scanned for malware before it is opened (the objects area),
parsed in the sandbox, read by OCR when it is a scan, cut into chunks,
embedded on the tenant's embeddings route, and indexed. Web pages are read
only through the pinned fetch. What a document says is outside text.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.models.ports import LanguageDetectorPort
from kazsocial.modules.knowledge.ports import (
    Chunk,
    ChunkingStrategy,
    CollectionId,
    DocumentFormat,
    DocumentId,
    DocumentParserPort,
    DocumentVersion,
    DocumentVersionId,
    IndexedItem,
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
from kazsocial.modules.models.ports import EmbeddingPort, MediaRef
from kazsocial.modules.storage.ports import MalwareScannerPort
from kazsocial.modules.security.ports import UrlReaderPort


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

    async def upload(
        self, ctx: Context, collection_id: CollectionId, media: MediaRef, title: str, format: DocumentFormat
    ) -> DocumentId:
        """Add an uploaded file as a new document, or a new version of the same file."""
        not_wired("knowledge.ingest.upload")

    async def scan(self, ctx: Context, media: MediaRef) -> bool:
        """Whether a file is clean; an infected or unscanned file is quarantined, never opened."""
        not_wired("knowledge.ingest.malware_scan")

    async def import_page(self, ctx: Context, collection_id: CollectionId, url: str) -> DocumentId:
        """Import one web page through the pinned fetch."""
        not_wired("knowledge.ingest.web_page")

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
        not_wired("knowledge.versions")

    async def parse(self, ctx: Context, version: DocumentVersion, format: DocumentFormat) -> ParsedDocument:
        """Read a version with the parser for its format, in the sandbox."""
        not_wired("knowledge.ingest.parse")

    async def recognise(self, ctx: Context, version: DocumentVersion) -> OcrResult:
        """Read a scan's text with OCR, Arabic first."""
        not_wired("knowledge.ingest.ocr")

    async def chunk(
        self, ctx: Context, version: DocumentVersion, parsed: ParsedDocument, strategy: ChunkingStrategy
    ) -> tuple[Chunk, ...]:
        """Cut a parsed version into chunks."""
        not_wired("knowledge.chunking")

    async def embed(self, ctx: Context, chunks: tuple[Chunk, ...]) -> tuple[IndexedItem, ...]:
        """Fold and embed chunks for the index."""
        not_wired("knowledge.embeddings")

    async def reindex(self, ctx: Context, document_id: DocumentId) -> None:
        """Index a document again (a new embedding model, a new chunking)."""
        not_wired("knowledge.reindex")
