"""Document parsers.

Plain text, Markdown, HTML, CSV and JSON are read with the standard library.
Every other class is a stub until it is wired: each port method raises
``NotWired`` with the class's option id.

A wired parser reads its file from the object store given as ``objects`` in its
config, refuses one above its size limit before reading it, and raises
``RefusedBeforeEffect`` (reason ``unreadable_document``) for a file it cannot
read. What it returns is outside text. It parses in this process, in a worker
thread: there is no sandbox yet.
"""

from __future__ import annotations

import asyncio
import codecs
import csv
import io
import json
import re
from html.parser import HTMLParser

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.modules.knowledge.ports import (
    DocumentFormat,
    DocumentParserPort,
    ParsedDocument,
    ParsedSection,
)
from kazsocial.modules.models.ports import MediaRef

#: The largest file read, the most CSV rows and JSON values, the deepest nesting.
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
MAX_DEPTH = 64
MAX_OPEN_TAGS = 2_000
_ROWS_IN_A_SECTION = 20


def _broken(en: str, ar: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason="unreadable_document")


def _decode(data: bytes, language_hint: str | None) -> str:
    """UTF-8, UTF-16 with its mark, or Windows Arabic when the file is said to be Arabic."""
    try:
        if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            text = data.decode("utf-16")
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                if language_hint != "ar":
                    raise
                text = data.decode("cp1256")
    except UnicodeDecodeError:
        raise _broken("The file is not readable text.", "الملف ليس نصًا مقروءًا.") from None
    if "\x00" in text:
        raise _broken("The file is not readable text.", "الملف ليس نصًا مقروءًا.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


class _StdlibParser:
    """What the standard-library parsers share: the file, its limit and its text.

    Not an adapter of its own, so it needs no option.
    """

    #: The one format the class reads.
    reads: DocumentFormat

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        return frozenset({self.reads})

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        if format is not self.reads:
            raise _broken("This reader does not read that format.", "هذا القارئ لا يقرأ هذه الصيغة.")
        objects = self.config.get("objects")
        if objects is None:
            raise ConfigError("The parser has no object store. القارئ بلا مخزن ملفات.")
        found = await objects.head(ctx, source.key)
        if found is None:
            raise _broken("The file is not there.", "الملف غير موجود.")
        if found.size_bytes > MAX_BYTES:
            raise _broken("The file is too large.", "الملف أكبر من المسموح.")
        data = await objects.get(ctx, source.key)
        if len(data) > MAX_BYTES:
            raise _broken("The file is too large.", "الملف أكبر من المسموح.")
        return await asyncio.to_thread(self._read, data, language_hint)

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        raise NotImplementedError


def _sections(pairs: list[tuple[tuple[str, ...], str]]) -> tuple[ParsedSection, ...]:
    return tuple(ParsedSection(path, text.strip()) for path, text in pairs if text.strip())


_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")
_ACTIVE = re.compile(r"<(script|style)\b.*?(</\1\s*>|\Z)|<!--.*?(-->|\Z)", re.IGNORECASE | re.DOTALL)


def _markdown(text: str) -> tuple[str, tuple[ParsedSection, ...]]:
    pairs: list[tuple[tuple[str, ...], str]] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []
    fence = ""
    title = ""

    def close() -> None:
        pairs.append((tuple(name for _, name in path), _ACTIVE.sub(" ", "\n".join(lines))))
        lines.clear()

    for line in text.split("\n"):
        marked = _FENCE.match(line)
        if marked:
            fence = "" if fence == marked.group(1) else fence or marked.group(1)
        heading = None if fence else _HEADING.match(line)
        if heading is None:
            lines.append(line)
            continue
        close()
        level = len(heading.group(1))
        name = _ACTIVE.sub(" ", heading.group(2)).strip().rstrip("#").strip()
        path[:] = [(at, held) for at, held in path if at < level] + [(level, name)]
        title = title or (name if level == 1 else "")
    close()
    return title, _sections(pairs)


#: Elements whose content is never kept, and elements with no content at all.
_DROPPED = frozenset({"script", "style", "noscript", "template", "iframe", "object", "svg",
                      "canvas", "math", "select", "textarea", "button"})
_VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                   "source", "track", "wbr", "param"})
_BLOCK = frozenset({"p", "div", "li", "ul", "ol", "table", "tr", "section", "article", "br",
                    "blockquote", "pre", "header", "footer", "nav", "main", "aside", "dt", "dd"})
#: Elements a new one of the same kind closes without an end tag.
_IMPLIED = frozenset({"p", "li", "tr", "td", "th", "option", "dt", "dd"})
_LEVELS = {f"h{n}": n for n in range(1, 7)}
_HIDING = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.IGNORECASE)


class _PageText(HTMLParser):
    """The visible text of a page, under its headings. No attribute is kept."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.open: list[tuple[str, bool]] = []
        self.hidden = 0
        self.path: list[tuple[int, str]] = []
        self.text: list[str] = []
        self.heading: list[str] | None = None
        self.title: list[str] = []
        self.pairs: list[tuple[tuple[str, ...], str]] = []

    def close_section(self) -> None:
        joined = "".join(self.text)
        joined = re.sub(r"[^\S\n]+", " ", joined)
        joined = re.sub(r"\s*\n\s*", "\n\n", joined)
        self.pairs.append((tuple(name for _, name in self.path), joined))
        self.text = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag in _BLOCK:
            self.text.append("\n")
        if tag in _VOID:
            return
        if tag in _IMPLIED and self.open and self.open[-1][0] == tag:
            self._pop()
        given = dict(attrs)
        hides = (tag in _DROPPED or "hidden" in given or given.get("aria-hidden") == "true"
                 or bool(_HIDING.search(given.get("style") or "")))
        if len(self.open) >= MAX_OPEN_TAGS:
            raise _broken("The page is nested too deeply.", "الصفحة متداخلة أكثر من المسموح.")
        self.open.append((tag, hides))
        self.hidden += hides
        if tag in _LEVELS and not self.hidden:
            self.close_section()
            self.heading = []
        if tag in ("td", "th"):
            self.text.append(" | ")

    def handle_startendtag(self, tag, attrs) -> None:
        if tag in _BLOCK:
            self.text.append("\n")

    def handle_endtag(self, tag) -> None:
        if tag in _LEVELS and self.heading is not None:
            name = " ".join("".join(self.heading).split())
            level = _LEVELS[tag]
            self.path = [(at, held) for at, held in self.path if at < level]
            if name:
                self.path.append((level, name))
            self.heading = None
        if any(held == tag for held, _ in self.open):
            while self._pop() != tag:
                pass
        if tag in _BLOCK:
            self.text.append("\n")

    def _pop(self) -> str:
        tag, hides = self.open.pop()
        self.hidden -= hides
        return tag

    def handle_data(self, data) -> None:
        if self.hidden:
            return
        if self.open and self.open[-1][0] == "title":
            self.title.append(data)
        elif self.heading is not None:
            self.heading.append(data)
        else:
            self.text.append(data)


def _html(text: str) -> tuple[str, tuple[ParsedSection, ...]]:
    page = _PageText()
    try:
        page.feed(text)
        page.close()
    except (AssertionError, ValueError):
        raise _broken("The page could not be read.", "تعذّرت قراءة الصفحة.") from None
    page.close_section()
    found = _sections(page.pairs)
    if not found and page.path:
        found = (ParsedSection((), " ".join(name for _, name in page.path)),)
    return " ".join("".join(page.title).split()), found


def _csv(text: str) -> tuple[str, tuple[ParsedSection, ...]]:
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows: list[list[str]] = []
    try:
        for row in csv.reader(io.StringIO(text), dialect):
            if len(rows) > MAX_ROWS:
                raise _broken("The table has too many rows.", "صفوف الجدول أكثر من المسموح.")
            if any(cell.strip() for cell in row):
                rows.append(row)
    except csv.Error:
        raise _broken("The table could not be read.", "تعذّرت قراءة الجدول.") from None
    if not rows:
        return "", ()
    header, body = rows[0], rows[1:]
    lines = [
        "; ".join(
            f"{header[at].strip()}: {cell.strip()}" if at < len(header) and header[at].strip()
            else cell.strip()
            for at, cell in enumerate(row) if cell.strip())
        for row in body
    ] or ["; ".join(header)]
    return "", _sections([
        ((), "\n".join(lines[at:at + _ROWS_IN_A_SECTION]))
        for at in range(0, len(lines), _ROWS_IN_A_SECTION)
    ])


def _flatten(value: object, path: str, depth: int, out: list[str]) -> None:
    if depth > MAX_DEPTH or len(out) > MAX_ROWS:
        raise _broken("The JSON is too large or too deep.", "ملف JSON أكبر أو أعمق من المسموح.")
    if isinstance(value, dict):
        for key, held in value.items():
            _flatten(held, f"{path}.{key}" if path else str(key), depth + 1, out)
    elif isinstance(value, list):
        for at, held in enumerate(value):
            _flatten(held, f"{path}.{at + 1}" if path else str(at + 1), depth + 1, out)
    elif value is not None:
        said = value if isinstance(value, str) else json.dumps(value)
        out.append(f"{path}: {said}" if path else said)


def _json(text: str) -> tuple[str, tuple[ParsedSection, ...]]:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        raise _broken("The JSON could not be read.", "تعذّرت قراءة ملف JSON.") from None
    if isinstance(value, dict):
        parts = [(str(key), held) for key, held in value.items()]
    elif isinstance(value, list):
        parts = [(str(at + 1), held) for at, held in enumerate(value)]
    else:
        parts = [("", value)]
    pairs, lines = [], []
    for name, held in parts:
        found: list[str] = []
        _flatten(held, name, 1, found)
        lines.extend(found)
        if len(lines) > MAX_ROWS:
            raise _broken("The JSON is too large or too deep.", "ملف JSON أكبر أو أعمق من المسموح.")
        pairs.append(((), "\n".join(found)))
    joined = "\n\n".join(text for _, text in pairs if text)
    # A NUL can be written as an escape, and the database takes none.
    if "\x00" in joined:
        raise _broken("The JSON could not be read.", "تعذّرت قراءة ملف JSON.")
    return "", _sections([((), joined)])


class PdfParser(Adapter, DocumentParserPort):
    """PDF reader. Stub: every method raises NotWired.

    pypdf and pdfplumber in the sandbox; Arabic text order fixed; scans flagged for OCR.
    """

    option_id = "knowledge.parser.pdf"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class DocxParser(Adapter, DocumentParserPort):
    """Word reader. Stub: every method raises NotWired.

    python-docx.
    """

    option_id = "knowledge.parser.docx"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class XlsxParser(Adapter, DocumentParserPort):
    """Excel reader. Stub: every method raises NotWired.

    openpyxl, read-only, formulas as values.
    """

    option_id = "knowledge.parser.xlsx"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class PptxParser(Adapter, DocumentParserPort):
    """PowerPoint reader. Stub: every method raises NotWired.

    python-pptx, with speaker notes.
    """

    option_id = "knowledge.parser.pptx"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class HtmlParser(_StdlibParser, Adapter, DocumentParserPort):
    """Web page reader: the visible text under its headings.

    Scripts, styles, frames, forms' controls, hidden elements and every attribute are dropped.
    """

    option_id = "knowledge.parser.html"
    reads = DocumentFormat.HTML

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _html(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class MarkdownParser(_StdlibParser, Adapter, DocumentParserPort):
    """Markdown reader, by headings. Raw script, style and comments are dropped."""

    option_id = "knowledge.parser.markdown"
    reads = DocumentFormat.MARKDOWN

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _markdown(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class TextParser(_StdlibParser, Adapter, DocumentParserPort):
    """Plain text reader."""

    option_id = "knowledge.parser.text"
    reads = DocumentFormat.TXT

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        found = _sections([((), _decode(data, language_hint))])
        return ParsedDocument(found, language=language_hint)


class CsvParser(_StdlibParser, Adapter, DocumentParserPort):
    """CSV reader: each row with the header's names, in groups of rows."""

    option_id = "knowledge.parser.csv"
    reads = DocumentFormat.CSV

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _csv(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class JsonParser(_StdlibParser, Adapter, DocumentParserPort):
    """JSON reader: each value with its path."""

    option_id = "knowledge.parser.json"
    reads = DocumentFormat.JSON

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _json(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class EmailParser(Adapter, DocumentParserPort):
    """Email reader. Stub: every method raises NotWired.

    The standard library email package (EML), attachments listed, not opened.
    """

    option_id = "knowledge.parser.email"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class OpenDocumentParser(Adapter, DocumentParserPort):
    """OpenDocument reader. Stub: every method raises NotWired.

    odfpy for ODT, ODS and ODP.
    """

    option_id = "knowledge.parser.opendocument"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class RtfParser(Adapter, DocumentParserPort):
    """Rich text reader. Stub: every method raises NotWired.

    striprtf.
    """

    option_id = "knowledge.parser.rtf"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class EpubParser(Adapter, DocumentParserPort):
    """E-book reader. Stub: every method raises NotWired.

    ebooklib.
    """

    option_id = "knowledge.parser.epub"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class LegacyOfficeParser(Adapter, DocumentParserPort):
    """Older Office files reader. Stub: every method raises NotWired.

    LibreOffice headless in the sandbox converts DOC and XLS before reading.
    """

    option_id = "knowledge.parser.legacy_office"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class UnstructuredParser(Adapter, DocumentParserPort):
    """Unstructured. Stub: every method raises NotWired.

    The unstructured library in process, or the Unstructured API.
    """

    option_id = "knowledge.parser.unstructured"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class DoclingParser(Adapter, DocumentParserPort):
    """Docling. Stub: every method raises NotWired.

    IBM's Docling in process: layout, tables and reading order.
    """

    option_id = "knowledge.parser.docling"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class TikaParser(Adapter, DocumentParserPort):
    """Apache Tika. Stub: every method raises NotWired.

    A self-hosted Apache Tika server for every format it reads.
    """

    option_id = "knowledge.parser.tika"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class AzureLayoutParser(Adapter, DocumentParserPort):
    """Azure AI Document Intelligence layout. Stub: every method raises NotWired.

    The prebuilt-layout model (Markdown output, tables, Arabic).
    """

    option_id = "knowledge.parser.azure_document_intelligence"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class GoogleDocumentAiParser(Adapter, DocumentParserPort):
    """Google Document AI layout. Stub: every method raises NotWired.

    The Layout Parser processor.
    """

    option_id = "knowledge.parser.google_document_ai"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class LlamaParseParser(Adapter, DocumentParserPort):
    """LlamaParse. Stub: every method raises NotWired.

    The LlamaParse API; the file goes to a third party.
    """

    option_id = "knowledge.parser.llamaparse"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()
