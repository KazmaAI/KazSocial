"""Showing and exporting what is kept about a person (data subject access)."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.memory.ports import ExportFormat, MemoryLifecyclePort, NetworkPersonId, PersonExport
from kazsocial.modules.models.ports import MediaRef


class MemoryExportService:
    """Everything kept about a person, for staff and for the person."""

    def __init__(self, lifecycle: MemoryLifecyclePort) -> None:
        self._lifecycle = lifecycle

    async def export_person(self, ctx: Context, person_id: NetworkPersonId) -> PersonExport:
        """Every memory of a person, with sources and speakers."""
        return await self._lifecycle.export_person(ctx, person_id)

    async def export_file(self, ctx: Context, person_id: NetworkPersonId, format: ExportFormat) -> MediaRef:
        """The export as a file in the object store, for a data subject request."""
        not_wired("memory.export.file")

    async def access_report(self, ctx: Context, person_id: NetworkPersonId, locale: Locale) -> str:
        """A plain account of what is kept, why and for how long, in *locale*."""
        found = await self._lifecycle.export_person(ctx, person_id)
        counts = (len(found.facts), len(found.episodes), len(found.notes), len(found.history),
                  len(found.entities), int(found.summary is not None))
        if locale is Locale.AR:
            return (
                "ما نحتفظ به عنك: الحقائق {0}، التفاعلات {1}، ملاحظات الموظفين {2}، "
                "التغييرات {3}، الكيانات {4}، الملخصات {5}. يُحفظ بموافقتك لخدمتك، ويبقى إلى أن "
                "تنتهي مدة الاحتفاظ التي حددتها الجهة أو تسحب موافقتك أو تطلب حذفه."
            ).format(*counts)
        return (
            "What we keep about you: facts {0}, interactions {1}, staff notes {2}, changes {3}, "
            "entities {4}, summaries {5}. It is kept with your consent to serve you, until the "
            "organisation's retention period ends, you withdraw consent, or you ask us to delete it."
        ).format(*counts)
