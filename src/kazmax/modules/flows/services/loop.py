"""The run loop. A stub: it names the order and raises NotWired.

Order, when wired: match flows, classify question or task, apply
``services.rules``, ask the governor, and only then call the agent. A permit
is required for every outward action. The store records ids, not message text.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from kazmax.kernel.context import Context
from kazmax.kernel.registry import RegistryKind
from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError, NotWired, PolicyRefused, not_wired
from kazmax.kernel.fence import FenceSource, FencedText
from kazmax.kernel.i18n import Locale
from kazmax.kernel.ids import new_id
from kazmax.modules.agent.ports import AgentRequest
from kazmax.modules.behaviour.ports import DraftKind
from kazmax.modules.conversations.ports import (
    ConnectedAccountId, ConversationStorePort, Draft, DraftBrief, DraftId,
    DraftState, DraftVersion, InteractionId, MessageTemplateId, NetworkPersonId, OutgoingContent,
    ProposedAction, Publication, PublicationState, ReplyWindow, ThreadStatus, Visibility,
    content_digest, floor_gap, floor_verdict_problem, network_floors,
)
from kazmax.modules.effects.ports import (
    IN_FLIGHT_EFFECT, STALE_EFFECT, EffectIntent, EffectStatus,
)
from kazmax.modules.flows.adapters import flow_sql
from kazmax.modules.flows.kinds import require_flow_action
from kazmax.modules.flows.services.dispatch import perform_network
from kazmax.modules.flows.ports import (
    AskKind, Flow, FlowAnswer, FlowId, FlowRun, FlowRunId, FlowRunStatus, FlowStatus,
    FlowStorePort, LimitScope,
)
from kazmax.modules.governor.ports import Outcome as GovernorOutcome
from kazmax.modules.governor.ports import UseKind

_NETWORK_ACTION = {
    "flows.answer": "conversations.reply",
    "flows.send_private": "conversations.send_private",
}


def _network_action_for(registries: object, flow_action: str) -> str | None:
    """The network action a flow action sends. None when it sends nothing.

    The two shared flow actions map to the shared network actions. A module's
    own flow action is its own network action, registered as both. A stored
    row that names an action which is not a registered flow action sends
    nothing, so an approval, a deletion or another non-flow action is refused
    at run time, not only when it is created.
    """
    if not flow_action:
        return None
    if registries is not None:
        try:
            registries.get(RegistryKind.FLOW_ACTIONS, flow_action)  # type: ignore[attr-defined]
        except (KeyError, AttributeError, TypeError):
            return None
    shared = _NETWORK_ACTION.get(flow_action)
    if shared is not None:
        return shared
    if registries is None:
        return None
    try:
        registries.get(RegistryKind.ACTION_KINDS, flow_action)  # type: ignore[attr-defined]
    except (KeyError, AttributeError, TypeError):
        return None
    return flow_action


#: The same ids as ``conversations.kinds.PUBLIC_ACTIONS``. Flows may not import that module.
_PUBLIC = frozenset({
    "conversations.publish",
    "conversations.reply",
    "conversations.delete",
    "conversations.react",
    "conversations.repost",
    "conversations.follow",
})
#: The shared private action. A private interaction may run it. Flows may not import
#: conversations, so the shared ids are mirrored here beside the public ones.
_PRIVATE = frozenset({"conversations.send_private"})
#: A closed approval that must not send. The waiting run is refused.
#: Superseded and escalated are not here: the run stays for a replacement.
_CLOSED = frozenset({"rejected", "expired", "cancelled", "changes_requested"})
_PRIVATE_REFUSAL = {
    "flows.send_private": (
        "The private send does not match this person and account. "
        "الإرسال الخاص لا يطابق هذا الشخص وهذا الحساب."
    ),
    "conversations.floor.private_opt_out": (
        "This person opted out or is restricted. هذا الشخص أوقف الرسائل أو مقيّد."
    ),
    "conversations.person.restricted": (
        "This person opted out or is restricted. هذا الشخص أوقف الرسائل أو مقيّد."
    ),
    "conversations.person.unreadable": (
        "This person opted out or is restricted. هذا الشخص أوقف الرسائل أو مقيّد."
    ),
    "conversations.floor.reply_window": (
        "The reply window is closed. نافذة الرد مغلقة."
    ),
    "runtime.dispatch": (
        "The private conversation has no id. المحادثة الخاصة بلا معرّف."
    ),
}


class FlowService:
    """Creates flows and runs the ones that match. Nothing here is wired."""

    def __init__(
        self, store: FlowStorePort, conversations: ConversationStorePort | None = None,
        registries: object | None = None, governor: object | None = None,
        effects: object | None = None, network: object | None = None, drafting: object | None = None,
        approvals: object | None = None, adapters: object | None = None,
        modules: object | None = None,
    ) -> None:
        self._store = store
        self._conversations = conversations
        self._registries = registries
        self._governor = governor
        self._effects = effects
        self._network = network
        self._drafting = drafting
        self._approvals = approvals
        self._adapters = adapters
        self._modules = modules
        if approvals is not None and hasattr(approvals, "_resume"):
            approvals._resume = self._resume_completed

    async def _apply_reconciliation(
        self, ctx, effect_id, account_id, network_id, result, *,
        checked_by: str, post_key: str | None = None,
    ):
        """Write one network check onto its effect, publication and run."""
        return await flow_sql.apply_reconciliation(
            self._store, ctx, effect_id, account_id, network_id, result,
            checked_by=checked_by, post_key=post_key,
        )

    async def create(self, ctx: Context, flow: Flow) -> FlowId:
        """Store a flow."""
        if isinstance(flow, Flow):
            require_flow_action(self._registries, flow.action_id)
        return await self._store.create_flow(ctx, flow)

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
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        account = await self._conversations.get_account(ctx, interaction.account_id)
        found = []
        for flow in await self._store.list_flows(ctx, status=FlowStatus.ACTIVE):
            if not _trigger_matches(
                self._registries, str(account.network), flow.trigger_id, interaction.kind,
            ):
                continue
            if flow.network_id and flow.network_id != str(account.network):
                continue
            if flow.interaction_kind and flow.interaction_kind != interaction.kind:
                continue
            if not await self._conditions(ctx, flow, interaction, account):
                continue
            found.append(flow.id)
        return found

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
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        matched = await self.match(ctx, interaction_id)
        if not matched:
            raise PolicyRefused(
                "No flow matches this interaction. لا تدفق يطابق هذا التفاعل.",
                policy_id="flows.match",
            )
        flow = await self._store.get_flow(ctx, matched[0])
        action = flow.action_id
        if action == "flows.draft":
            return await self._keep_draft(ctx, interaction, flow)
        network_action = _network_action_for(self._registries, action)
        if network_action is None:
            raise PolicyRefused(
                "This flow action is not sent from here. هذا الإجراء لا يُرسل من هنا.",
                policy_id="flows.action",
            )
        self._refuse_public(interaction, network_action)
        outside = FencedText(
            FenceSource.NETWORK_MENTION, interaction.text, origin=interaction.external_id,
            language=interaction.language,
        )
        output = await self._drafting.draft_reply(ctx, AgentRequest(
            trigger=flow.trigger_id, kind=DraftKind.REPLY, outside=(outside,),
            account_id=interaction.account_id, language=interaction.language,
        ))
        now = datetime.now(timezone.utc)
        draft = Draft(
            id=DraftId(new_id()), account_id=interaction.account_id, action=network_action,
            state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
        )
        version = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=output.text,
            language=output.language or "en", written_at=now, by_agent=True,
        )
        await self._conversations.create_draft(ctx, draft, version)
        run_id, _result = await self._send(
            ctx, interaction, draft, version, flow, action, network_action,
        )
        return run_id

    async def reply_now(
        self, ctx: Context, interaction_id: InteractionId, draft_id: DraftId,
    ) -> EffectResult:
        """Send *draft_id* as the reply to this interaction.

        An approved template is copied into the draft before this call, so the
        method names the draft. The result is what the network did. A handled
        reply asks ``ConversationStorePort.release_interaction_text``. The job
        ``clear_expired_private_text`` still clears rows whose expiry passed.
        """
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        draft = await self._conversations.get_draft(ctx, draft_id)
        version = (await self._conversations.versions(ctx, draft_id))[-1]
        matched = await self.match(ctx, interaction_id)
        flow = await self._store.get_flow(ctx, matched[0]) if matched else None
        _run_id, result = await self._send(
            ctx, interaction, draft, version, flow, "flows.answer", "conversations.reply",
        )
        return result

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
        draft = await self._conversations.get_draft(ctx, draft_id)
        if draft.in_reply_to is None:
            raise PolicyRefused(
                "A private send names the message it answers. الإرسال الخاص يسمّي الرسالة التي يرد عليها.",
                policy_id="flows.send_private",
            )
        interaction = await self._conversations.get_interaction(ctx, draft.in_reply_to)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        version = (await self._conversations.versions(ctx, draft_id))[-1]
        matched = await self.match(ctx, interaction.id)
        flow = await self._store.get_flow(ctx, matched[0]) if matched else None
        _run_id, result = await self._send(
            ctx, interaction, draft, version, flow, "flows.send_private",
            "conversations.send_private", person_id=person_id, account_id=account_id,
        )
        return result

    async def _send(
        self, ctx, interaction, draft, version, flow, flow_action: str, network_action: str,
        person_id=None, account_id=None,
    ):
        """Ask the governor, then send through the effect journal. A refusal is recorded."""
        self._refuse_public(interaction, network_action)
        if network_action == "conversations.send_private":
            self._refuse_private(await self._private_problem(
                ctx, interaction.account_id if account_id is None else account_id,
                interaction.person_id if person_id is None else person_id,
                interaction, draft, version,
            ))
        use = UseKind.PRIVATE_MESSAGE if network_action == "conversations.send_private" else (
            UseKind.SUMMON if interaction.kind == "conversations.summon" else UseKind.MENTION
        )
        audience = person_id or interaction.person_id
        proposed = ProposedAction(
            action=network_action, account_id=interaction.account_id, interaction_id=interaction.id,
            person_id=audience, text=version.text, draft_id=draft.id, draft_version=version.number,
        )
        decision = await self._governor.decide(ctx, proposed, use)
        if decision.outcome is GovernorOutcome.ASK:
            return await self._wait(ctx, interaction, draft, version, flow, flow_action, audience, decision)
        if decision.outcome is not GovernorOutcome.ALLOW:
            await self._store.start_run(ctx, FlowRun(
                id=FlowRunId(new_id()), flow_id=None if flow is None else flow.id,
                action_id=flow_action, status=FlowRunStatus.REFUSED, ask_kind=AskKind.QUESTION,
                interaction_id=interaction.id, account_id=interaction.account_id,
                person_id=audience, draft_id=draft.id, decision_id=decision.id,
            ))
            await self._release_inbound(ctx, interaction.id)
            floor = decision.floor_ids[0] if decision.floor_ids else (
                decision.step.value if decision.step else "governor.decide"
            )
            raise PolicyRefused(
                "The governor refused this. رفض الضابط هذا.", policy_id=floor,
            )
        permit = await self._governor.permit(ctx, decision.id)
        _require_bound_permit(permit, interaction, draft, version, network_action)
        answer_id, post_key, result = await self._deliver(
            ctx, interaction, draft, version, network_action, audience, permit,
        )
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            return FlowRunId(new_id()), result
        status = _settled_status(result)
        run = FlowRun(
            id=FlowRunId(new_id()), flow_id=None if flow is None else flow.id, action_id=flow_action,
            status=status, ask_kind=AskKind.QUESTION, interaction_id=interaction.id,
            account_id=interaction.account_id, person_id=audience, draft_id=draft.id,
            decision_id=decision.id,
        )
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
            await self._store.release_answer(ctx, interaction.account_id, post_key)
            await self._store.start_run(ctx, run)
            await self._release_inbound(ctx, interaction.id)
            return run.id, result
        run = FlowRun(
            id=run.id, flow_id=run.flow_id, action_id=run.action_id, status=run.status,
            ask_kind=run.ask_kind, interaction_id=run.interaction_id, account_id=run.account_id,
            person_id=run.person_id, draft_id=run.draft_id, decision_id=run.decision_id,
            answer_id=answer_id,
        )
        await self._store.start_run(ctx, run)
        if status is FlowRunStatus.DONE:
            await self._release_inbound(ctx, interaction.id)
        if (
            status is FlowRunStatus.DONE
            and decision.approval_request_id is not None
            and self._approvals is not None
        ):
            await self._approvals.mark_sent(ctx, decision.approval_request_id)
        return run.id, result

    async def _publish_approved(self, ctx: Context, interaction_id: InteractionId) -> EffectResult:
        """Send the reply that an approved request now permits. One send."""
        runs = await self._store.runs_for_interaction(ctx, interaction_id)
        waiting = next(
            (run for run in runs if run.status is FlowRunStatus.WAITING_FOR_APPROVAL), None,
        )
        if waiting is None or waiting.draft_id is None:
            raise PolicyRefused(
                "Nothing is waiting for approval. لا شيء ينتظر الاعتماد.", policy_id="approval",
            )
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        draft = await self._conversations.get_draft(ctx, waiting.draft_id)
        version = (await self._conversations.versions(ctx, waiting.draft_id))[-1]
        network_action = _network_action_for(self._registries, str(waiting.action_id))
        if network_action is None:
            raise PolicyRefused(
                "This flow action is not sent from here. هذا الإجراء لا يُرسل من هنا.",
                policy_id="flows.action",
            )
        audience = waiting.person_id or interaction.person_id
        if network_action == "conversations.send_private":
            self._refuse_private(await self._private_problem(
                ctx, interaction.account_id, audience, interaction, draft, version,
            ))
        use = UseKind.PRIVATE_MESSAGE if network_action == "conversations.send_private" else (
            UseKind.SUMMON if interaction.kind == "conversations.summon" else UseKind.MENTION
        )
        proposed = ProposedAction(
            action=network_action, account_id=interaction.account_id,
            interaction_id=interaction.id, person_id=audience, text=version.text,
            draft_id=draft.id, draft_version=version.number,
        )
        decision = await self._governor.decide(ctx, proposed, use)
        if decision.outcome is not GovernorOutcome.ALLOW or decision.approval_request_id is None:
            raise PolicyRefused(
                "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                policy_id="approval",
            )
        permit = await self._governor.permit(ctx, decision.id)
        _require_bound_permit(permit, interaction, draft, version, network_action)
        _answer_id, post_key, result = await self._deliver(
            ctx, interaction, draft, version, network_action, audience, permit,
        )
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            return result
        status = _settled_status(result)
        await self._store.finish_waiting(ctx, waiting.id, decision.id, status)
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
            await self._store.release_answer(ctx, interaction.account_id, post_key)
        elif (
            status is FlowRunStatus.DONE
            and self._approvals is not None
            and decision.approval_request_id is not None
        ):
            await self._approvals.mark_sent(ctx, decision.approval_request_id)
        if status is not FlowRunStatus.UNKNOWN:
            await self._release_inbound(ctx, interaction.id)
        return result

    async def _runs_for_interaction(self, ctx, interaction_id):
        """Runs already stored for this interaction. Intake does not start another."""
        return await self._store.runs_for_interaction(ctx, interaction_id)

    async def _resume_completed(self, ctx: Context) -> int:
        """Resume each approval that left pending. One event is one outcome.

        Approved sends the waiting run once. Rejected, expired, cancelled and
        changes-requested refuse that run and do not send. Superseded and
        escalated do not send, and the run stays for a replacement approval.
        A second worker finds the event leased or the run already settled.
        """
        database = flow_sql._db(self._store)

        async def expire(session):
            await session.execute(
                "select kazmax_expire_due_approvals(%s)", (ctx.tenant_id,),
            )

        await database.transaction(ctx, expire)
        done = 0
        while done < 50:
            event = await self._lease_completion(ctx, database)
            if event is None:
                return done
            if await self._apply_completion(ctx, event):
                await self._dispatch_completion(ctx, database, event["id"])
                done += 1
        return done

    async def _lease_completion(self, ctx, database):
        """One pending completion, leased so a second worker skips it."""

        async def work(session):
            return await session.fetch_one(
                "select id, aggregate_id, payload "
                "from kazmax_lease_approval_completion(%s)",
                (ctx.tenant_id,),
            )

        return await database.transaction(ctx, work)

    async def _dispatch_completion(self, ctx, database, event_id) -> None:
        async def work(session):
            await session.execute(
                "select kazmax_dispatch_approval_completion(%s)", (event_id,),
            )

        await database.transaction(ctx, work)

    async def _apply_completion(self, ctx, event) -> bool:
        payload = _event_payload(event["payload"])
        status = str(payload.get("status") or "")
        subject = payload.get("subject_id")
        if subject is None:
            return True
        interaction_id = InteractionId(UUID(str(subject)))
        if status == "approved":
            return await self._resume_approved(ctx, interaction_id, payload, event["aggregate_id"])
        if status in _CLOSED:
            await self._refuse_waiting(ctx, interaction_id, payload)
        return True

    async def _resume_approved(self, ctx, interaction_id, payload, request_id) -> bool:
        try:
            result = await self._publish_approved(ctx, interaction_id)
        except PolicyRefused:
            return await self._recover_approved(ctx, interaction_id, payload, request_id)
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            return False
        return True

    async def _recover_approved(self, ctx, interaction_id, payload, request_id) -> bool:
        """The approval was claimed, or it no longer permits a send.

        A missing journal row after the claim is sent once, through the
        governor. A journal row settles the run and does not send again.
        A request that no longer permits leaves the run for a replacement.
        """
        run = await self._waiting_run(ctx, interaction_id, payload)
        if run is None or run.draft_id is None:
            return True
        version = (await self._conversations.versions(ctx, run.draft_id))[-1]
        network_action = _network_action_for(self._registries, str(run.action_id))
        if network_action is None:
            await self._refuse_waiting(ctx, interaction_id, payload)
            return True
        key = f"{network_action}:{interaction_id}:{version.number}"
        effect = await self._effect_status(ctx, key)
        if effect is not None:
            return await self._settle_recorded(ctx, run, effect, request_id)
        if not await self._request_executed(ctx, request_id):
            return True
        decision_id = await self._latest_allow(ctx, request_id)
        if decision_id is None or self._governor is None:
            return False
        try:
            permit = await self._governor._permit_for_claimed(ctx, decision_id, key)
        except PolicyRefused:
            return False
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        draft = await self._conversations.get_draft(ctx, run.draft_id)
        audience = run.person_id or interaction.person_id
        _answer_id, post_key, result = await self._deliver(
            ctx, interaction, draft, version, network_action, audience, permit,
        )
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            return False
        status = _settled_status(result)
        try:
            await self._store.finish_waiting(ctx, run.id, decision_id, status)
        except ConfigError:
            return True
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
            await self._store.release_answer(ctx, interaction.account_id, post_key)
        elif status is FlowRunStatus.DONE and self._approvals is not None:
            await self._approvals.mark_sent(ctx, request_id)
        return True

    async def _refuse_waiting(self, ctx, interaction_id, payload) -> None:
        run = await self._waiting_run(ctx, interaction_id, payload)
        if run is None:
            return
        try:
            await self._store.finish_waiting(
                ctx, run.id, run.decision_id, FlowRunStatus.REFUSED,
            )
        except ConfigError:
            return
        if run.answer_id is None or run.account_id is None:
            return
        post_key = await self._answer_key(ctx, run.answer_id)
        if post_key:
            await self._store.release_answer(ctx, run.account_id, post_key)

    async def _waiting_run(self, ctx, interaction_id, payload):
        runs = await self._store.runs_for_interaction(ctx, interaction_id)
        draft_id = payload.get("draft_id")
        for run in runs:
            if run.status is not FlowRunStatus.WAITING_FOR_APPROVAL:
                continue
            if draft_id and str(run.draft_id) != str(draft_id):
                continue
            return run
        return None

    async def _settle_recorded(self, ctx, run, effect, request_id) -> bool:
        recorded = str(effect)
        if recorded in ("pending", "running"):
            return False
        if recorded in ("done", "reconciled_done"):
            status = FlowRunStatus.DONE
        elif recorded == "unknown":
            status = FlowRunStatus.UNKNOWN
        elif recorded in ("refused", "reconciled_absent"):
            status = FlowRunStatus.REFUSED
        else:
            status = FlowRunStatus.FAILED
        try:
            await self._store.finish_waiting(ctx, run.id, run.decision_id, status)
        except ConfigError:
            return True
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED) and run.answer_id is not None:
            post_key = await self._answer_key(ctx, run.answer_id)
            if post_key and run.account_id is not None:
                await self._store.release_answer(ctx, run.account_id, post_key)
        elif status is FlowRunStatus.DONE and self._approvals is not None:
            await self._approvals.mark_sent(ctx, request_id)
        return True

    async def _effect_status(self, ctx, key: str):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazmax_effect_status(%s, %s)", (ctx.tenant_id, key),
            )

        return await database.transaction(ctx, work)

    async def _request_executed(self, ctx, request_id) -> bool:
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazmax_approval_is_executed(%s)", (request_id,),
            )

        return await database.transaction(ctx, work) is True

    async def _latest_allow(self, ctx, request_id):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazmax_latest_allow(%s)", (request_id,),
            )

        return await database.transaction(ctx, work)

    async def _answer_key(self, ctx, answer_id):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select post_key from flow_answers where id = %s",
                (answer_id,),
            )

        found = await database.transaction(ctx, work)
        return None if found is None else str(found)

    async def _wait(self, ctx, interaction, draft, version, flow, flow_action, audience, decision):
        if self._approvals is None:
            raise PolicyRefused(
                "A person must approve this first. يجب أن يعتمد شخص هذا أولا.", policy_id="approval",
            )
        runs = await self._store.runs_for_interaction(ctx, interaction.id)
        if any(run.status is FlowRunStatus.WAITING_FOR_APPROVAL for run in runs):
            raise PolicyRefused(
                "This reply is already waiting. هذا الرد ينتظر بالفعل.", policy_id="approval",
            )
        await self._approvals.open_card(
            ctx, interaction, draft, version, decision,
            policy_id=None if flow is None else flow.approval_policy_id,
        )
        run_id = FlowRunId(new_id())
        answer = FlowAnswer(
            id=new_id(), account_id=interaction.account_id,
            post_key=hashlib.sha256(
                f"{interaction.account_id}:{interaction.external_id}".encode(),
            ).hexdigest(),
        )
        await self._store.start_reply(ctx, FlowRun(
            id=run_id, flow_id=None if flow is None else flow.id, action_id=flow_action,
            status=FlowRunStatus.WAITING_FOR_APPROVAL, ask_kind=AskKind.QUESTION,
            interaction_id=interaction.id, account_id=interaction.account_id, person_id=audience,
            draft_id=draft.id, decision_id=decision.id, answer_id=answer.id,
        ), answer)
        await self._release_inbound(ctx, interaction.id)
        return run_id, None

    async def _deliver(self, ctx, interaction, draft, version, network_action, audience, permit):
        closed = await self._final_gate(
            ctx, interaction, draft, version, network_action, audience,
        )
        post_key = _delivery_key(interaction)
        if closed:
            return new_id(), post_key, EffectResult(Outcome.REFUSED, new_id(), detail=closed)
        account = await self._conversations.get_account(ctx, interaction.account_id)
        try:
            adapter, method, role = self._prepare_dispatch(
                account, network_action, interaction, audience,
            )
        except (ConfigError, PolicyRefused, NotWired) as exc:
            return new_id(), post_key, EffectResult(
                Outcome.REFUSED, new_id(), detail=exc.safe_message,
            )
        now = datetime.now(timezone.utc)
        publication_id = new_id()
        answer_id = new_id()
        intent = EffectIntent(
            kind=network_action, target=str(interaction.account_id),
            idempotency_key=f"{network_action}:{interaction.id}:{version.number}",
            request_digest=hashlib.sha256(version.text.encode()).hexdigest(),
            summary="A reply through the effect journal.",
            workspace_id=account.workspace_id,
        )

        async def slot(session, effect_id):
            return await flow_sql.claim_delivery(
                session, ctx, answer_id, interaction.account_id, post_key, effect_id, intent,
            )

        async def act(record):
            content = OutgoingContent(
                text=version.text, language=version.language,
                template_id=None if network_action != "conversations.send_private" else _template_id(version),
                extras={"effect_id": record.id},
            )
            await self._conversations.record_publication(ctx, Publication(
                id=publication_id, account_id=interaction.account_id, action=network_action,
                state=PublicationState.PENDING, created_at=now, draft_id=draft.id,
                effect_id=record.id, permit_id=permit.id,
            ))
            try:
                result = await perform_network(
                    adapter, method, role, ctx, permit, interaction, audience, content,
                    self._conversations,
                )
            except (ConfigError, PolicyRefused, NotWired) as exc:
                await self._conversations.set_publication_state(
                    ctx, publication_id, PublicationState.FAILED, None, exc.safe_message,
                )
                return EffectResult(Outcome.REFUSED, record.id, detail=exc.safe_message)
            if result.outcome is Outcome.DONE:
                state = PublicationState.PUBLISHED
            elif result.outcome is Outcome.UNKNOWN:
                state = PublicationState.OUTCOME_UNKNOWN
            else:
                state = PublicationState.FAILED
            await self._conversations.set_publication_state(
                ctx, publication_id, state, result.external_id, result.detail,
            )
            return result

        result = await self._effects.perform(ctx, intent, act, autonomous=True, slot=slot)
        if result.detail == STALE_EFFECT:
            await self._reconcile_stale(ctx, interaction, result.effect_id, post_key)
        return answer_id, post_key, result

    async def _final_gate(self, ctx, interaction, draft, version, network_action, audience) -> str | None:
        """The last check before a network call. None means the send may proceed.

        Every path through ``_deliver`` uses this, including recovery after a
        claim. The feature, the person's opt-out and restriction, and the
        network floors are read again. A floor grants only when it is a real
        ``FloorVerdict`` and ``allowed is True``.
        """
        if not await self._outward_open(ctx, interaction, network_action):
            return "The action is switched off. الإجراء متوقف."
        if network_action == "conversations.send_private":
            problem = await self._private_problem(
                ctx, interaction.account_id,
                audience or getattr(interaction, "person_id", None),
                interaction, draft, version,
            )
            if problem:
                return _PRIVATE_REFUSAL.get(
                    problem, "The private send is not allowed. الإرسال الخاص غير مسموح.",
                )
        for person_id in _person_ids(audience, getattr(interaction, "person_id", None)):
            if await self._person_closed(ctx, person_id):
                return (
                    "This person opted out or is restricted. "
                    "هذا الشخص أوقف الرسائل أو مقيّد."
                )
        if await self._floors_closed(
            ctx, interaction, draft, version, network_action, audience,
        ):
            return "A network floor refuses this. قاعدة الشبكة ترفض هذا."
        return None

    async def _outward_open(self, ctx, interaction, network_action) -> bool:
        """The feature step again, immediately before the network call."""
        if self._governor is None:
            return False
        proposed = ProposedAction(
            action=network_action, account_id=interaction.account_id,
            interaction_id=interaction.id, person_id=interaction.person_id,
        )
        try:
            decision = await self._governor.check_feature(ctx, proposed)
        except Exception:
            return False
        return decision is None

    async def _floors_closed(self, ctx, interaction, draft, version, network_action, audience) -> bool:
        """True when the adapter's floors do not all grant this send."""
        try:
            account = await self._conversations.get_account(ctx, interaction.account_id)
            adapter = self._adapter_for(str(account.network))
            check = getattr(adapter, "check", None)
            if check is None:
                return True
            proposed = ProposedAction(
                action=network_action, account_id=interaction.account_id,
                interaction_id=interaction.id,
                person_id=audience or getattr(interaction, "person_id", None),
                text="" if version is None else version.text,
                draft_id=None if draft is None else draft.id,
                draft_version=None if version is None else version.number,
            )
            verdicts = tuple(await check(ctx, proposed))
            declared = network_floors(self._registries, str(account.network))
            if declared is None or floor_gap(declared, verdicts, self._registries) is not None:
                return True
            for verdict in verdicts:
                if floor_verdict_problem(verdict) is not None or verdict.allowed is not True:
                    return True
        except Exception:
            return True
        return False

    async def _reconcile_stale(self, ctx, interaction, effect_id, post_key) -> None:
        """Ask the network about a dead in-flight send. This call does not send.

        The effect's stored account is the only one asked. A result for another
        effect is not recorded. Absence releases the answer slot in the same
        transaction as the journal.
        """
        stored = await self._effects.get(ctx, effect_id)
        if stored is None or str(stored.target) != str(interaction.account_id):
            return
        if stored.status not in (
            EffectStatus.PENDING, EffectStatus.RUNNING, EffectStatus.UNKNOWN,
        ):
            return
        account = await self._conversations.get_account(ctx, interaction.account_id)
        adapter = self._adapter_for(str(account.network))
        reconcile = getattr(adapter, "reconcile", None)
        if reconcile is None:
            return
        try:
            found = await reconcile(ctx, account.id, stored.id)
        except Exception:
            return
        if getattr(found, "effect_id", None) != stored.id:
            return
        await self._apply_reconciliation(
            ctx, stored.id, account.id, str(account.network), found,
            checked_by="flows.delivery", post_key=post_key,
        )

    async def _release_inbound(self, ctx, interaction_id) -> None:
        """Temporary private text does not stay after a handled or refused reply.

        An unknown send keeps the text until its expiry. The cleanup job clears
        that row.
        """
        await self._conversations.release_interaction_text(ctx, interaction_id)

    async def _keep_draft(self, ctx, interaction, flow):
        """Store a draft and do not send it. ``flows.draft`` is not a public reply."""
        outside = FencedText(
            FenceSource.NETWORK_MENTION, interaction.text, origin=interaction.external_id,
            language=interaction.language,
        )
        output = await self._drafting.draft_reply(ctx, AgentRequest(
            trigger=flow.trigger_id, kind=DraftKind.REPLY, outside=(outside,),
            account_id=interaction.account_id, language=interaction.language,
        ))
        now = datetime.now(timezone.utc)
        action = (
            "conversations.send_private" if interaction.visibility is Visibility.PRIVATE
            else "conversations.reply"
        )
        draft = Draft(
            id=DraftId(new_id()), account_id=interaction.account_id, action=action,
            state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
        )
        version = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=output.text,
            language=output.language or "en", written_at=now, by_agent=True,
        )
        await self._conversations.create_draft(ctx, draft, version)
        run_id = FlowRunId(new_id())
        await self._store.start_run(ctx, FlowRun(
            id=run_id, flow_id=flow.id, action_id=flow.action_id, status=FlowRunStatus.DONE,
            ask_kind=AskKind.TASK, interaction_id=interaction.id, account_id=interaction.account_id,
            person_id=interaction.person_id, draft_id=draft.id,
        ))
        await self._release_inbound(ctx, interaction.id)
        return run_id

    async def _conditions(self, ctx, flow, interaction, account) -> bool:
        """Every condition the flow stores. An unknown subject or circuit does not match."""
        if flow.stopped:
            return False
        if flow.workspace_scope is LimitScope.ONE and (
            flow.workspace_id is None or account.workspace_id != flow.workspace_id
        ):
            return False
        if flow.person_scope is LimitScope.ONE and (
            flow.person_id is None or interaction.person_id != flow.person_id
        ):
            return False
        if flow.circuit_scope is LimitScope.ONE and not await self._circuit(ctx, flow, account):
            return False
        if flow.group_ref:
            try:
                person = await self._conversations.get_person(ctx, interaction.person_id)
            except Exception:
                return False
            if flow.group_ref not in tuple(getattr(person, "tags", ()) or ()):
                return False
        if flow.subject:
            return False
        if flow.language and (interaction.language or "").casefold() != flow.language.casefold():
            return False
        return _in_hours(flow, datetime.now(timezone.utc))

    async def _circuit(self, ctx, flow, account) -> bool:
        if flow.circuit_id is None:
            return False
        circuits = getattr(self._governor, "_circuits", None)
        if circuits is None:
            return False
        try:
            rows = await circuits.circuits(ctx, account.id)
        except Exception:
            return False
        return any(
            getattr(row, "id", None) == flow.circuit_id and not getattr(row, "archived", False)
            for row in rows
        )

    async def _private_problem(self, ctx, account_id, person_id, interaction, draft, version) -> str | None:
        """Why this private send must not be permitted. None means it may be asked.

        The draft, the interaction, the account, the person and the thread are
        one send. The shared opt-out, reply window and approved template are
        read before a permit. A conversation-role network with no stored thread
        is a refusal, not an unknown network outcome.
        """
        if (
            account_id != interaction.account_id
            or getattr(draft, "account_id", None) != interaction.account_id
            or person_id != getattr(interaction, "person_id", None)
            or person_id is None
        ):
            return "flows.send_private"
        if getattr(draft, "conversation_id", None) != getattr(interaction, "conversation_id", None):
            return "flows.send_private"
        closed = await self._person_closed(ctx, person_id)
        if closed:
            return closed
        try:
            person = await self._conversations.get_person(ctx, person_id)
        except (ConfigError, NotWired):
            return "conversations.person.unreadable"
        if (
            person.account_id != interaction.account_id
            or str(person.network) != str(interaction.network)
        ):
            return "flows.send_private"
        thread = None
        if interaction.conversation_id is not None:
            try:
                thread = await self._conversations.get_conversation(ctx, interaction.conversation_id)
            except (ConfigError, NotWired):
                return "runtime.dispatch"
            if (
                thread.account_id != interaction.account_id
                or str(thread.network) != str(interaction.network)
                or (
                    interaction.visibility is Visibility.PRIVATE
                    and thread.visibility is not Visibility.PRIVATE
                )
                or thread.status is ThreadStatus.BLOCKED
            ):
                return "flows.send_private"
        try:
            account = await self._conversations.get_account(ctx, interaction.account_id)
            _method, role = self._binding(str(account.network), "conversations.send_private")
        except (ConfigError, NotWired, PolicyRefused):
            return "runtime.dispatch"
        if role == "conversation" and thread is None:
            return "runtime.dispatch"
        template = _template_id(version)
        if template is False:
            return "conversations.floor.reply_window"
        try:
            adapter = self._adapter_for(str(account.network))
            caps = getattr(adapter, "capabilities", None)
            if caps is None:
                return "conversations.floor.reply_window"
            found = await caps(ctx, account.id)
        except (ConfigError, NotWired, PolicyRefused):
            return "conversations.floor.reply_window"
        except Exception:
            return "conversations.floor.reply_window"
        if getattr(found, "private_messages", False) is not True:
            return "flows.send_private"
        if template is not None and getattr(found, "approved_templates", False) is not True:
            return "conversations.floor.reply_window"
        status = None
        if template is not None:
            if not await self._sql_true(
                ctx, "select kazmax_template_send_allowed(%s, %s, %s)",
                (ctx.tenant_id, account.id, template),
            ):
                return "conversations.floor.reply_window"
            status = "approved"
        kind = account.reply_window.value
        if (
            getattr(found, "reply_window", True) is not True
            and account.reply_window is not ReplyWindow.TIMED
        ):
            kind = ReplyWindow.NONE.value
        window = None if thread is None else thread.reply_window_ends_at
        if not await self._sql_true(
            ctx, "select kazmax_private_send_allowed(%s, %s, %s, %s)",
            (window, status, datetime.now(timezone.utc), kind),
        ):
            return "conversations.floor.reply_window"
        return None

    async def _sql_true(self, ctx, sql: str, args) -> bool:
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(sql, args)

        return await database.transaction(ctx, work) is True

    @staticmethod
    def _refuse_private(problem: str | None) -> None:
        if not problem:
            return
        raise PolicyRefused(
            _PRIVATE_REFUSAL.get(
                problem, "The private send is not allowed. الإرسال الخاص غير مسموح.",
            ),
            policy_id=problem,
        )

    def _refuse_public(self, interaction, network_action: str) -> None:
        if getattr(interaction, "visibility", None) is Visibility.PRIVATE and self._acts_publicly(
            network_action
        ):
            raise PolicyRefused(
                "A private interaction is not published. التفاعل الخاص لا يُنشر.",
                policy_id="flows.visibility",
            )

    def _acts_publicly(self, network_action: str) -> bool:
        """Fail closed: an action acts in public unless it is positively private.

        The shared actions are known here: the public ones and the private
        send. A module's own action is private only when the module declares
        it in PRIVATE_ACTIONS and not in PUBLIC_ACTIONS. Undeclared, doubly
        declared, or unknown is public, so a private interaction cannot run it.
        """
        if network_action in _PUBLIC:
            return True
        if network_action in _PRIVATE:
            return False
        if network_action.startswith("conversations."):
            return True
        declared_public = self._declared(RegistryKind.PUBLIC_ACTIONS, network_action)
        declared_private = self._declared(RegistryKind.PRIVATE_ACTIONS, network_action)
        return not declared_private or declared_public

    def _declared(self, kind: RegistryKind, entry_id: str) -> bool:
        if self._registries is None:
            return False
        try:
            self._registries.get(kind, entry_id)
        except (KeyError, AttributeError, TypeError):
            return False
        return True

    async def _closed_person(self, ctx, interaction) -> str | None:
        """An opt-out or a restriction, read from the stored person. Intake does not write these."""
        return await self._person_closed(ctx, getattr(interaction, "person_id", None))

    async def _person_closed(self, ctx, person_id) -> str | None:
        """An opt-out or a restriction on one stored person. Unreadable refuses."""
        if person_id is None:
            return None
        try:
            person = await self._conversations.get_person(ctx, person_id)
        except Exception:
            return "conversations.person.unreadable"
        if getattr(person, "restricted", False):
            return "conversations.person.restricted"
        if "never_reply" in tuple(getattr(person, "tags", ()) or ()):
            return "conversations.floor.private_opt_out"
        return None

    @staticmethod
    def _refuse_closed(policy_id: str | None) -> None:
        if not policy_id:
            return
        raise PolicyRefused(
            "This person opted out or is restricted. هذا الشخص أوقف الرسائل أو مقيّد.",
            policy_id=policy_id,
        )

    def _prepare_dispatch(self, account, network_action, interaction, audience):
        """The adapter, method and role. A gap here is a refusal before delivery.

        The journal and the publication are not opened until this succeeds.
        A missing adapter, a missing binding, a missing method or a missing
        argument is proven. It is not an unknown send.
        """
        adapter = self._adapter_for(str(account.network))
        method, role = self._binding(str(account.network), network_action)
        if role not in {"in_reply_to", "person", "conversation", "new", "external"}:
            raise PolicyRefused(
                "The action role is not one this runtime calls. دور الإجراء غير معروف.",
                policy_id="runtime.dispatch",
            )
        if getattr(adapter, method, None) is None:
            raise PolicyRefused(
                "The adapter has no such method. المحول بلا هذه الدالة.",
                policy_id="runtime.dispatch",
            )
        if role == "conversation" and getattr(interaction, "conversation_id", None) is None:
            raise PolicyRefused(
                "The private conversation has no id. المحادثة الخاصة بلا معرّف.",
                policy_id="runtime.dispatch",
            )
        if role == "person" and audience is None:
            raise PolicyRefused(
                "The private send has no person. الإرسال الخاص بلا شخص.",
                policy_id="runtime.dispatch",
            )
        return adapter, method, role

    def _adapter_for(self, network_id: str):
        """The account's adapter. A registry wins. One injected adapter is the step 9 path."""
        if self._adapters is not None:
            return self._adapters.network(network_id)
        if self._network is None:
            raise ConfigError("No network adapter is configured. لا محول شبكة.")
        return self._network

    def _binding(self, network_id: str, action: str) -> tuple[str, str]:
        """Method and role from the adapter registry, or from that module's package.

        The package is the one ``build_registry`` imports. A module installed
        from outside is not under ``kazmax.modules``, so this does not guess
        that path. Without the registry and without the installed modules,
        the binding is refused.
        """
        if self._adapters is not None:
            return self._adapters.binding(network_id, action)
        if self._registries is None:
            raise ConfigError("Build the registries at start and pass them in.")
        owner = self._registries.get(RegistryKind.NETWORKS, network_id)
        package = _package_of(self._modules, owner.module)
        if package is None:
            raise ConfigError(
                "Pass the adapter registry or the installed modules. "
                "مرّر سجل المحولات أو الوحدات المثبتة.",
            )
        import importlib
        kinds = importlib.import_module(package + ".kinds")
        for kind, method, role in getattr(kinds, "ACTION_METHODS", ()):
            if kind == action:
                return method, role
        raise PolicyRefused(
            "This network does not declare that action. هذه الشبكة لا تعلن هذا الإجراء.",
            policy_id="runtime.dispatch",
        )


def _delivery_key(interaction) -> str:
    """The answer slot for this account and the interaction's external id."""
    return hashlib.sha256(
        f"{interaction.account_id}:{interaction.external_id}".encode(),
    ).hexdigest()


def _template_id(version):
    """The draft's template, None when it names none, False when the id is not a uuid."""
    raw = dict(getattr(version, "extras", {}) or {}).get("template_id")
    if raw in (None, ""):
        return None
    try:
        return MessageTemplateId(UUID(str(raw)))
    except (TypeError, ValueError):
        return False


def _person_ids(*ids):
    """The people a send addresses, once each, skipping a missing id."""
    seen = []
    for person_id in ids:
        if person_id is not None and person_id not in seen:
            seen.append(person_id)
    return seen


def _event_payload(value) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return {}


def _settled_status(result: EffectResult) -> FlowRunStatus:
    """The run status for a delivery that has a result. Unknown stays unknown."""
    if result.outcome is Outcome.DONE:
        return FlowRunStatus.DONE
    if result.outcome is Outcome.UNKNOWN:
        return FlowRunStatus.UNKNOWN
    if result.outcome is Outcome.REFUSED:
        return FlowRunStatus.REFUSED
    return FlowRunStatus.FAILED


def _require_bound_permit(permit, interaction, draft, version, network_action: str) -> None:
    """The permit must name this account, action, interaction, draft, version and text."""
    if (
        permit.action != network_action
        or permit.account != str(interaction.account_id)
        or permit.interaction_id != str(interaction.id)
        or permit.draft_id != str(draft.id)
        or permit.draft_version != version.number
        or permit.content_digest != content_digest(version.text)
    ):
        raise PolicyRefused(
            "The permit is not for this draft. التصريح ليس لهذه المسودة.",
            policy_id="governor.permit",
        )


def _in_hours(flow, now: datetime) -> bool:
    """True when *now* is inside the flow's window. An empty window is any time."""
    if flow.active_from is None and flow.active_until is None:
        return True
    try:
        zone = ZoneInfo(flow.active_timezone or "UTC")
    except Exception:
        return False
    local = now.astimezone(zone).time()
    start, end = flow.active_from, flow.active_until
    if isinstance(start, datetime):
        start = start.time()
    if isinstance(end, datetime):
        end = end.time()
    if start is not None and end is not None:
        if start <= end:
            return start <= local < end
        return local >= start or local < end
    if start is not None:
        return local >= start
    return local < end


def _package_of(modules, module_id: str) -> str | None:
    """The import package of an installed module, the same string ``build_registry`` uses."""
    if modules is None or not isinstance(module_id, str) or not module_id:
        return None
    for module in modules:
        if getattr(module, "id", None) != module_id:
            continue
        package = getattr(module, "package", None)
        if isinstance(package, str) and package:
            return package
    return None


def _trigger_matches(registries, network_id: str, trigger_id: str, kind: str) -> bool:
    """A shared interaction trigger, or a summon trigger registered for this network.

    The network id is data on the account. The trigger id is data on the flow.
    Neither is written here as a platform name.
    """
    if trigger_id == "flows.interaction":
        return True
    if kind != "conversations.summon" or registries is None:
        return False
    label = network_id.split(".", 1)[0]
    if not label or not trigger_id.startswith(label + "."):
        return False
    try:
        registries.get(RegistryKind.FLOW_TRIGGERS, trigger_id)
    except (KeyError, AttributeError):
        return False
    return True
