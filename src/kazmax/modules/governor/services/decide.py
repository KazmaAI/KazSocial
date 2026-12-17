"""The governor's one question: may this action happen now?

Every step runs in the fixed order of ``CHECK_ORDER`` and the first refusal ends the check. The
decision is logged before anything acts on it. Only an allowed decision becomes a ``Permit``, and
this module is the only place that creates one (``tests/test_kernel_gates.py`` checks it).
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import ConversationStorePort, NetworkPort, ProposedAction
from kazmax.modules.governor.kinds import require_action
from kazmax.modules.governor.ports import (
    ApprovalStore,
    Circuit,
    CircuitStorePort,
    Decision,
    DecisionId,
    DecisionLogPort,
    KillSwitchPort,
    PolicyStorePort,
    UseKind,
)


class Governor:
    """Decides, logs and permits. Implements ``GovernorService`` for the other modules."""

    def __init__(
        self,
        circuits: CircuitStorePort,
        decisions: DecisionLogPort,
        switches: KillSwitchPort,
        policies: PolicyStorePort,
        approvals: ApprovalStore,
        people: ConversationStorePort,
        network: NetworkPort,
        registries: object | None = None,
    ) -> None:
        self._circuits = circuits
        self._decisions = decisions
        self._switches = switches
        self._policies = policies
        self._approvals = approvals
        self._people = people
        self._network = network
        self._registries = registries

    async def decide(self, ctx: Context, proposed: ProposedAction, use: UseKind | None = None) -> Decision:
        """Every step of the check, in order; the decision is logged before it is returned."""
        if isinstance(proposed, ProposedAction):
            require_action(self._registries, proposed.action)
        not_wired("governor.decide")

    async def permit(self, ctx: Context, decision_id: DecisionId) -> Permit:
        """Leave for one allowed action, lasting seconds; refused for any other outcome.

        When the decision names an approval request, this refuses unless
        ``kazmax_request_permits`` is true: the request is approved, not yet
        executed, and its draft version or subject digest is still the live text.
        """
        not_wired("governor.permit")

    async def check_stop_all(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 1: an engaged stop-all switch for the organisation, workspace, account or action refuses."""
        not_wired("governor.check.stop_all")

    async def check_network_floors(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 2: the network's own rules, which no organisation setting can loosen."""
        not_wired("governor.check.network_floor")

    async def check_circuit(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None
    ) -> Decision | None:
        """Step 3: whether this person may use the agent for this use, and how much it may do alone."""
        not_wired("governor.check.circuit")

    async def check_feature(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 4: whether the feature is switched on for the organisation and the account."""
        not_wired("governor.check.feature")

    async def check_quota(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 5: quotas, rate limits, posting caps, quiet hours, blackouts and crisis mode."""
        not_wired("governor.check.quota")

    async def check_subject(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 6: the subject policies: allowed, careful or forbidden."""
        not_wired("governor.check.subject")

    async def check_moderation(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 7: the outgoing moderation checks."""
        not_wired("governor.check.moderation")

    async def check_approval(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 8: whether a person must approve first; an approval request is opened if so."""
        not_wired("governor.check.approval")

    async def save_circuit(self, ctx: Context, circuit: Circuit) -> None:
        """Add or change a circuit; the change is audited."""
        not_wired("governor.circuits")
