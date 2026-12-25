"""Document parsers.

Plain text, Markdown, HTML, CSV and JSON are read with the standard library,
PDF with pypdf and Word with python-docx (the optional group ``documents``).
Every other class is a stub until it is wired: each port method raises
``NotWired`` with the class's option id.

A wired parser reads its file from the object store given as ``objects`` in its
config, refuses one above its size limit before reading it, and raises
``RefusedBeforeEffect`` (reason ``unreadable_document``) for a file it cannot
read. What it returns is outside text. It parses in this process, in a worker
thread, with a time limit: there is no sandbox yet. No link, macro, field
code or embedded file of a document is followed or run.
"""

from __future__ import annotations

import asyncio
import codecs
import csv
import io
import json
import re
import time
import unicodedata
import zipfile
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
#: PDF and Word: the largest file, seconds, pages and characters of text read.
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_SECONDS = 60.0
MAX_PAGES = 1000
MAX_TEXT = 3_000_000
#: A Word file is a zip: the most parts, and the most they may unpack to, in all and as XML.
MAX_PARTS = 2000
MAX_UNPACKED = 100 * 1024 * 1024
MAX_XML = 20 * 1024 * 1024
#: One compressed stream of a PDF may unpack to this.
_PDF_STREAM = 20 * 1024 * 1024


def _broken(en: str, ar: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason="unreadable_document")


def _too_slow() -> RefusedBeforeEffect:
    return _broken("The file took too long to read.", "استغرقت قراءة الملف وقتًا أطول من المسموح.")


def _too_large() -> RefusedBeforeEffect:
    return _broken("The file is too large.", "الملف أكبر من المسموح.")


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


class _FileParser:
    """What the wired parsers share: the file, its limit and its text.

    Not an adapter of its own, so it needs no option.
    """

    #: The one format the class reads.
    reads: DocumentFormat
    #: The name of the module's limit on the file's size.
    limit = "MAX_BYTES"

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
        most = globals()[self.limit]
        if found.size_bytes > most:
            raise _broken("The file is too large.", "الملف أكبر من المسموح.")
        data = await objects.get(ctx, source.key)
        if len(data) > most:
            raise _broken("The file is too large.", "الملف أكبر من المسموح.")
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._read, data, language_hint), MAX_SECONDS + 5)
        except TimeoutError:
            raise _too_slow() from None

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


#: Arabic presentation forms, which some PDF files hold in place of the letters.
_FORMS = re.compile("[\ufb50-\ufdff\ufe70-\ufefc]+")


def _clean(text: str) -> str:
    """Letters for presentation forms, and nothing the database cannot take."""
    text = _FORMS.sub(lambda found: unicodedata.normalize("NFKC", found.group()), text)
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8").strip()


def _unpacked(data: bytes, deadline: float) -> bytes:
    """The same Word package, rebuilt from what each part really unpacks to, within the limits.

    The sizes a zip declares are not to be trusted, so each part is read in
    small pieces and the reader is given only what was counted here.
    """
    rebuilt = io.BytesIO()
    total = xml = 0
    with zipfile.ZipFile(io.BytesIO(data)) as package, zipfile.ZipFile(rebuilt, "w") as out:
        parts = package.infolist()
        if len(parts) > MAX_PARTS or len({part.filename for part in parts}) != len(parts):
            raise _too_large()
        for part in parts:
            # Only these two unpack in bounded steps. A locked part cannot be checked.
            if part.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or part.flag_bits & 1:
                raise _broken("The file could not be read.", "تعذّرت قراءة الملف.")
            is_xml = part.filename.lower().endswith((".xml", ".rels"))
            held, tail = [], b""
            with package.open(part) as member:
                while piece := member.read(65536):
                    total += len(piece)
                    xml += len(piece) if is_xml else 0
                    if total > MAX_UNPACKED or xml > MAX_XML:
                        raise _too_large()
                    if time.monotonic() > deadline:
                        raise _too_slow()
                    # A Word part never declares a document type, and entities come with one.
                    # A zero byte is UTF-16 or UTF-32, where the words below would hide.
                    if is_xml and (b"\x00" in piece or b"<!DOCTYPE" in tail + piece):
                        raise _broken("The file could not be read.", "تعذّرت قراءة الملف.")
                    tail = piece[-8:]
                    held.append(piece)
            out.writestr(part.filename, b"".join(held))
    return rebuilt.getvalue()


_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def _hidden(run) -> bool:
    mark = run.find(f"{_WORD}rPr/{_WORD}vanish")
    return mark is not None and mark.get(_WORD + "val") not in ("0", "false", "off")


def _words_of(element, out: list[str]) -> None:
    """The visible text under *element*: no field code, deleted, moved or hidden text."""
    for child in element.iterchildren():
        tag = child.tag
        if tag == _WORD + "t":
            out.append(child.text or "")
        elif tag == _WORD + "tab":
            out.append(" ")
        elif tag in (_WORD + "br", _WORD + "cr"):
            out.append("\n")
        elif tag in (_FALLBACK, _WORD + "moveFrom", _WORD + "pPr", _WORD + "rPr"):
            continue
        elif tag == _WORD + "r" and _hidden(child):
            continue
        else:
            if tag == _WORD + "p":
                out.append("\n")
            _words_of(child, out)


class _WordBody:
    """A Word body read in order into sections under its headings; a table row is a line."""

    def __init__(self, styles: dict[str, str], deadline: float) -> None:
        self.styles = styles
        self.deadline = deadline
        self.path: list[tuple[int, str]] = []
        self.lines: list[str] = []
        self.pairs: list[tuple[tuple[str, ...], str]] = []
        self.size = 0
        self.title = ""

    def text_of(self, element) -> str:
        if time.monotonic() > self.deadline:
            raise _too_slow()
        found: list[str] = []
        _words_of(element, found)
        text = _clean("".join(found))
        self.size += len(text)
        if self.size > MAX_TEXT:
            raise _too_large()
        return text

    def close(self) -> None:
        self.pairs.append((tuple(name for _, name in self.path), "\n\n".join(self.lines)))
        self.lines = []

    def walk(self, element) -> None:
        for child in element.iterchildren():
            if child.tag == _WORD + "p":
                self.paragraph(child)
            elif child.tag == _WORD + "tbl":
                for row in child.iter(_WORD + "tr"):
                    cells = [self.text_of(cell) for cell in row.iter(_WORD + "tc")]
                    if any(cells):
                        self.lines.append(" | ".join(cells))
            else:
                self.walk(child)  # Content controls and the like wrap paragraphs.

    def paragraph(self, element) -> None:
        text = self.text_of(element)
        named = element.find(f"{_WORD}pPr/{_WORD}pStyle")
        style = "" if named is None else named.get(_WORD + "val", "")
        style = self.styles.get(style, style).lower()
        heading = re.fullmatch(r"heading ?([1-9])", style)
        level = int(heading.group(1)) if heading else (1 if style == "title" else 0)
        if not level or not text:
            if text:
                self.lines.append(text)
            return
        self.close()
        self.path = [(at, name) for at, name in self.path if at < level] + [(level, text)]
        self.title = self.title or (text if level == 1 else "")


class PdfParser(_FileParser, Adapter, DocumentParserPort):
    """PDF reader: the text of each page, in reading order. A scan comes back with ``needs_ocr``.

    pypdf, within limits on each unpacked stream, pages, text and time.
    """

    option_id = "knowledge.parser.pdf"
    reads = DocumentFormat.PDF
    limit = "MAX_DOCUMENT_BYTES"

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        import pypdf

        deadline = time.monotonic() + MAX_SECONDS

        def watch(*_: object) -> None:
            if time.monotonic() > deadline:
                raise _too_slow()

        sections: list[ParsedSection] = []
        size = 0
        try:
            with pypdf.apply_configuration(
                maximum_declared_stream_length=_PDF_STREAM,
                array_based_stream_maximum_output_length=_PDF_STREAM,
                zlib_maximum_output_length=_PDF_STREAM, lzw_maximum_output_length=_PDF_STREAM,
                run_length_maximum_output_length=_PDF_STREAM, brotli_maximum_output_length=_PDF_STREAM,
                ascii85_maximum_output_length=_PDF_STREAM, jbig2_maximum_output_length=_PDF_STREAM,
                jbig2dec_binary=None,
            ):
                reader = pypdf.PdfReader(io.BytesIO(data))
                if reader.is_encrypted:
                    raise _broken("The file is locked.", "الملف محمي بكلمة مرور.")
                pages = len(reader.pages)
                if pages > MAX_PAGES:
                    raise _too_large()
                for number, page in enumerate(reader.pages, 1):
                    watch()
                    text = _clean(page.extract_text(visitor_operand_before=watch))
                    size += len(text)
                    if size > MAX_TEXT:
                        raise _too_large()
                    if text:
                        sections.append(ParsedSection((), text, number))
        except RefusedBeforeEffect:
            raise
        except Exception:  # noqa: BLE001 - the library's words may quote the file
            raise _broken("The PDF could not be read.", "تعذّرت قراءة ملف PDF.") from None
        return ParsedDocument(
            tuple(sections), language=language_hint, page_count=pages, needs_ocr=not sections,
            metadata={"pages_without_text": str(pages - len(sections))})


class DocxParser(_FileParser, Adapter, DocumentParserPort):
    """Word reader: the body's paragraphs and tables, under their headings.

    python-docx, over a package first unpacked within limits. Headers, footers,
    footnotes and comments are not read.
    """

    option_id = "knowledge.parser.docx"
    reads = DocumentFormat.DOCX
    limit = "MAX_DOCUMENT_BYTES"

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        import docx

        deadline = time.monotonic() + MAX_SECONDS
        try:
            document = docx.Document(io.BytesIO(_unpacked(data, deadline)))
            body = _WordBody({s.style_id: s.name or "" for s in document.styles}, deadline)
            body.walk(document.element.body)
            body.close()
        except RefusedBeforeEffect:
            raise
        except Exception:  # noqa: BLE001 - the library's words may quote the file
            raise _broken("The Word file could not be read.", "تعذّرت قراءة ملف Word.") from None
        sections = _sections(body.pairs)
        return ParsedDocument(
            sections, title=body.title, language=language_hint, needs_ocr=not sections)


class HtmlParser(_FileParser, Adapter, DocumentParserPort):
    """Web page reader: the visible text under its headings.

    Scripts, styles, frames, forms' controls, hidden elements and every attribute are dropped.
    """

    option_id = "knowledge.parser.html"
    reads = DocumentFormat.HTML

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _html(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class MarkdownParser(_FileParser, Adapter, DocumentParserPort):
    """Markdown reader, by headings. Raw script, style and comments are dropped."""

    option_id = "knowledge.parser.markdown"
    reads = DocumentFormat.MARKDOWN

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _markdown(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class TextParser(_FileParser, Adapter, DocumentParserPort):
    """Plain text reader."""

    option_id = "knowledge.parser.text"
    reads = DocumentFormat.TXT

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        found = _sections([((), _decode(data, language_hint))])
        return ParsedDocument(found, language=language_hint)


class CsvParser(_FileParser, Adapter, DocumentParserPort):
    """CSV reader: each row with the header's names, in groups of rows."""

    option_id = "knowledge.parser.csv"
    reads = DocumentFormat.CSV

    def _read(self, data: bytes, language_hint: str | None) -> ParsedDocument:
        title, sections = _csv(_decode(data, language_hint))
        return ParsedDocument(sections, title=title, language=language_hint)


class JsonParser(_FileParser, Adapter, DocumentParserPort):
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
