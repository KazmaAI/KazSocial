"""The run loop. A stub: it names the order and raises NotWired.

Order, when wired: match flows, classify question or task, apply
``services.rules``, ask the governor, and only then call the agent. A permit
is required for every outward action. The store records ids, not message text.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.conversations.ports import InteractionId
from kazmax.modules.flows.ports import Flow, FlowId, FlowRunId, FlowStorePort


class FlowService:
    """Creates flows and runs the ones that match. Nothing here is wired."""

    def __init__(self, store: FlowStorePort) -> None:
        self._store = store

    async def create(self, ctx: Context, flow: Flow) -> FlowId:
        """Store a flow."""
        not_wired("flows.create")

    async def update(self, ctx: Context, flow: Flow) -> None:
        """Replace a flow's trigger, conditions, action and approval."""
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
        """
        not_wired("flows.run")

    async def reply_now(self, ctx: Context, interaction_id: InteractionId) -> None:
        """Send the approved reply for this interaction.

        Flows can ask the governor and can read the draft. A network sends
        through ``NetworkPort`` after the permit. Conversations cannot ask
        the governor: the governor sits above it.
        """
        not_wired("flows.reply_now")

    async def draft_from_brief(self, ctx: Context, interaction_id: InteractionId) -> None:
        """The agent drafts from a brief. Flows can ask the agent. Any network."""
        not_wired("flows.draft_from_brief")

    async def draft_thread(self, ctx: Context, interaction_id: InteractionId) -> None:
        """The agent drafts a thread from a brief."""
        not_wired("flows.draft_thread")

    async def draft_variants(self, ctx: Context, interaction_id: InteractionId) -> None:
        """The agent suggests other wordings."""
        not_wired("flows.draft_variants")

    async def translate_draft(self, ctx: Context, interaction_id: InteractionId) -> None:
        """The agent writes the draft in the other language."""
        not_wired("flows.translate_draft")

    async def quote_now(self, ctx: Context, interaction_id: InteractionId) -> None:
        """Send the approved quote of this interaction. Same path as a reply."""
        not_wired("flows.quote_now")
