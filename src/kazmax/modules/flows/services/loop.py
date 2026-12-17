"""The run loop. A stub: it names the order and raises NotWired.

Order, when wired: match flows, classify question or task, apply
``services.rules``, ask the governor, and only then call the agent. A permit
is required for every outward action. The store records ids, not message text.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Locale
from kazmax.modules.conversations.ports import (
    ConnectedAccountId, ConversationId, ConversationStorePort, DraftBrief, DraftId, DraftVersion,
    InteractionId, NetworkPersonId,
)
from kazmax.modules.flows.kinds import require_flow_action
from kazmax.modules.flows.ports import Flow, FlowId, FlowRunId, FlowStorePort


class FlowService:
    """Creates flows and runs the ones that match. Nothing here is wired."""

    def __init__(
        self, store: FlowStorePort, conversations: ConversationStorePort | None = None,
        registries: object | None = None,
    ) -> None:
        self._store = store
        self._conversations = conversations
        self._registries = registries

    async def create(self, ctx: Context, flow: Flow) -> FlowId:
        """Store a flow."""
        if isinstance(flow, Flow):
            require_flow_action(self._registries, flow.action_id)
        not_wired("flows.create")

    async def update(self, ctx: Context, flow: Flow) -> None:
        """Replace a flow's trigger, conditions, action and approval."""
        if isinstance(flow, Flow):
            require_flow_action(self._registries, flow.action_id)
        not_wired("flows.update")

    async def pause(self, ctx: Context, flow_id: FlowId) -> None:
        """Stop matching until resumed."""
        not_wired("flows.pause")

    async def resume(self, ctx: Context, flow_id: FlowId) -> None:
        """Match again."""
        not_wired("flows.resume")

    async def archive(self, ctx: Context, flow_id: FlowId) -> None:
        """Keep the flow and stop matching it."""
        not_wired("flows.archive")

    async def match(self, ctx: Context, interaction_id: InteractionId) -> list[FlowId]:
        """Flows whose trigger and conditions match this interaction. Any network."""
        not_wired("flows.match")

    async def run(self, ctx: Context, interaction_id: InteractionId) -> FlowRunId:
        """Match, classify, ask the governor, and record one run.

        A question uses ``flows.answer``. A task uses ``flows.draft``.
        ``flows.tag`` needs consent and refuses a sensitive trait.
        ``flows.send_private`` requires that the person wrote first.
        Automatic approval does not skip the governor. A reply claims
        ``flow_answers`` in the same transaction as the run. Refused and failed
        release it. Unknown keeps it. The database rejects a reply with no slot.
        A refused or dismissed reply asks
        ``ConversationStorePort.release_interaction_text``.
        """
        not_wired("flows.run")

    async def reply_now(
        self, ctx: Context, interaction_id: InteractionId, draft_id: DraftId,
    ) -> EffectResult:
        """Send *draft_id* as the reply to this interaction.

        An approved template is copied into the draft before this call, so the
        method names the draft. The result is what the network did. A handled
        reply asks ``ConversationStorePort.release_interaction_text``. The job
        ``clear_expired_private_text`` still clears rows whose expiry passed.
        """
        not_wired("flows.reply_now")

    async def draft_from_brief(
        self, ctx: Context, account_id: ConnectedAccountId, brief: DraftBrief,
    ) -> DraftId:
        """The agent writes one draft from *brief*. The stored draft is ``conversations.draft.get``."""
        not_wired("flows.draft_from_brief")

    async def draft_thread(
        self, ctx: Context, account_id: ConnectedAccountId, brief: DraftBrief,
    ) -> tuple[DraftId, ...]:
        """The agent writes one draft per post of a thread."""
        not_wired("flows.draft_thread")

    async def draft_variants(
        self, ctx: Context, draft_id: DraftId, count: int = 3,
    ) -> tuple[DraftVersion, ...]:
        """Alternative versions for a person to choose from."""
        not_wired("flows.draft_variants")

    async def translate_draft(
        self, ctx: Context, draft_id: DraftId, language: Locale,
    ) -> DraftVersion:
        """A new version in *language*."""
        not_wired("flows.translate_draft")

    async def quote_now(
        self, ctx: Context, interaction_id: InteractionId, draft_id: DraftId,
    ) -> EffectResult:
        """Send *draft_id* as a quote of this interaction. Same result as a reply.

        A handled quote asks ``ConversationStorePort.release_interaction_text``.
        """
        not_wired("flows.quote_now")

    async def reply_private(
        self, ctx: Context, conversation_id: ConversationId, draft_id: DraftId,
    ) -> EffectResult:
        """Send *draft_id* in this private conversation, after a permit.

        The wording is the draft. The result is what the network did. A handled
        reply asks ``ConversationStorePort.release_interaction_text`` for the
        interaction the draft answers.
        """
        not_wired("flows.reply_private")

    async def send_private(
        self, ctx: Context, account_id: ConnectedAccountId, person_id: NetworkPersonId,
        draft_id: DraftId,
    ) -> EffectResult:
        """Send *draft_id* to this person, after a permit, only if they wrote first.

        The wording is the draft. The result is what the network did. Expired
        private text stays the job ``clear_expired_private_text``.
        """
        not_wired("flows.send_private")
