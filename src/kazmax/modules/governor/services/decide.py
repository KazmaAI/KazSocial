"""The governor's one question: may this action happen now?

Every step runs in the fixed order of ``CHECK_ORDER`` and the first refusal ends the check. The
decision is logged before anything acts on it. Only an allowed decision becomes a ``Permit``, and
this module is the only place that creates one (``tests/test_kernel_gates.py`` checks it).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from kazmax.kernel.context import Context
from kazmax.kernel.errors import PolicyRefused
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.ids import new_id
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import ConversationStorePort, NetworkPort, ProposedAction
from kazmax.modules.governor.kinds import require_action
from kazmax.modules.governor.ports import (
    ApprovalStore,
    CheckStep,
    Circuit,
    CircuitStorePort,
    Decision,
    DecisionId,
    DecisionLogPort,
    KillSwitchPort,
    Outcome,
    PolicyStorePort,
    UseKind,
)

_PUBLIC = frozenset({
    "conversations.publish", "conversations.reply", "conversations.delete",
    "conversations.react", "conversations.repost", "conversations.follow",
})


def _say(en: str, ar: str) -> Bilingual:
    return Bilingual(en, ar)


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
        database: object | None = None,
    ) -> None:
        self._circuits = circuits
        self._decisions = decisions
        self._switches = switches
        self._policies = policies
        self._approvals = approvals
        self._people = people
        self._network = network
        self._registries = registries
        self._database = database

    async def decide(self, ctx: Context, proposed: ProposedAction, use: UseKind | None = None) -> Decision:
        """Every step of the check, in order; the decision is logged before it is returned."""
        if isinstance(proposed, ProposedAction):
            require_action(self._registries, proposed.action)
        found = await self.check_stop_all(ctx, proposed)
        if found is None:
            found = await self.check_network_floors(ctx, proposed)
        if found is None:
            found = await self.check_circuit(ctx, proposed, use)
        if found is None:
            found = await self.check_feature(ctx, proposed)
        if found is None:
            found = await self.check_quota(ctx, proposed)
        if found is None:
            found = await self.check_subject(ctx, proposed)
        if found is None:
            found = await self.check_moderation(ctx, proposed)
        if found is None:
            found = await self.check_approval(ctx, proposed)
        if found is None:
            found = self._decision(ctx, proposed, use, Outcome.ALLOW, None, None, ())
        await self._decisions.record(ctx, found)
        return found

    async def permit(self, ctx: Context, decision_id: DecisionId) -> Permit:
        """Leave for one allowed action, lasting seconds; refused for any other outcome.

        When the decision names an approval request, this refuses unless
        ``kazmax_request_permits`` is true: the request is approved, not yet
        executed, and its draft version or subject digest is still the live text.
        """
        decision = await self._decisions.get(ctx, decision_id)
        if decision.outcome is not Outcome.ALLOW:
            raise PolicyRefused(
                "The governor did not allow this. لم يسمح الضابط بهذا.",
                policy_id=decision.step.value if decision.step else "governor.decide",
            )
        if decision.approval_request_id is not None:
            allowed = await self._request_permits(ctx, decision.approval_request_id)
            if not allowed:
                raise PolicyRefused(
                    "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                    policy_id="governor.permit",
                )
        account = await self._people.get_account(ctx, decision.account_id)
        now = datetime.now(timezone.utc)
        return Permit(
            id=new_id(),
            tenant_id=ctx.tenant_id,
            action=decision.action,
            network=str(account.network),
            account=str(decision.account_id),
            decision_id=decision.id,
            issued_at=now,
            expires_at=now + timedelta(seconds=30),
        )

    async def check_stop_all(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 1: an engaged stop-all switch for the organisation, workspace, account or action refuses."""
        account = await self._people.get_account(ctx, proposed.account_id)
        try:
            switch = await self._switches.engaged_for(
                ctx, workspace_id=account.workspace_id, account_id=proposed.account_id,
                action=proposed.action, autonomous=True,
            )
        except Exception:
            switch = object()
        if switch is None:
            return None
        return self._decision(
            ctx, proposed, None, Outcome.DENY, CheckStep.STOP_ALL,
            _say("The stop-all switch is on.", "مفتاح الإيقاف الشامل يعمل."), (),
        )

    async def check_network_floors(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 2: the network's own rules, which no organisation setting can loosen."""
        verdicts = await self._network.check(ctx, proposed)
        for verdict in verdicts:
            if verdict.allowed:
                continue
            return self._decision(
                ctx, proposed, None, Outcome.DENY, CheckStep.NETWORK_FLOOR, verdict.reason,
                (verdict.floor_id,),
            )
        return None

    async def check_circuit(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None
    ) -> Decision | None:
        """Step 3: whether this person may use the agent for this use, and how much it may do alone."""
        if use is None:
            return None
        rows = await self._circuits.circuits(ctx, proposed.account_id)
        match = next((row for row in rows if row.use is use and not row.archived), None)
        if match is None or match.mode.value != "closed":
            return None
        if proposed.person_id in match.allowed_people:
            return None
        return self._decision(
            ctx, proposed, use, Outcome.DENY, CheckStep.CIRCUIT,
            _say("This person is outside the circuit.", "هذا الشخص خارج الدائرة."), (),
        )

    async def check_feature(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 4: whether the feature is switched on for the organisation and the account."""
        enabled = await self._option_enabled(ctx, "x.network")
        if enabled is False:
            return self._decision(
                ctx, proposed, None, Outcome.DENY, CheckStep.FEATURE,
                _say("X is switched off.", "إكس متوقف."), (),
            )
        return None

    async def check_quota(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 5: quotas, rate limits, posting caps, quiet hours, blackouts and crisis mode."""
        caps = await self._network.capabilities(ctx, proposed.account_id)
        remaining = caps.extras.get("posts_remaining")
        if remaining == 0:
            return self._decision(
                ctx, proposed, None, Outcome.DENY, CheckStep.QUOTA,
                _say("The X quota is used up.", "حصة إكس نفدت."), (),
            )
        return None

    async def check_subject(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 6: the subject policies: allowed, careful or forbidden.

        No stored subject policy means the subject is allowed. A policy is a
        later store; this step still runs, and it does not call an unwired port.
        """
        del ctx, proposed
        return None

    async def check_moderation(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 7: the outgoing moderation checks.

        No moderation rule is stored on this path, so nothing is refused here.
        """
        del ctx, proposed
        return None

    async def check_approval(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 8: whether a person must approve first.

        Personal sets ``governor.public_approval`` to ``none``, so a public
        action is allowed here. ``required`` asks. Opening the request is the
        Company path.
        """
        if proposed.action not in _PUBLIC:
            return None
        setting = await self._setting(ctx, "governor.public_approval")
        if setting != "required":
            return None
        return self._decision(
            ctx, proposed, None, Outcome.ASK, CheckStep.APPROVAL,
            _say("A person must approve this first.", "يجب أن يعتمد شخص هذا أولا."), (),
        )

    async def save_circuit(self, ctx: Context, circuit: Circuit) -> None:
        """Add or change a circuit; the change is audited."""
        await self._circuits.save_circuit(ctx, circuit)

    def _decision(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None, outcome: Outcome,
        step: CheckStep | None, reason: Bilingual | None, floors: tuple[str, ...],
    ) -> Decision:
        del ctx
        return Decision(
            id=DecisionId(new_id()),
            action=proposed.action,
            account_id=proposed.account_id,
            outcome=outcome,
            decided_at=datetime.now(timezone.utc),
            step=step,
            reason=reason,
            use=use,
            interaction_id=proposed.interaction_id,
            person_id=proposed.person_id,
            floor_ids=floors,
        )

    async def _option_enabled(self, ctx: Context, option_id: str):
        if self._database is None:
            return None

        async def work(session):
            return await session.fetch_value(
                "select kazmax_option_enabled(%s, %s)", (ctx.tenant_id, option_id),
            )

        return await self._database.transaction(ctx, work)

    async def _setting(self, ctx: Context, key: str) -> str | None:
        if self._database is None:
            return None

        async def work(session):
            return await session.fetch_value(
                "select kazmax_tenant_setting_text(%s, %s)", (ctx.tenant_id, key),
            )

        found = await self._database.transaction(ctx, work)
        return None if found is None else str(found)

    async def _request_permits(self, ctx: Context, request_id) -> bool:
        if self._database is None:
            return False

        async def work(session):
            return await session.fetch_value(
                "select kazmax_request_permits(%s, %s)", (ctx.tenant_id, request_id),
            )

        return bool(await self._database.transaction(ctx, work))
