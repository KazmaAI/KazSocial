"""Drafts: written by people or by the agent, versioned, sent for approval."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.agent.ports import PromptRegistryPort
from kazsocial.modules.conversations.ports import DraftId
from kazsocial.modules.governor.ports import ApprovalStore
from kazsocial.modules.behaviour.ports import BehaviourStorePort
from kazsocial.modules.effects.ports import EffectJournalPort
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.knowledge.ports import KnowledgeIndexPort
from kazsocial.modules.models.ports import ChatModelPort
from kazsocial.modules.moderation.ports import ModerationClassifierPort
from kazsocial.modules.scheduling.ports import ScheduleStorePort
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort,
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

    async def from_link(self, ctx: Context, account_id: XAccountId, link: str) -> DraftId:
        """Draft from one post opened by its link. Off in every profile until X answers.

        Nothing about the author is stored.
        """
        not_wired("x.workflow.draft.from_link")

    async def import_native_drafts(self, ctx: Context, account_id: XAccountId) -> int:
        """Copy the account's drafts kept by X itself."""
        not_wired("x.workflow.draft.native_import")

    async def save_to_x(self, ctx: Context, draft_id: DraftId) -> EffectResult:
        """Save the draft in X's own drafts."""
        not_wired("x.workflow.draft.native_save")
