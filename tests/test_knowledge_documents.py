"""PDF and Word files, the pinned web reader, deleted files, and workspaces that go.

No database and no network. Every file is made up here, byte by byte.
"""

from __future__ import annotations

import asyncio
import io
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import DeliveryNotStarted, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.knowledge.adapters import parsers
from kazsocial.modules.knowledge.ports import (
    Citation,
    CitationKind,
    DocumentFormat,
    IndexedKind,
    KnowledgeAudience,
    KnowledgeHit,
    ParsedDocument,
    SearchMode,
)
from kazsocial.modules.knowledge.services.lifecycle import KnowledgeLifecycle
from kazsocial.modules.knowledge.services.search import KnowledgeSearch
from kazsocial.modules.models.ports import MediaRef
from kazsocial.modules.security.adapters.http import PinnedPageReader, open_local_stream
from kazsocial.modules.security.ports import OutboundResponse
from kazsocial.modules.storage.adapters.objects.scanners import ClamAvScanner
from kazsocial.modules.storage.ports import ObjectInfo, ScanStatus

MODULES = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"


def run(work):
    return asyncio.run(work)


def context() -> Context:
    return Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, uuid4()), "trace")


class Objects:
    def __init__(self, data: bytes = b"") -> None:
        self.files = {"f": data}
        self.held: set[str] = set()

    async def head(self, ctx, key):
        data = self.files.get(key)
        return None if data is None else ObjectInfo(key, len(data), "application/octet-stream")

    async def get(self, ctx, key):
        return self.files[key]

    async def delete(self, ctx, key):
        if key in self.held:
            raise RefusedBeforeEffect("held", reason="legal_hold")
        return self.files.pop(key, None) is not None


def parse(parser_class, data: bytes, format: DocumentFormat) -> ParsedDocument:
    parser = parser_class({"objects": Objects(data)})
    return run(parser.parse_document(context(), MediaRef("f", "x"), format, None))


def reason(parser_class, data: bytes, format: DocumentFormat) -> str:
    with pytest.raises(RefusedBeforeEffect) as caught:
        parse(parser_class, data, format)
    return caught.value.reason


# -- made-up files -----------------------------------------------------------

_ARABIC = {"A": "0633", "B": "0644", "C": "0627", "D": "0645"}  # seen, lam, alef, meem


def pdf(*pages: str) -> bytes:
    """A PDF with one text line a page; codes A to D read as Arabic letters."""
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap "
            "1 begincodespacerange <00> <FF> endcodespacerange "
            f"{len(_ARABIC)} beginbfchar "
            + " ".join(f"<{ord(c):02X}> <{u}>" for c, u in _ARABIC.items())
            + " endbfchar endcmap end end")

    def stream(text: str) -> str:
        return f"<< /Length {len(text)} >>\nstream\n{text}\nendstream"

    count = len(pages)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Count %d /Kids [%s] >>" % (
            count, " ".join(f"{5 + 2 * at} 0 R" for at in range(count))),
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 4 0 R >>",
        stream(cmap),
    ]
    for at, line in enumerate(pages):
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {6 + 2 * at} 0 R >>")
        objects.append(stream(f"BT /F1 12 Tf 20 200 Td ({line}) Tj ET" if line else ""))
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(out)


def word() -> bytes:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_heading("الرسوم", level=1)
    document.add_paragraph("الخدمة مجانية")
    hidden = document.add_paragraph().add_run("do not keep this")
    hidden.font.hidden = True
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "pen"
    table.rows[0].cells[1].text = "2"
    saved = io.BytesIO()
    document.save(saved)
    return saved.getvalue()


def rezipped(data: bytes, name: str, content: bytes, how: int = zipfile.ZIP_DEFLATED) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            new.writestr(info.filename, old.read(info))
        new.writestr(name, content, compress_type=how)
    return out.getvalue()


# -- PDF --------------------------------------------------------------------

def test_a_pdf_is_read_by_page_with_arabic_in_reading_order() -> None:
    pytest.importorskip("pypdf")
    # Painted left to right, as a right-to-left word is: meem, alef, lam, seen.
    found = parse(parsers.PdfParser, pdf("DCBA", "Open at nine"), DocumentFormat.PDF)
    assert [s.page for s in found.sections] == [1, 2] and found.page_count == 2
    assert found.sections[0].text.strip() == "سلام"
    assert "Open at nine" in found.sections[1].text


def test_a_scanned_pdf_says_it_needs_ocr() -> None:
    pytest.importorskip("pypdf")
    found = parse(parsers.PdfParser, pdf(""), DocumentFormat.PDF)
    assert found.sections == () and found.needs_ocr


def test_a_broken_or_too_long_pdf_is_refused(monkeypatch) -> None:
    pytest.importorskip("pypdf")
    assert reason(parsers.PdfParser, b"%PDF-1.7 nothing", DocumentFormat.PDF) == "unreadable_document"
    monkeypatch.setattr(parsers, "MAX_PAGES", 1)
    assert reason(parsers.PdfParser, pdf("a", "b"), DocumentFormat.PDF) == "unreadable_document"


# -- Word -------------------------------------------------------------------

def test_a_word_file_keeps_headings_and_tables_and_drops_hidden_text() -> None:
    found = parse(parsers.DocxParser, word(), DocumentFormat.DOCX)
    text = " ".join(s.text for s in found.sections)
    assert found.sections[0].heading_path == ("الرسوم",)
    assert "الخدمة مجانية" in text and "pen | 2" in text and "do not keep" not in text


@pytest.mark.parametrize("name,content,how", [
    ("word/extra.xml", b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "c">]><a/>', zipfile.ZIP_DEFLATED),
    ("word/media/x.bin", b"x" * 100, zipfile.ZIP_BZIP2),
])
def test_a_word_file_with_a_trap_is_refused(name, content, how) -> None:
    data = rezipped(word(), name, content, how)
    assert reason(parsers.DocxParser, data, DocumentFormat.DOCX) == "unreadable_document"


def test_a_word_file_that_unpacks_too_large_is_refused(monkeypatch) -> None:
    data = rezipped(word(), "word/media/big.bin", b"0" * 1_000_000)
    monkeypatch.setattr(parsers, "MAX_UNPACKED", 500_000)
    assert reason(parsers.DocxParser, data, DocumentFormat.DOCX) == "unreadable_document"


# -- the web reader ----------------------------------------------------------

class Http:
    def __init__(self, body: bytes, mime: str, status: int = 200) -> None:
        self.asked: list = []
        self.answer = OutboundResponse(status, {"content-type": mime}, body)

    async def request(self, ctx, request):
        self.asked.append(request)
        return self.answer


def test_the_reader_keeps_the_visible_text_and_asks_safely() -> None:
    http = Http("<title>ساعات</title><p>نفتح</p><script>x()</script><p hidden>no</p>".encode(),
                "text/html; charset=utf-8")
    page = run(PinnedPageReader({"http": http}).read_url(context(), "https://example.org/a", 1000))
    assert page.title == "ساعات" and page.text == "نفتح" and page.mime_type == "text/html"
    asked = http.asked[0]
    assert asked.method == "GET" and not asked.follow_checked_redirects  # the reader follows them
    assert not (asked.allow_http or asked.allow_private or asked.local_only)


def test_the_reader_returns_no_text_for_other_content_and_cuts_long_text() -> None:
    reader = PinnedPageReader({"http": Http(b"\x00\x01", "application/zip")})
    assert run(reader.read_url(context(), "https://example.org/z", 10)).text == ""
    reader = PinnedPageReader({"http": Http(b"abcdefgh", "text/plain")})
    page = run(reader.read_url(context(), "https://example.org/t", 4))
    assert page.text == "abcd" and page.truncated


# -- deleted files -----------------------------------------------------------

class Queue:
    def __init__(self, *keys: str) -> None:
        self.keys = list(keys)

    async def files_to_remove(self, ctx, limit):
        return tuple(self.keys[:limit])

    async def file_gone(self, ctx, key):
        self.keys.remove(key)


def test_a_file_the_store_will_not_delete_stays_queued() -> None:
    objects = Objects()
    objects.files = {"a": b"1", "b": b"2"}
    objects.held = {"b"}
    queue = Queue("a", "b", "gone-already")
    removed = run(KnowledgeLifecycle(queue, None, objects).remove_deleted_files(context()))
    assert removed == 2 and queue.keys == ["b"] and list(objects.files) == ["b"]


# -- search and the schema ----------------------------------------------------

def test_a_question_in_one_language_searches_both() -> None:
    class Index:
        async def search_index(self, ctx, query):
            self.query = query
            return ()

    index = Index()
    run(KnowledgeSearch(index, None, None).search(context(), "متى", (), SearchMode.FULL_TEXT, "ar", 5))
    assert index.query.language is None


@pytest.mark.parametrize("module,name,tables", [
    ("knowledge", "0003_workspaces_and_files.sql", ("kb_collections", "approved_answers")),
    ("models", "0002_workspace_goes.sql", ("model_routes", "model_budgets")),
])
def test_what_belongs_to_a_workspace_goes_with_it(module, name, tables) -> None:
    sql = " ".join((MODULES / module / "migrations" / name).read_text(encoding="utf-8").split())
    for table in tables:
        assert f"alter table {table} drop constraint {table}_tenant_id_workspace_id_fkey" in sql
        assert (f"alter table {table} add constraint {table}_tenant_id_workspace_id_fkey "
                "foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) "
                "on delete cascade") in sql


def test_an_internal_passage_is_never_offered_as_a_quote() -> None:
    hit = KnowledgeHit(
        IndexedKind.CHUNK, uuid4(), "made-up internal note", 1.0,
        Citation(CitationKind.KNOWLEDGE_CHUNK, "c1", quote="made-up internal note"),
        KnowledgeAudience.INTERNAL)
    search = KnowledgeSearch(None, None, None)
    assert run(search.cite(context(), hit)).quote == ""
    assert run(search.as_fenced(context(), (hit,)))[0].origin.endswith(":internal:do-not-quote")


def test_the_reader_follows_redirects_and_says_where_it_ended() -> None:
    class Moved:
        def __init__(self) -> None:
            self.asked: list = []

        async def request(self, ctx, request):
            self.asked.append(request.url)
            if request.url.endswith("/a"):
                return OutboundResponse(302, {"location": "/b"}, b"")
            return OutboundResponse(200, {"content-type": "text/plain"}, b"here")

    http = Moved()
    page = run(PinnedPageReader({"http": http}).read_url(context(), "https://example.org/a", 10))
    assert page.final_url == "https://example.org/b" and page.text == "here"


# -- the malware scanner -------------------------------------------------------

class Clamd:
    """A made-up clamd: what it is sent, and one answer."""

    def __init__(self, answer: bytes) -> None:
        self.answer, self.sent = answer, bytearray()

    async def connect(self):
        reader = asyncio.StreamReader()
        reader.feed_data(self.answer)
        reader.feed_eof()
        clamd = self

        class Writer:
            def write(self, data):
                clamd.sent += data

            async def drain(self):
                return None

            def close(self):
                return None

        return reader, Writer()


@pytest.mark.parametrize("answer,status,signature", [
    (b"stream: OK\0", ScanStatus.CLEAN, None),
    (b"stream: Made-Up.Test-Signature FOUND\0", ScanStatus.INFECTED, "Made-Up.Test-Signature"),
    (b"INSTREAM size limit exceeded. ERROR\0", ScanStatus.ERROR, None),
    (b"", ScanStatus.ERROR, None),
])
def test_the_scanner_speaks_instream_and_only_ok_is_clean(answer, status, signature) -> None:
    async def work():
        clamd = Clamd(answer)
        verdict = await ClamAvScanner({"connect": clamd.connect}).scan(context(), b"abc")
        return verdict, bytes(clamd.sent)

    verdict, sent = run(work())
    assert (verdict.status, verdict.signature) == (status, signature)
    assert sent == b"zINSTREAM\0" + b"\0\0\0\x03abc" + b"\0\0\0\0"


def test_a_scanner_that_cannot_be_reached_passes_nothing() -> None:
    async def refused():
        raise ConnectionRefusedError

    scanner = ClamAvScanner({"connect": refused})
    assert run(scanner.scan(context(), b"abc")).status is ScanStatus.ERROR
    assert run(scanner.health()) is False


def test_the_scanner_is_dialled_on_this_network_only() -> None:
    with pytest.raises(DeliveryNotStarted):
        run(open_local_stream("93.184.215.14", 3310))
