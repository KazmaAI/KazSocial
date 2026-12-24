"""Media for X: checked, uploaded in chunks, described and labelled."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.models.ports import ChatModelPort
from kazsocial.modules.storage.ports import ObjectStorePort
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XMediaCategory, XMediaId, XMediaRecord, XPolicyDecision,
    XSensitiveKind,
)


class XMediaService:
    """Uploads pictures, GIFs and videos, with alt text required and content warnings."""

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, objects: ObjectStorePort, models: ChatModelPort,
    ) -> None:
        self._api = api
        self._records = records
        self._objects = objects
        self._models = models

    async def check(
        self, ctx: Context, account_id: XAccountId, object_id: UUID, category: XMediaCategory,
    ) -> XPolicyDecision:
        """The media policy and X's limits for the category."""
        not_wired("x.workflow.media.check")

    async def upload(
        self, ctx: Context, account_id: XAccountId, object_id: UUID, *, category: XMediaCategory,
        alt_text: str = "",
    ) -> XMediaRecord:
        """INIT, APPEND, FINALIZE and STATUS; the file comes from the object store."""
        not_wired("x.workflow.media.upload")

    async def wait_until_ready(self, ctx: Context, media_id: XMediaId) -> XMediaRecord:
        """Poll STATUS until done or failed."""
        not_wired("x.workflow.media.processing")

    async def set_alt_text(self, ctx: Context, media_id: XMediaId, alt_text: str) -> None:
        """Set the alt text on X."""
        not_wired("x.workflow.media.alt_text")

    async def suggest_alt_text(self, ctx: Context, media_id: XMediaId, locale: Locale) -> str:
        """A vision model's description, never published without a person."""
        not_wired("x.workflow.media.describe")

    async def mark_sensitive(
        self, ctx: Context, media_id: XMediaId, kinds: frozenset[XSensitiveKind],
    ) -> None:
        """Set X's content warnings on the media."""
        not_wired("x.workflow.media.sensitive")

    async def add_subtitles(
        self, ctx: Context, media_id: XMediaId, subtitles_object_id: UUID, language: str,
    ) -> None:
        """Upload a subtitles file and attach it."""
        not_wired("x.workflow.media.subtitles")

    async def refresh_expired(self, ctx: Context, media_id: XMediaId) -> XMediaRecord:
        """X forgets unused media after a day; upload it again before posting."""
        not_wired("x.workflow.media.reupload")

    async def add_to_library(self, ctx: Context, media_id: XMediaId, name: str) -> EffectResult:
        """Add to the library."""
        not_wired("x.workflow.media.library")
