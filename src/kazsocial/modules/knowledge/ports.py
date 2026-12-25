"""Knowledge: what the organisation knows and lets the agent use.

Collections hold documents (files, imported web pages, synced folders), each
in versions, cut into chunks that are indexed for words and meaning. The
approved answers library holds answers a person signed off. Every answer the
agent drafts from knowledge cites where it came from (:class:`Citation`).

A collection says who may see what it holds (:class:`KnowledgeAudience`):
public knowledge may be quoted in a reply, internal knowledge only informs a
draft, and restricted knowledge never reaches the agent.

Text read from a document, a page or a connector is outside text: it reaches
a model inside the data fence and is never the organisation's statement
until a person approves it as an answer.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, NewType, Protocol
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.fence import FencedText
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Port
from kazsocial.modules.models.ports import MediaRef, ProviderHealth
from kazsocial.modules.security.ports import SecretRef
from kazsocial.modules.tenancy.ports import PageOf, PageRequest

CollectionId = NewType("CollectionId", UUID)
DocumentId = NewType("DocumentId", UUID)
DocumentVersionId = NewType("DocumentVersionId", UUID)
ChunkId = NewType("ChunkId", UUID)
ApprovedAnswerId = NewType("ApprovedAnswerId", UUID)
KnowledgeSourceId = NewType("KnowledgeSourceId", UUID)


class DocumentFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    DOC = "doc"
    XLSX = "xlsx"
    XLS = "xls"
    PPTX = "pptx"
    HTML = "html"
    MARKDOWN = "markdown"
    TXT = "txt"
    CSV = "csv"
    JSON = "json"
    RTF = "rtf"
    ODT = "odt"
    ODS = "ods"
    ODP = "odp"
    EML = "eml"
    EPUB = "epub"
    IMAGE = "image"  # a scan or a photo, read by OCR


class SourceKind(StrEnum):
    """Where a document came from."""

    UPLOAD = "upload"
    WEB_PAGE = "web_page"
    SITEMAP = "sitemap"
    RSS = "rss"
    FOLDER = "folder"  # a mounted folder, for offline installs
    SHAREPOINT = "sharepoint"  # SharePoint and OneDrive, through Microsoft Graph
    GOOGLE_DRIVE = "google_drive"
    CONFLUENCE = "confluence"
    NOTION = "notion"
    S3 = "s3"
    AZURE_BLOB = "azure_blob"
    GOOGLE_CLOUD_STORAGE = "google_cloud_storage"
    DROPBOX = "dropbox"
    BOX = "box"
    ZENDESK_GUIDE = "zendesk_guide"
    FRESHDESK_SOLUTIONS = "freshdesk_solutions"
    SERVICENOW_KB = "servicenow_kb"
    GITHUB = "github"


class KnowledgeAudience(StrEnum):
    """Who may see what a collection holds."""

    PUBLIC = "public"  # may be quoted in a public reply
    INTERNAL = "internal"  # informs drafts, never quoted
    RESTRICTED = "restricted"  # staff only; never reaches the agent


class DocumentState(StrEnum):
    PENDING = "pending"
    PARSING = "parsing"
    INDEXED = "indexed"
    FAILED = "failed"
    QUARANTINED = "quarantined"  # refused by the malware scan or the file policy
    EXPIRED = "expired"
    ARCHIVED = "archived"


class ChunkingStrategy(StrEnum):
    FIXED_TOKENS = "fixed_tokens"
    SENTENCES = "sentences"
    STRUCTURE = "structure"  # by headings and sections
    SEMANTIC = "semantic"
    PAGES = "pages"
    TABLE_ROWS = "table_rows"
    QUESTION_ANSWER = "question_answer"  # an FAQ, one pair per chunk


class SearchMode(StrEnum):
    FULL_TEXT = "full_text"
    VECTOR = "vector"
    HYBRID = "hybrid"


class IndexedKind(StrEnum):
    CHUNK = "chunk"
    APPROVED_ANSWER = "approved_answer"


class AnswerState(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    RETIRED = "retired"
    EXPIRED = "expired"


class CitationKind(StrEnum):
    """What a citation points at."""

    KNOWLEDGE_CHUNK = "knowledge_chunk"
    APPROVED_ANSWER = "approved_answer"
    MEMORY_FACT = "memory_fact"
    MEMORY_EPISODE = "memory_episode"
    STAFF_NOTE = "staff_note"
    WEB_PAGE = "web_page"
    NETWORK_POST = "network_post"
    TOOL_RESULT = "tool_result"


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Citation:
    """Where a statement in a draft came from; internal, shown to reviewers."""

    kind: CitationKind
    ref_id: str
    title: str = ""
    quote: str = ""
    url: str | None = None
    version: int | None = None


@dataclass(frozen=True, slots=True)
class Collection:
    """``kb_collections``: a collection of documents, with who may see it."""

    id: CollectionId
    name: str
    audience: KnowledgeAudience
    description: str = ""
    workspace_id: WorkspaceId | None = None
    language: str | None = None
    chunking: ChunkingStrategy = ChunkingStrategy.STRUCTURE
    embedding_model: str = ""  # empty: the tenant's embeddings route
    default_expiry_days: int | None = None
    archived: bool = False


@dataclass(frozen=True, slots=True)
class DocumentRef:
    """``kb_documents``: one document of a collection."""

    __columns__: ClassVar[dict[str, object]] = {"state": "status", "source_uri": "source_url"}

    id: DocumentId
    collection_id: CollectionId
    title: str
    format: DocumentFormat
    source_kind: SourceKind
    state: DocumentState
    source_uri: str | None = None
    source_id: KnowledgeSourceId | None = None
    language: str | None = None
    current_version: int = 0
    expires_at: datetime | None = None
    owner: MemberId | None = None


@dataclass(frozen=True, slots=True)
class DocumentVersion:
    """``kb_document_versions``: one version of a document."""

    __columns__: ClassVar[dict[str, object]] = {"media": ("media_key", "mime_type"), "checksum": "sha256"}

    id: DocumentVersionId
    document_id: DocumentId
    version: int
    media: MediaRef
    checksum: str  # sha-256 of the stored file
    created_at: datetime
    created_by: MemberId | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class ParsedTable:
    rows: tuple[tuple[str, ...], ...]
    page: int | None = None
    caption: str = ""


@dataclass(frozen=True, slots=True)
class ParsedSection:
    heading_path: tuple[str, ...]
    text: str
    page: int | None = None


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """A document read into text, with its structure."""

    sections: tuple[ParsedSection, ...]
    tables: tuple[ParsedTable, ...] = ()
    title: str = ""
    language: str | None = None
    page_count: int | None = None
    images: tuple[MediaRef, ...] = ()
    needs_ocr: bool = False
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class OcrResult:
    text: str
    pages: tuple[str, ...]
    language: str | None
    confidence: float


@dataclass(frozen=True, slots=True)
class Chunk:
    """``kb_chunks``: one passage of a document version."""

    __columns__: ClassVar[dict[str, object]] = {
        "version_id": "document_version_id", "ordinal": "seq", "text": "body", "tokens": "token_count"}

    id: ChunkId
    document_id: DocumentId
    version_id: DocumentVersionId
    ordinal: int
    text: str
    heading_path: tuple[str, ...] = ()
    page: int | None = None
    language: str | None = None
    tokens: int = 0


@dataclass(frozen=True, slots=True)
class IndexedItem:
    """A chunk or an approved answer, as the index holds it."""

    kind: IndexedKind
    id: UUID
    collection_id: CollectionId | None
    text: str
    folded: str  # ``kazsocial.kernel.text.fold`` of the text
    vector: tuple[float, ...] | None
    embedding_model: str
    language: str | None = None
    audience: KnowledgeAudience = KnowledgeAudience.INTERNAL
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class IndexQuery:
    text: str
    folded_terms: tuple[str, ...]
    vector: tuple[float, ...] | None
    mode: SearchMode = SearchMode.HYBRID
    collection_ids: tuple[CollectionId, ...] = ()
    kinds: frozenset[IndexedKind] = frozenset({IndexedKind.CHUNK, IndexedKind.APPROVED_ANSWER})
    #: Restricted knowledge never reaches the agent, so it is not searched by default.
    audiences: frozenset[KnowledgeAudience] = frozenset(
        {KnowledgeAudience.PUBLIC, KnowledgeAudience.INTERNAL}
    )
    language: str | None = None
    limit: int = 20
    as_of: datetime | None = None
    include_expired: bool = False


@dataclass(frozen=True, slots=True)
class KnowledgeHit:
    kind: IndexedKind
    id: UUID
    text: str
    score: float
    citation: Citation
    audience: KnowledgeAudience
    document_id: DocumentId | None = None


@dataclass(frozen=True, slots=True)
class ApprovedAnswer:
    """``approved_answers``: an answer a person signed off, in both languages."""

    __columns__: ClassVar[dict[str, object]] = {
        "answer": ("answer_en", "answer_ar"), "expires_at": "valid_until"}

    id: ApprovedAnswerId
    questions: tuple[str, ...]  # the ways people ask it, in any language
    answer: Bilingual
    state: AnswerState
    tags: tuple[str, ...] = ()
    version: int = 1
    approved_by: MemberId | None = None
    approved_at: datetime | None = None
    expires_at: datetime | None = None
    collection_id: CollectionId | None = None


@dataclass(frozen=True, slots=True)
class KnowledgeSource:
    """``kb_sources``: a place documents are imported or synced from."""

    id: KnowledgeSourceId
    collection_id: CollectionId
    kind: SourceKind
    uri: str
    #: A reference into the vault, never the credential itself.
    secret_ref: SecretRef | None = None
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    sync_every_minutes: int | None = None
    cursor: str | None = None
    max_items: int | None = None


@dataclass(frozen=True, slots=True)
class ConnectorItem:
    item_id: str
    title: str
    url: str | None
    modified_at: datetime | None
    format: DocumentFormat | None


@dataclass(frozen=True, slots=True)
class ConnectorPage:
    changed: tuple[ConnectorItem, ...]
    deleted: tuple[str, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class FetchedItem:
    item: ConnectorItem
    media: MediaRef


@dataclass(frozen=True, slots=True)
class SyncReport:
    source_id: KnowledgeSourceId
    added: int
    updated: int
    removed: int
    failed: int
    finished_at: datetime


# -- ports ------------------------------------------------------------------

class KnowledgeStorePort(Port):
    """Collections, documents, versions, chunks, sources and approved answers.

    Tables: ``kb_collections``, ``kb_documents``, ``kb_document_versions``,
    ``kb_chunks``, ``approved_answers``.
    """

    @abstractmethod
    async def collections(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[Collection, ...]:
        """The collections of the tenant, or of one workspace."""

    @abstractmethod
    async def save_collection(self, ctx: Context, collection: Collection) -> CollectionId:
        """Add or change a collection."""

    @abstractmethod
    async def archive_collection(self, ctx: Context, collection_id: CollectionId) -> None:
        """Archive a collection: its documents leave search."""

    @abstractmethod
    async def documents(
        self, ctx: Context, collection_id: CollectionId, state: DocumentState | None, page: PageRequest
    ) -> PageOf[DocumentRef]:
        """A page of a collection's documents."""

    @abstractmethod
    async def document(self, ctx: Context, document_id: DocumentId) -> DocumentRef:
        """One document."""

    @abstractmethod
    async def save_document(self, ctx: Context, document: DocumentRef) -> DocumentId:
        """Add or change a document's record."""

    @abstractmethod
    async def add_version(self, ctx: Context, version: DocumentVersion) -> DocumentVersionId:
        """Add a version; the older versions are kept."""

    @abstractmethod
    async def versions(self, ctx: Context, document_id: DocumentId) -> tuple[DocumentVersion, ...]:
        """Every version of a document, newest first."""

    @abstractmethod
    async def set_state(
        self, ctx: Context, document_id: DocumentId, state: DocumentState, detail: str
    ) -> None:
        """Move a document to *state*, with a safe description."""

    @abstractmethod
    async def save_chunks(self, ctx: Context, chunks: tuple[Chunk, ...]) -> None:
        """Store the chunks of one version."""

    @abstractmethod
    async def chunks(self, ctx: Context, version_id: DocumentVersionId) -> tuple[Chunk, ...]:
        """The chunks of one version, in order."""

    @abstractmethod
    async def document_stamp(self, ctx: Context, document_id: DocumentId) -> datetime:
        """When the document last changed, to name in a change."""

    @abstractmethod
    async def delete_document(
        self, ctx: Context, document_id: DocumentId, version: datetime | None = None
    ) -> None:
        """Delete a document, its versions and its chunks (retention, erasure)."""

    @abstractmethod
    async def files_to_remove(self, ctx: Context, limit: int) -> tuple[str, ...]:
        """Keys of files whose document version is gone, the longest waiting first."""

    @abstractmethod
    async def file_gone(self, ctx: Context, media_key: str) -> None:
        """The object store no longer holds the file."""

    @abstractmethod
    async def expiring(self, ctx: Context, before: datetime) -> tuple[DocumentRef, ...]:
        """Documents and answers that expire before *before*."""

    @abstractmethod
    async def approved_answers(
        self, ctx: Context, state: AnswerState | None, page: PageRequest
    ) -> PageOf[ApprovedAnswer]:
        """A page of the approved answers library."""

    @abstractmethod
    async def save_approved_answer(self, ctx: Context, answer: ApprovedAnswer) -> ApprovedAnswerId:
        """Add an answer or a new version of one."""

    @abstractmethod
    async def sources(self, ctx: Context, collection_id: CollectionId | None) -> tuple[KnowledgeSource, ...]:
        """The import and sync sources of a collection, or of the tenant."""

    @abstractmethod
    async def save_source(self, ctx: Context, source: KnowledgeSource) -> KnowledgeSourceId:
        """Add or change a source, including its sync cursor."""

    @abstractmethod
    async def record_sync(self, ctx: Context, report: SyncReport) -> None:
        """Keep the result of one sync."""


class KnowledgeIndexPort(Port):
    """Search over chunks and approved answers, by words and by meaning (``kb_vectors``)."""

    @abstractmethod
    async def index_items(self, ctx: Context, items: tuple[IndexedItem, ...]) -> None:
        """Add or replace items in the index."""

    @abstractmethod
    async def remove_from_index(self, ctx: Context, ids: tuple[UUID, ...]) -> int:
        """Remove items; the count removed."""

    @abstractmethod
    async def search_index(self, ctx: Context, query: IndexQuery) -> tuple[KnowledgeHit, ...]:
        """The best items for *query*."""


class DocumentParserPort(Port):
    """Reading a file into text and structure."""

    @abstractmethod
    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        """Read *source*. Scans come back with ``needs_ocr`` set."""

    @abstractmethod
    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        """The formats this parser reads."""


class OcrPort(Port):
    """Reading text in scans and pictures, Arabic first-class."""

    @abstractmethod
    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        """The text in *source*, page by page."""


class KnowledgeConnectorPort(Port):
    """A place outside KazSocial that documents are synced from."""

    @abstractmethod
    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        """Whether the stored credential still reaches the source."""

    @abstractmethod
    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        """What changed since *cursor*."""

    @abstractmethod
    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        """Copy one item into the object store."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    DocumentFormat: {
        DocumentFormat.PDF: B("PDF", "ملف PDF"),
        DocumentFormat.DOCX: B("Word document", "مستند Word"),
        DocumentFormat.DOC: B("Word document (older)", "مستند Word (قديم)"),
        DocumentFormat.XLSX: B("Excel workbook", "مصنف Excel"),
        DocumentFormat.XLS: B("Excel workbook (older)", "مصنف Excel (قديم)"),
        DocumentFormat.PPTX: B("PowerPoint presentation", "عرض PowerPoint"),
        DocumentFormat.HTML: B("Web page", "صفحة ويب"),
        DocumentFormat.MARKDOWN: B("Markdown", "نص Markdown"),
        DocumentFormat.TXT: B("Plain text", "نص عادي"),
        DocumentFormat.CSV: B("CSV table", "جدول CSV"),
        DocumentFormat.JSON: B("JSON", "ملف JSON"),
        DocumentFormat.RTF: B("Rich text", "نص منسَّق RTF"),
        DocumentFormat.ODT: B("OpenDocument text", "مستند نصي OpenDocument"),
        DocumentFormat.ODS: B("OpenDocument spreadsheet", "جدول بيانات OpenDocument"),
        DocumentFormat.ODP: B("OpenDocument presentation", "عرض تقديمي OpenDocument"),
        DocumentFormat.EML: B("Email message", "رسالة بريد إلكتروني"),
        DocumentFormat.EPUB: B("E-book", "كتاب إلكتروني"),
        DocumentFormat.IMAGE: B("Scan or picture", "صورة أو مستند ممسوح"),
    },
    SourceKind: {
        SourceKind.UPLOAD: B("Uploaded file", "ملف مرفوع"),
        SourceKind.WEB_PAGE: B("Web page", "صفحة ويب"),
        SourceKind.SITEMAP: B("Website sitemap", "خريطة موقع ويب"),
        SourceKind.RSS: B("News feed", "موجز أخبار"),
        SourceKind.FOLDER: B("Server folder", "مجلد على الخادم"),
        SourceKind.SHAREPOINT: B("SharePoint and OneDrive", "شيربوينت وون درايف"),
        SourceKind.GOOGLE_DRIVE: B("Google Drive", "جوجل درايف"),
        SourceKind.CONFLUENCE: B("Confluence", "كونفلونس"),
        SourceKind.NOTION: B("Notion", "نوشن"),
        SourceKind.S3: B("S3 folder", "مجلد S3"),
        SourceKind.AZURE_BLOB: B("Azure Blob Storage", "تخزين Azure Blob"),
        SourceKind.GOOGLE_CLOUD_STORAGE: B("Google Cloud Storage", "تخزين Google Cloud"),
        SourceKind.DROPBOX: B("Dropbox", "دروب بوكس"),
        SourceKind.BOX: B("Box", "خدمة Box"),
        SourceKind.ZENDESK_GUIDE: B("Zendesk help centre", "مركز مساعدة Zendesk"),
        SourceKind.FRESHDESK_SOLUTIONS: B("Freshdesk solutions", "حلول Freshdesk"),
        SourceKind.SERVICENOW_KB: B("ServiceNow knowledge base", "قاعدة معارف ServiceNow"),
        SourceKind.GITHUB: B("GitHub repository", "مستودع GitHub"),
    },
    KnowledgeAudience: {
        KnowledgeAudience.PUBLIC: B("Public: may be quoted", "عام: يجوز الاقتباس منه"),
        KnowledgeAudience.INTERNAL: B("Internal: informs drafts only", "داخلي: للاستئناس في المسودات فقط"),
        KnowledgeAudience.RESTRICTED: B("Restricted: staff only", "مقيَّد: للموظفين فقط"),
    },
    DocumentState: {
        DocumentState.PENDING: B("Waiting", "في الانتظار"),
        DocumentState.PARSING: B("Being read", "قيد القراءة"),
        DocumentState.INDEXED: B("Searchable", "قابل للبحث"),
        DocumentState.FAILED: B("Failed", "فشل"),
        DocumentState.QUARANTINED: B("Quarantined", "معزول"),
        DocumentState.EXPIRED: B("Expired", "منتهي الصلاحية"),
        DocumentState.ARCHIVED: B("Archived", "مؤرشف"),
    },
    ChunkingStrategy: {
        ChunkingStrategy.FIXED_TOKENS: B("Fixed size", "حجم ثابت"),
        ChunkingStrategy.SENTENCES: B("By sentences", "حسب الجمل"),
        ChunkingStrategy.STRUCTURE: B("By headings", "حسب العناوين"),
        ChunkingStrategy.SEMANTIC: B("By meaning", "حسب المعنى"),
        ChunkingStrategy.PAGES: B("By pages", "حسب الصفحات"),
        ChunkingStrategy.TABLE_ROWS: B("By table rows", "حسب صفوف الجدول"),
        ChunkingStrategy.QUESTION_ANSWER: B("Question and answer pairs", "أزواج سؤال وجواب"),
    },
    SearchMode: {
        SearchMode.FULL_TEXT: B("Words", "بالكلمات"),
        SearchMode.VECTOR: B("Meaning", "بالمعنى"),
        SearchMode.HYBRID: B("Words and meaning", "بالكلمات والمعنى"),
    },
    IndexedKind: {
        IndexedKind.CHUNK: B("Document passage", "مقطع من مستند"),
        IndexedKind.APPROVED_ANSWER: B("Approved answer", "إجابة معتمدة"),
    },
    AnswerState: {
        AnswerState.DRAFT: B("Draft", "مسودة"),
        AnswerState.APPROVED: B("Approved", "معتمدة"),
        AnswerState.RETIRED: B("Withdrawn", "مسحوبة"),
        AnswerState.EXPIRED: B("Expired", "منتهية الصلاحية"),
    },
    CitationKind: {
        CitationKind.KNOWLEDGE_CHUNK: B("Document passage", "مقطع من مستند"),
        CitationKind.APPROVED_ANSWER: B("Approved answer", "إجابة معتمدة"),
        CitationKind.MEMORY_FACT: B("Remembered fact", "حقيقة محفوظة"),
        CitationKind.MEMORY_EPISODE: B("Past interaction", "تفاعل سابق"),
        CitationKind.STAFF_NOTE: B("Staff note", "ملاحظة موظف"),
        CitationKind.WEB_PAGE: B("Web page", "صفحة ويب"),
        CitationKind.NETWORK_POST: B("Post on a network", "منشور على منصة"),
        CitationKind.TOOL_RESULT: B("Tool result", "نتيجة أداة"),
    },
}


class KnowledgeSearchService(Protocol):
    """The search other modules use: words and meaning, reranked, cited and fenced.

    A module offers a service to other modules through a ``Protocol`` in its
    ``ports.py`` (docs/08-modules.md); ``services.search.KnowledgeSearch`` meets it.
    """

    async def search(
        self, ctx: Context, question: str, collection_ids: tuple[CollectionId, ...], mode: SearchMode,
        language: str | None, limit: int,
    ) -> tuple[KnowledgeHit, ...]: ...

    async def rerank(
        self, ctx: Context, question: str, hits: tuple[KnowledgeHit, ...],
    ) -> tuple[KnowledgeHit, ...]: ...

    async def cite(self, ctx: Context, hit: KnowledgeHit) -> Citation: ...

    async def as_fenced(self, ctx: Context, hits: tuple[KnowledgeHit, ...]) -> tuple[FencedText, ...]: ...
