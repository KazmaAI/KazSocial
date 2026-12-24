"""Document parsers.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.knowledge.ports import DocumentFormat, DocumentParserPort, ParsedDocument
from kazsocial.modules.models.ports import MediaRef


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


class HtmlParser(Adapter, DocumentParserPort):
    """Web page reader. Stub: every method raises NotWired.

    trafilatura for the main text, with the page's headings.
    """

    option_id = "knowledge.parser.html"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class MarkdownParser(Adapter, DocumentParserPort):
    """Markdown reader. Stub: every method raises NotWired.

    markdown-it-py, by headings.
    """

    option_id = "knowledge.parser.markdown"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class TextParser(Adapter, DocumentParserPort):
    """Plain text reader. Stub: every method raises NotWired.

    The standard library, with encoding detection.
    """

    option_id = "knowledge.parser.text"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class CsvParser(Adapter, DocumentParserPort):
    """CSV reader. Stub: every method raises NotWired.

    The standard library csv module, one chunk per row group.
    """

    option_id = "knowledge.parser.csv"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


class JsonParser(Adapter, DocumentParserPort):
    """JSON reader. Stub: every method raises NotWired.

    The standard library.
    """

    option_id = "knowledge.parser.json"

    async def parse_document(
        self, ctx: Context, source: MediaRef, format: DocumentFormat, language_hint: str | None
    ) -> ParsedDocument:
        self._not_wired()

    async def formats(self, ctx: Context) -> frozenset[DocumentFormat]:
        self._not_wired()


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
