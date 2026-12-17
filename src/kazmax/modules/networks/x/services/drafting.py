"""Drafts: written by people or by the agent, versioned, sent for approval."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.modules.agent.ports import PromptRegistryPort
from kazmax.modules.conversations.ports import DraftId
from kazmax.modules.governor.ports import ApprovalStore
from kazmax.modules.behaviour.ports import BehaviourStorePort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.knowledge.ports import KnowledgeIndexPort
from kazmax.modules.models.ports import ChatModelPort
from kazmax.modules.moderation.ports import ModerationClassifierPort
from kazmax.modules.scheduling.ports import ScheduleStorePort
from kazmax.modules.networks.x.ports import (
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
