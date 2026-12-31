"""The organisation's knowledge: the parsers, the services and the Postgres store.

No database and no network: ports are stood in for in the process, and the
store's statements are read from a recording session. All words are made up.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import KazSocialError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.modules.knowledge.adapters.parsers import (
    CsvParser,
    HtmlParser,
    JsonParser,
    MarkdownParser,
    TextParser,
)
from kazsocial.modules.knowledge.adapters.postgres import PostgresKnowledgeStore
from kazsocial.modules.knowledge.ports import (
    AnswerState,
    ApprovedAnswer,
    ApprovedAnswerId,
    ChunkingStrategy,
    Citation,
    CitationKind,
    Collection,
    CollectionId,
    DocumentFormat,
    DocumentState,
    IndexedKind,
    IndexQuery,
    KnowledgeAudience,
    KnowledgeHit,
    ParsedDocument,
    ParsedSection,
    SearchMode,
)
from kazsocial.modules.knowledge.services.answers import ApprovedAnswerService
from kazsocial.modules.knowledge.services.ingest import IngestService
from kazsocial.modules.knowledge.services.search import KnowledgeSearch
from kazsocial.modules.models.ports import EmbeddingResult, MediaRef, TokenUsage
from kazsocial.modules.storage.ports import CouldNotTell, ObjectInfo, ScanStatus, ScanVerdict
from kazsocial.modules.tenancy.ports import PageOf


def run(work):
    return asyncio.run(work)


def context(workspace: WorkspaceId | None = None) -> Context:
    return Context(TenantId(uuid4()), Actor(ActorKind.MEMBER, uuid4()), "trace", workspace_id=workspace)


class Objects:
    def __init__(self, **files: bytes) -> None:
        self.files = dict(files)

    async def head(self, ctx, key):
        data = self.files.get(key)
        return None if data is None else ObjectInfo(key, len(data), "text/plain")

    async def get(self, ctx, key):
        return self.files[key]

    async def put(self, ctx, key, data, options=None):
        self.files[key] = data
        return ObjectInfo(key, len(data), "text/plain")


def parse(parser_class, data: bytes, format: DocumentFormat, hint: str | None = None) -> ParsedDocument:
    parser = parser_class({"objects": Objects(f=data)})
    return run(parser.parse_document(context(), MediaRef("f", "text/plain"), format, hint))


# -- parsers ----------------------------------------------------------------

def test_html_keeps_headings_and_drops_active_content() -> None:
    page = (b"<html><head><title>Branch hours</title><style>p{}</style></head><body>"
            b"<h1>Visits</h1><script>steal()</script><p onclick='x()'>Open at nine.</p>"
            b"<div hidden>secret words</div><iframe>framed</iframe></body></html>")
    found = parse(HtmlParser, page, DocumentFormat.HTML)
    text = " ".join(s.text for s in found.sections)
    assert found.title == "Branch hours"
    assert "Open at nine." in text and found.sections[0].heading_path == ("Visits",)
    for gone in ("steal", "secret words", "framed", "onclick", "p{}"):
        assert gone not in text


def test_markdown_splits_by_heading_and_drops_script() -> None:
    data = "# دليل\n\nأهلا\n\n## Fees\n\nFree.<script>x()</script>\n".encode()
    found = parse(MarkdownParser, data, DocumentFormat.MARKDOWN)
    assert [s.heading_path for s in found.sections] == [("دليل",), ("دليل", "Fees")]
    assert "x()" not in found.sections[1].text


def test_text_csv_and_json_are_read() -> None:
    assert parse(TextParser, "مرحبا".encode("utf-8-sig"), DocumentFormat.TXT).sections[0].text == "مرحبا"
    table = parse(CsvParser, b"item;price\npen;2\n", DocumentFormat.CSV)
    assert "item: pen; price: 2" in table.sections[0].text
    nested = parse(JsonParser, json.dumps({"hours": {"open": "9"}}).encode(), DocumentFormat.JSON)
    assert "hours.open: 9" in nested.sections[0].text


@pytest.mark.parametrize("parser_class,data,format", [
    (TextParser, b"\x00\x01\x02", DocumentFormat.TXT),
    (TextParser, b"\xff\xff\xfa bad", DocumentFormat.TXT),
    (JsonParser, b"{not json", DocumentFormat.JSON),
    (JsonParser, b"[" * 100_000, DocumentFormat.JSON),
    (CsvParser, b"a\n" + b"x" * 200_000, DocumentFormat.CSV),
])
def test_a_broken_file_is_refused_with_a_reason(parser_class, data, format) -> None:
    with pytest.raises(RefusedBeforeEffect) as caught:
        parse(parser_class, data, format)
    assert caught.value.reason == "unreadable_document"


# -- services ---------------------------------------------------------------

class Store:
    """The store's port, in lists."""

    def __init__(self, *collections: Collection) -> None:
        self.kept = {c.id: c for c in collections}
        self.docs: dict = {}
        self.vers: list = []
        self.chunked: dict = {}
        self.details: dict = {}
        self.answers: dict = {}

    async def collections(self, ctx, workspace_id):
        return tuple(self.kept.values())

    async def documents(self, ctx, collection_id, state, page):
        return PageOf(tuple(d for d in self.docs.values() if d.collection_id == collection_id), None)

    async def document(self, ctx, document_id):
        return self.docs[document_id]

    async def save_document(self, ctx, document):
        self.docs[document.id] = document
        return document.id

    async def set_state(self, ctx, document_id, state, detail):
        self.docs[document_id] = replace(self.docs[document_id], state=state)
        self.details[document_id] = detail

    async def versions(self, ctx, document_id):
        found = [v for v in self.vers if v.document_id == document_id]
        return tuple(sorted(found, key=lambda v: -v.version))

    async def add_version(self, ctx, version):
        self.vers.append(version)
        return version.id

    async def save_chunks(self, ctx, chunks):
        self.chunked[chunks[0].version_id] = chunks

    async def approved_answers(self, ctx, state, page):
        return PageOf(tuple(a for a in self.answers.values() if state in (None, a.state)), None)

    async def save_approved_answer(self, ctx, answer):
        self.answers[answer.id] = answer
        return answer.id


class Index:
    def __init__(self, store: Store | None = None) -> None:
        self.store = store
        self.items: list = []
        self.queries: list = []

    async def index_items(self, ctx, items):
        self.items.extend(items)

    async def search_index(self, ctx, query):
        self.queries.append(query)
        if self.store is None:
            return ()
        return tuple(
            KnowledgeHit(IndexedKind.APPROVED_ANSWER, a.id, a.answer.en, 1.0,
                         Citation(CitationKind.APPROVED_ANSWER, str(a.id)), KnowledgeAudience.PUBLIC)
            for a in self.store.answers.values() if a.state is AnswerState.APPROVED)


class Scanner:
    def __init__(self, status=ScanStatus.CLEAN) -> None:
        self.status = status

    async def scan(self, ctx, data, *, filename=""):
        return ScanVerdict(self.status, "stand-in")


class Embeddings:
    def __init__(self, wired: bool = True) -> None:
        self.wired = wired
        self.asked: list = []

    async def embed(self, ctx, request):
        if not self.wired:
            raise NotWired("model.embeddings.route")
        self.asked.append(request)
        return EmbeddingResult(tuple((1.0, 0.0) for _ in request.texts), "made-up", 2, TokenUsage(1, 0))


def ingest(store, objects, *, scanner=None, embeddings=None) -> IngestService:
    config = {"objects": objects}
    parsers = {DocumentFormat.TXT: TextParser(config), DocumentFormat.JSON: JsonParser(config)}
    return IngestService(store, Index(), parsers, None, None, {}, embeddings or Embeddings(), None,
                         scanner or Scanner(), objects)


def collection(**kw) -> Collection:
    return Collection(CollectionId(uuid4()), "Guides", kw.pop("audience", KnowledgeAudience.PUBLIC), **kw)


def upload(service, col, key, title="Guide", format=DocumentFormat.TXT):
    return run(service.upload(context(), col.id, MediaRef(key, "text/plain"), title, format))


def test_upload_indexes_and_a_changed_file_becomes_a_new_version() -> None:
    col = collection()
    store, objects = Store(col), Objects(a=b"Open at nine.", b=b"Open at ten.")
    service = ingest(store, objects)
    first = upload(service, col, "a")
    assert store.docs[first].state is DocumentState.INDEXED and store.docs[first].current_version == 1
    assert upload(service, col, "a") == first and len(store.vers) == 1
    assert upload(service, col, "b") == first and store.docs[first].current_version == 2


def test_a_broken_file_fails_alone_and_a_broken_new_version_keeps_the_old() -> None:
    col = collection()
    store, objects = Store(col), Objects(bad=b"{", good=b'{"a": 1}')
    service = ingest(store, objects)
    failed = upload(service, col, "bad", "One", DocumentFormat.JSON)
    assert store.docs[failed].state is DocumentState.FAILED and store.details[failed]
    fine = upload(service, col, "good", "Two", DocumentFormat.JSON)
    with pytest.raises(RefusedBeforeEffect):
        upload(service, col, "bad", "Two", DocumentFormat.JSON)
    assert store.docs[fine].state is DocumentState.INDEXED and store.docs[fine].current_version == 1


def test_a_file_not_scanned_clean_is_quarantined_and_never_read() -> None:
    col = collection()
    store = Store(col)
    service = ingest(store, Objects(a=b"text"), scanner=Scanner(ScanStatus.SKIPPED))
    found = upload(service, col, "a")
    assert store.docs[found].state is DocumentState.QUARANTINED and not store.vers


@pytest.mark.parametrize("kw", [{"audience": KnowledgeAudience.RESTRICTED}, {"embedding_model": "other"}])
def test_some_collections_are_indexed_by_words_only(kw) -> None:
    col = collection(**kw)
    embeddings = Embeddings()
    upload(ingest(Store(col), Objects(a=b"text"), embeddings=embeddings), col, "a")
    assert embeddings.asked == []


def test_upload_works_without_an_embedding_model_and_in_parts() -> None:
    col = collection()
    store = Store(col)
    service = ingest(store, Objects(a=("سطر طويل. " * 2000).encode()), embeddings=Embeddings(wired=False))
    found = upload(service, col, "a")
    chunks = next(iter(store.chunked.values()))
    assert store.docs[found].state is DocumentState.INDEXED
    assert len(chunks) > 5 and all(len(c.text) <= 1200 for c in chunks)
    assert chunks[0].language == "ar"


def test_a_strategy_that_is_not_wired_says_so() -> None:
    col = collection(chunking=ChunkingStrategy.SEMANTIC)
    store = Store(col)
    with pytest.raises(NotWired) as caught:
        upload(ingest(store, Objects(a=b"text")), col, "a")
    assert caught.value.option_id == "knowledge.chunking.strategy.semantic" and not store.docs


def test_structure_chunks_keep_their_headings() -> None:
    parsed = ParsedDocument((ParsedSection(("Fees",), "Free."),))
    store = Store()
    version = type("V", (), {"id": uuid4(), "document_id": uuid4()})()
    chunks = run(ingest(store, Objects()).chunk(context(), version, parsed, ChunkingStrategy.STRUCTURE))
    assert [(c.heading_path, c.text, c.ordinal) for c in chunks] == [(("Fees",), "Free.", 0)]


def test_search_falls_back_to_words_and_never_asks_for_restricted() -> None:
    index = Index()
    search = KnowledgeSearch(index, Embeddings(wired=False), None)
    run(search.search(context(), "  ساعات العمل ", (), SearchMode.HYBRID, None, 500))
    query: IndexQuery = index.queries[0]
    assert query.vector is None and query.limit == 50 and query.folded_terms
    assert KnowledgeAudience.RESTRICTED not in query.audiences


class _BrokenReadEmbeddings:
    """The model path could not read what it needs (its route or secret in the database)."""

    async def embed(self, ctx, request):
        raise CouldNotTell("the model route")


class _ModelConnectionLost(KazSocialError, ConnectionError):
    """A model provider that is unreachable, as one wrapped error type."""


class _UnreachableModelEmbeddings:
    async def embed(self, ctx, request):
        raise _ModelConnectionLost("model unreachable")


def test_a_failed_read_behind_embedding_is_not_swallowed_into_words_only() -> None:
    # fix-sweep: a database read the embedding path needed is not "no model".
    index = Index()
    search = KnowledgeSearch(index, _BrokenReadEmbeddings(), None)
    with pytest.raises(CouldNotTell):
        run(search.search(context(), "when do you open", (), SearchMode.HYBRID, None, 50))
    assert index.queries == [], "the search must not continue on words alone after a failed read"


def test_a_model_connection_failure_still_falls_back_to_words() -> None:
    index = Index()
    search = KnowledgeSearch(index, _UnreachableModelEmbeddings(), None)
    run(search.search(context(), "when do you open", (), SearchMode.HYBRID, None, 50))
    query: IndexQuery = index.queries[0]
    assert query.vector is None and query.folded_terms


def test_a_hit_is_fenced_and_names_its_source_and_version() -> None:
    hit = KnowledgeHit(
        IndexedKind.CHUNK, uuid4(), "Open at nine.", 1.0,
        Citation(CitationKind.KNOWLEDGE_CHUNK, "c", title="Guide", version=3), KnowledgeAudience.PUBLIC)
    search = KnowledgeSearch(Index(), Embeddings(), None)
    cited = run(search.cite(context(), hit))
    assert (cited.title, cited.version, cited.quote) == ("Guide", 3, "Open at nine.")
    fenced = run(search.as_fenced(context(), (hit, replace(hit, audience=KnowledgeAudience.RESTRICTED))))
    assert len(fenced) == 1 and "v3" in fenced[0].origin and "public" in fenced[0].origin


def test_an_answer_is_approved_only_by_the_member_acting_and_withdrawn() -> None:
    store = Store()
    service = ApprovedAnswerService(store, Index(store))
    ctx = context()
    found = run(service.propose(ctx, ("When do you open?",), Bilingual("At nine.", "في التاسعة.")))
    assert store.answers[found].state is AnswerState.DRAFT
    assert run(service.match(ctx, "when do you open", None)) is None
    with pytest.raises(RefusedBeforeEffect):
        run(service.approve(ctx, found, uuid4()))
    run(service.approve(ctx, found, ctx.actor.id))
    matched: ApprovedAnswer = run(service.match(ctx, "When do you OPEN?", None))
    assert matched.id == ApprovedAnswerId(found)
    run(service.withdraw(ctx, found))
    assert run(service.match(ctx, "When do you open?", None)) is None


# -- the Postgres store's statements ----------------------------------------

class Session:
    def __init__(self, rows=()) -> None:
        self.sent: list[tuple[str, tuple]] = []

    async def fetch_all(self, sql, params=()):
        self.sent.append((sql, tuple(params)))
        return []

    async def fetch_one(self, sql, params=()):
        self.sent.append((sql, tuple(params)))
        return None

    async def execute(self, sql, params=()):
        self.sent.append((sql, tuple(params)))
        return 0


class Database:
    def __init__(self) -> None:
        self.session = Session()

    async def transaction(self, ctx, work, **kw):
        return await work(self.session)


def search_statements(vector, workspace=None) -> list[tuple[str, tuple]]:
    database = Database()
    query = IndexQuery("مكتب", ("المكتب",), vector, as_of=datetime.now(timezone.utc) - timedelta(0))
    run(PostgresKnowledgeStore({"database": database}).search_index(context(workspace), query))
    return database.session.sent


def test_every_search_statement_keeps_to_the_tenant_live_versions_and_workspace() -> None:
    sent = search_statements((1.0, 0.0), WorkspaceId(uuid4()))
    assert len(sent) == 3
    for sql, params in sent:
        assert sql.count("%s") == len(params)
        assert "tenant_id = %s" in sql and "c.visibility = 'tenant' or" in sql
    chunk_sql = sent[0][0]
    assert "d.current_version = v.version" in chunk_sql and "d.status" in chunk_sql
    assert "not c.archived" in chunk_sql
    assert "'مكتب':*" in str(sent[0][1]) and "'المكتب':*" in str(sent[0][1])


def test_search_without_a_vector_asks_by_words_only() -> None:
    assert not any("<=>" in sql for sql, _ in search_statements(None))


def test_a_write_to_a_collection_that_is_not_there_is_refused() -> None:
    store = PostgresKnowledgeStore({"database": Database()})
    with pytest.raises(RefusedBeforeEffect):
        run(store.archive_collection(context(), CollectionId(uuid4())))
