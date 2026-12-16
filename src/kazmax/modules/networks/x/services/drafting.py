"""Drafts: written by people or by the agent, versioned, sent for approval."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Locale
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.agent.ports import PromptRegistryPort
from kazmax.modules.governor.ports import ApprovalStore
from kazmax.modules.behaviour.ports import BehaviourStorePort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.knowledge.ports import KnowledgeIndexPort
from kazmax.modules.models.ports import ChatModelPort
from kazmax.modules.moderation.ports import ModerationClassifierPort
from kazmax.modules.scheduling.ports import ScheduleStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XDraftBrief, XDraftContent, XDraftId, XDraftRecord,
    XDraftSource, XDraftState, XDraftVersionRecord, XPublicationKind,
)


class XDraftingService:
    """Writes, versions and schedules drafts before they are approved and published."""

    def __init__(
        self, records: XContentRecordsPort, api: XApiPort, journal: EffectJournalPort,
        behaviour: BehaviourStorePort, moderation: ModerationClassifierPort, models: ChatModelPort,
        prompts: PromptRegistryPort, knowledge: KnowledgeIndexPort, approvals: ApprovalStore,
        schedules: ScheduleStorePort, outbox: OutboxPort,
    ) -> None:
        self._records = records
        self._api = api
        self._journal = journal
        self._behaviour = behaviour
        self._moderation = moderation
        self._models = models
        self._prompts = prompts
        self._knowledge = knowledge
        self._approvals = approvals
        self._schedules = schedules
        self._outbox = outbox

    async def create(
        self, ctx: Context, account_id: XAccountId, content: XDraftContent, *,
        kind: XPublicationKind = XPublicationKind.POST, source: XDraftSource = XDraftSource.MEMBER,
    ) -> XDraftRecord:
        """Start a draft with its first version."""
        not_wired("x.workflow.draft.create")

    async def revise(
        self, ctx: Context, draft_id: XDraftId, content: XDraftContent, *, note: str = "",
    ) -> XDraftVersionRecord:
        """Add a version; earlier versions are kept."""
        not_wired("x.workflow.draft.revise")

    async def draft(self, ctx: Context, draft_id: XDraftId) -> XDraftRecord:
        """One draft."""
        not_wired("x.workflow.draft.get")

    async def drafts(
        self, ctx: Context, account_id: XAccountId, page: PageRequest, *,
        states: frozenset[XDraftState] = frozenset(),
    ) -> PageOf[XDraftRecord]:
        """Drafts, newest first."""
        not_wired("x.workflow.draft.list")

    async def versions(self, ctx: Context, draft_id: XDraftId) -> tuple[XDraftVersionRecord, ...]:
        """Every version of a draft."""
        not_wired("x.workflow.draft.versions")

    async def restore_version(self, ctx: Context, draft_id: XDraftId, number: int) -> XDraftVersionRecord:
        """Make an earlier version current, as a new version."""
        not_wired("x.workflow.draft.restore")

    async def discard(self, ctx: Context, draft_id: XDraftId) -> None:
        """Discard a draft; it stays in the audit trail."""
        not_wired("x.workflow.draft.discard")

    async def generate(self, ctx: Context, account_id: XAccountId, brief: XDraftBrief) -> XDraftRecord:
        """The agent drafts under the account's persona, stances and subject policy."""
        not_wired("x.workflow.draft.generate")

    async def generate_thread(self, ctx: Context, account_id: XAccountId, brief: XDraftBrief) -> XDraftRecord:
        """The agent drafts a thread."""
        not_wired("x.workflow.draft.generate_thread")

    async def generate_variants(
        self, ctx: Context, draft_id: XDraftId, count: int = 3,
    ) -> tuple[XDraftVersionRecord, ...]:
        """Alternative versions for a person to choose from."""
        not_wired("x.workflow.draft.variants")

    async def translate(self, ctx: Context, draft_id: XDraftId, locale: Locale) -> XDraftVersionRecord:
        """A new version in the other language, for a person to check."""
        not_wired("x.workflow.draft.translate")

    async def submit_for_approval(self, ctx: Context, draft_id: XDraftId) -> UUID:
        """Hand the draft to the approval policy; the approval request id."""
        not_wired("x.workflow.draft.submit")

    async def schedule(self, ctx: Context, draft_id: XDraftId, at: datetime) -> None:
        """Book the draft into the schedule."""
        not_wired("x.workflow.draft.schedule")

    async def unschedule(self, ctx: Context, draft_id: XDraftId) -> None:
        """Take the draft out of the schedule."""
        not_wired("x.workflow.draft.unschedule")

    async def import_native_drafts(self, ctx: Context, account_id: XAccountId) -> int:
        """Copy the account's drafts kept by X itself."""
        not_wired("x.workflow.draft.native_import")

    async def save_to_x(self, ctx: Context, draft_id: XDraftId) -> EffectResult:
        """Save the draft in X's own drafts."""
        not_wired("x.workflow.draft.native_save")
