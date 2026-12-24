"""Export writers.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.analytics.ports import ExportedFile, ExportFormat, ExportTable, ExportWriterPort
from kazsocial.kernel.base import Adapter


class CsvExport(Adapter, ExportWriterPort):
    """CSV export. Stub: every method raises NotWired.

    The standard library csv module, UTF-8 with a byte-order mark so Excel reads Arabic.
    """

    option_id = "analytics.export.csv"

    async def write_export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        self._not_wired()


class XlsxExport(Adapter, ExportWriterPort):
    """Excel export. Stub: every method raises NotWired.

    openpyxl, right-to-left sheets for Arabic.
    """

    option_id = "analytics.export.xlsx"

    async def write_export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        self._not_wired()


class JsonExport(Adapter, ExportWriterPort):
    """JSON export. Stub: every method raises NotWired.

    The standard library.
    """

    option_id = "analytics.export.json"

    async def write_export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        self._not_wired()


class PdfExport(Adapter, ExportWriterPort):
    """PDF export. Stub: every method raises NotWired.

    WeasyPrint with shaped Arabic text and embedded fonts.
    """

    option_id = "analytics.export.pdf"

    async def write_export(self, ctx: Context, table: ExportTable, format: ExportFormat) -> ExportedFile:
        self._not_wired()
