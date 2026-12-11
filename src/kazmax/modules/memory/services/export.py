"""Showing and exporting what is kept about a person (data subject access)."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Locale
from kazmax.ports.analytics import ExportFormat
from kazmax.modules.conversations.ports import NetworkPersonId
from kazmax.modules.memory.ports import NetworkPersonId, MemoryLifecyclePort, PersonExport
from kazmax.modules.models.ports import MediaRef


class MemoryExportService:
    """Everything kept about a person, for staff and for the person."""

    def __init__(self, lifecycle: MemoryLifecyclePort) -> None:
        self._lifecycle = lifecycle

    async def export_person(self, ctx: Context, person_id: NetworkPersonId) -> PersonExport:
        """Every memory of a person, with sources and speakers."""
        not_wired("memory.export.person")

    async def export_file(self, ctx: Context, person_id: NetworkPersonId, format: ExportFormat) -> MediaRef:
        """The export as a file in the object store, for a data subject request."""
        not_wired("memory.export.file")

    async def access_report(self, ctx: Context, person_id: NetworkPersonId, locale: Locale) -> str:
        """A plain account of what is kept, why and for how long, in *locale*."""
        not_wired("memory.export.access_report")
