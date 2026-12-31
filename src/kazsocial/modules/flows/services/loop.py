"""The run loop. A stub: it names the order and raises NotWired.

Order, when wired: match flows, classify question or task, apply
``services.rules``, ask the governor, and only then call the agent. A permit
is required for every outward action. The store records ids, not message text.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import inspect
import json
import logging
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.registry import RegistryKind
from kazsocial.kernel.effects import EffectResult, Outcome, MAX_DEFER_S
from kazsocial.kernel.errors import (
    ConfigError, ConsentWithdrawn, ContentGone, KazSocialError, CredentialsRefused, DeliveryNotStarted,
    DeliveryUnknown, KillSwitchEngaged,
    NotPermitted, NotRecorded, NotWired, PolicyRefused, RefusedBeforeEffect, not_wired,
)
from kazsocial.kernel.fence import FenceSource, FencedText
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.agent.ports import AgentRequest
from kazsocial.modules.behaviour.ports import DraftKind
from kazsocial.modules.conversations.ports import (
    AnsweredWordsPort,
    AccountStatus, ConnectedAccount, ConnectedAccountId, Conversation, ConversationStorePort,
    Draft, DraftBrief,
    DraftId, DraftState, DraftVersion, Interaction, InteractionId, MessageTemplateId,
    take_reply_token,
    NetworkPerson, NetworkPersonId, OutgoingContent, ProposedAction, Publication,
    PublicationId, PublicationState, ReplyTokenState, TemplateStatus,
    ThreadStatus, Visibility, action_visibility,
    content_digest, floor_gap, floor_verdict_problem, network_floors,
)
from kazsocial.modules.effects.ports import (
    IN_FLIGHT_EFFECT, STALE_EFFECT, EffectId, EffectIntent, EffectStatus,
)
from kazsocial.modules.flows.adapters import flow_sql
from kazsocial.modules.flows.kinds import require_flow_action
from kazsocial.modules.flows.services.dispatch import network_target, perform_network
from kazsocial.modules.flows.ports import (
    ApprovalPending, AskKind, DeletionPending, Flow, FlowAnswer, FlowApproval, FlowId, FlowRun,
    FlowRunId, FlowRunStatus, FlowStatus, FlowStorePort, LimitScope,
)
from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
from kazsocial.modules.governor.ports import CheckStep, UseKind
from kazsocial.modules.moderation.ports import IncomingTriage, ModerationInput, ModerationStage
from kazsocial.modules.storage.ports import (
    CouldNotTell, NotYet, could_not_tell, is_answer, tenant_active,
)

logger = logging.getLogger(__name__)

_WAITED_TOO_LONG = (
    "This reply waited longer than a reply may wait. It was not sent. "
    "انتظر هذا الرد أطول مما يجوز أن ينتظره رد. لم يُرسل."
)
_LEASE_LOST = (
    "Another check answered for this send before it left. It was not sent. "
    "أجاب فحص آخر عن هذا الإرسال قبل خروجه. لم يُرسل."
)
_SUSPENDED_SEND = "The organisation is suspended. الجهة موقوفة."
#: What the journal keeps for a send that stopped on a failed read. Nothing left,
#: and effects 0008 and flows 0007 read the prefix: the same key runs again.
_UNREAD_SEND = (
    "could-not-tell: a read failed, so nothing was sent. "
    "فشلت قراءة، فلم يُرسل شيء."
)

#: The journal's detail for a send a platform asked to wait. The same prefix as
#: above, so the next delivery claims the same row again.
_NOT_YET = (
    "could-not-tell: the platform asked to wait, so nothing was sent. "
    "طلبت المنصة الانتظار، فلم يُرسل شيء."
)
_WAIT_TOO_LONG = (
    "The platform asks to wait longer than a reply may wait. "
    "تطلب المنصة انتظارا أطول مما يجوز أن ينتظره رد."
)
#: The journal's detail for a send whose account needs signing in again.
_SIGNED_OUT = (
    "could-not-tell: the account needs signing in again, so nothing was sent. It waits. "
    "يحتاج الحساب إلى تسجيل الدخول من جديد، فلم يُرسل شيء. إنه ينتظر."
)
#: Said of a send left unfinished because what the platform said could not be noted.
_NOT_NOTED = (
    "The platform's answer could not be recorded. The send is asked about again. "
    "تعذّر تسجيل رد المنصة. سيُسأل عن الإرسال من جديد."
)
#: The journal's detail for a send quiet hours hold at the handoff.
_HELD = (
    "could-not-tell: quiet hours began, so nothing was sent. It waits. "
    "بدأت ساعات الهدوء، فلم يُرسل شيء. إنه ينتظر."
)
_HELD_TOO_LONG = (
    "Quiet hours would hold this longer than a reply may wait. It was not sent. "
    "ستؤجّل ساعات الهدوء هذا الرد أطول مما يجوز أن ينتظره. لم يُرسل."
)
_LATE_SEND = (
    "The time to send passed while KazSocial was not running. Save the draft again and "
    "submit it. مضى وقت الإرسال والنظام متوقف. احفظ المسودة من جديد وأرسلها للاعتماد."
)
_TAKEN_BACK = "Taken back before it was sent. سُحب قبل إرساله."
#: A run due this much longer than it should have been is not sent.
_LATE = timedelta(hours=1)
#: How often a run that waits for its time is looked at, so a changed time is met.
_TIME_LOOK_S = 60
_EXPIRED_WHILE_WAITING = (
    "The approval expired while the reply waited. انتهت صلاحية الاعتماد أثناء انتظار الرد."
)

_APPROVER_LEFT = (
    "The approval no longer counts: an approver left, or a person must approve now. "
    "لم يعد الاعتماد محتسبا: غادر أحد المعتمدين، أو صار اعتماد شخص مطلوبا."
)

#: A chat connection that is off, or that could not be read: the desk answers
#: both with this. The run waits for its cards until its request closes.
_DESK_CLOSED = "channels.desk"

#: The longest wait between two attempts of a card that faulted.
_CARD_RETRY_MAX_S = 3600.0

#: The longest one approval's send, or one run's cards, may take.
_COMPLETION_DEADLINE_S = 300.0
#: While one of them is under way, what else is due is looked for this often.
_LOOK_AGAIN_S = 1.0
#: The place of the card clean-up among what runs; no account has this id.
_CLEANUP = "card-cleanup"


def _sending(running: dict) -> int:
    """How many places the sends hold. The card clean-up holds none of them."""
    return sum(1 for account in running.values() if account != _CLEANUP)
#: How long a card that may not go yet waits before it is looked at again.
_CARD_HELD_S = 60
#: How many run at once when the database names no pool limit.
_AT_ONCE = 4
#: A stop switch of one of these scopes ends the starting of anything new.
_EVERYTHING = ("tenant", "suspended", "unknown")


def _now() -> datetime:
    """The clock of the card retry. A test replaces it."""
    return datetime.now(timezone.utc)


def _card_retry_delay(attempts: int) -> float:
    """1, 2, 4, ... seconds for the first, second, third attempt, up to an hour."""
    return min(2.0 ** max(attempts - 1, 0), _CARD_RETRY_MAX_S)


class _CardRefused(Exception):
    """A chat app refused a card before sending it. Retried with the stored delay."""

#: The one place the shared ids are written. A flow action maps to the network
#: action it sends, and a stored draft that is not sent yet maps by visibility.
_NETWORK_ACTION = {
    "flows.publish": "conversations.publish",
    "flows.answer": "conversations.reply",
    "flows.send_private": "conversations.send_private",
}
_DRAFT_ACTION = {
    Visibility.PUBLIC: "conversations.reply",
    Visibility.PRIVATE: "conversations.send_private",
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


@dataclass(frozen=True, slots=True)
class ActionSemantics:
    """What one network action does, resolved once from the registry.

    Visibility has exactly one answer: an action declared neither public nor
    private, or declared as both, is refused before a record is built. The use
    kind, the port method, the role and the template handling follow from it.
    No other code compares an action id with a literal.
    """

    action: str
    private: bool
    use: UseKind
    method: str
    role: str

    @property
    def visibility(self) -> Visibility:
        return Visibility.PRIVATE if self.private else Visibility.PUBLIC


@dataclass(frozen=True, slots=True)
class NewPost:
    """What a new post hangs on where a reply has its interaction: its draft.

    Keys, holds, the waiting run and the approval are named by ``id``, the
    draft's. ``interaction_id`` is None wherever a stored message is meant.
    """

    id: DraftId
    account_id: ConnectedAccountId
    revision: int = 0
    kind: str = ""
    visibility: Visibility = Visibility.PUBLIC
    conversation_id: None = None
    person_id: None = None
    deleted_on_network_at: None = None
    interaction_id: None = None
    new_post: bool = True
    #: True when the card asks to delete what was posted.
    deleting: bool = False

    @property
    def external_id(self) -> str:
        return f"post:{self.id}"


def _answers(hung) -> InteractionId | None:
    """The message a send answers. None for a new post."""
    return None if isinstance(hung, NewPost) else hung.id


@dataclass(frozen=True, slots=True)
class SendRecord:
    """Everything one send needs, built only from stored facts.

    One record per send. Every route builds it and hands it to
    :meth:`FlowService._execute`, which is the only place that asks the
    governor, waits, takes the permit, claims, gates, dispatches, records and
    releases.
    """

    account: ConnectedAccount
    interaction: Interaction
    conversation: Conversation | None
    person: NetworkPerson | None
    draft: Draft
    version: DraftVersion
    digest: str
    flow: Flow | None
    flow_action: str
    semantics: ActionSemantics
    audience: NetworkPersonId | None
    approval_required: bool
    approval_policy_id: UUID | None
    #: The journal key, resolved from the journal when the record was built.
    key: str = ""
    #: The member who asked for this send. None for an automatic one.
    asked_by: UUID | None = None
    #: Not before this time. Only a send that waits for approval carries one.
    send_at: datetime | None = None

    @property
    def network_action(self) -> str:
        return self.semantics.action

    def proposed(self) -> ProposedAction:
        return ProposedAction(
            action=self.network_action, account_id=self.interaction.account_id,
            interaction_id=_answers(self.interaction), person_id=self.audience,
            text=self.version.text, draft_id=self.draft.id,
            draft_version=self.version.number,
        )

    def effect_key(self) -> str:
        return self.key or _effect_key(
            self.network_action, self.interaction.id, self.version.number,
            self.version.source_revision,
        )


@dataclass(frozen=True, slots=True)
class Waiting:
    """What a waiting run names beyond its stored row: request, policy, cards."""

    request_id: UUID | None = None
    policy_id: UUID | None = None
    cards_sent_at: datetime | None = None
    card_attempts: int = 0
    card_next_attempt_at: datetime | None = None
    asked_by: UUID | None = None


#: A closed approval that must not send. The waiting run is refused.
#: Superseded and escalated are not here: the run stays for a replacement.
_CLOSED = frozenset({"rejected", "expired", "cancelled", "changes_requested"})
#: A permit this close to its end is not handed to the adapter.
_PERMIT_MARGIN = timedelta(seconds=1)
#: A refusal that may pass: the approval is not the one yet, or not yet found.
_APPROVAL_RETRY = frozenset({"approval", "approval.request"})
#: A refusal that does not end the waiting run: a missing approval, or one
#: already claimed, which recovery settles.
_KEEP_WAITING = _APPROVAL_RETRY | {"governor.permit", "approval.closed", "approval.replaced"}
#: Request states after which its waiting run can never send.
_CLOSED_REQUESTS = frozenset({"rejected", "changes_requested", "expired", "cancelled"})
_NOT_APPROVED = (
    "It was not approved: it was refused, expired or taken back. "
    "لم يُعتمد: رُفض أو انتهت مدته أو سُحب."
)
_POST_EDITED = (
    "The post was changed after it was submitted. Submit it again. "
    "تغيّر المنشور بعد إرساله للاعتماد. أرسله مرة أخرى."
)
_ARABIC = re.compile("[\u0600-\u06ff]")


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=timezone.utc)


def _may_wait(first_attempt: datetime, not_before: datetime) -> bool:
    """True when waiting until then stays inside the bound from the first attempt."""
    until = max(_aware(not_before), datetime.now(timezone.utc))
    return until <= _aware(first_attempt) + timedelta(seconds=MAX_DEFER_S)


def _overdue(first_attempt: datetime) -> bool:
    """True when an attempt that starts now is past the bound from the first one."""
    return datetime.now(timezone.utc) > _aware(first_attempt) + timedelta(seconds=MAX_DEFER_S)


_NO_DRAFT = (
    "The agent could not write this reply, so a person must answer it. "
    "تعذّر على الوكيل كتابة هذا الرد، فيجب أن يرد عليه شخص."
)
#: How far back the exchange sent to the agent goes.
_LOOKED_AT = 100
_EARLIER = 6
#: The most texts taken of what a message answers.
_ANSWERED = 4
_EARLIER_CHARS = 500


def _mark(output) -> dict:
    """The agent's mark, for the draft version written from *output*."""
    needs = bool(getattr(output, "needs_human", False))
    reason = getattr(output, "escalation_reason", None) if needs else None
    return {"needs_person": needs, "person_reason": reason or ""}


#: A journal state after which a send may have left: a late look never says it did not.
_MAY_HAVE_LEFT = frozenset({"pending", "running", "done", "unknown", "reconciled_done"})


def _tells_when_held(run):
    """A held reply given up anywhere in *run* leaves a refused run and tells staff."""

    @functools.wraps(run)
    async def told(self, ctx, interaction_id):
        try:
            return await run(self, ctx, interaction_id)
        except PolicyRefused as exc:
            if exc.policy_id != "flows.waiting":
                await self._give_up_held(ctx, interaction_id, _refusal_reason(exc))
            raise

    return told


#: Refusals before anybody was asked that are expected, so staff are not told of
#: each one: the person opted out, is restricted or blocked the account, or the
#: message is not to be answered.
_ORDINARY = frozenset({
    "conversations.floor.private_opt_out", "conversations.person.restricted",
    "conversations.person.blocked", "flows.unreadable", "flows.match",
    "flows.deleted", "flows.edited", "flows.waiting", "approval.superseded",
})
#: The governor's same: the stop switch, a feature that is off, and a person its
#: circuit does not serve.
_ORDINARY_STEPS = frozenset({"stop_all", "feature"})
_ORDINARY_CIRCUIT = frozenset({
    "This person is on the blocklist.", "This person is past the daily limit.",
    "This person is outside the circuit.",
})


def _ordinary_denial(decision) -> bool:
    step = "" if decision.step is None else decision.step.value
    return step in _ORDINARY_STEPS or (
        step == "circuit" and getattr(decision.reason, "en", "") in _ORDINARY_CIRCUIT
    )


def _tells_when_refused(run):
    """A refusal that left no run behind is stored as one, and staff are told once."""

    @functools.wraps(run)
    async def told(self, ctx, interaction_id):
        try:
            return await run(self, ctx, interaction_id)
        except PolicyRefused as exc:
            if exc.policy_id not in _ORDINARY and not could_not_tell(exc):
                await self._tell_unanswered(ctx, interaction_id, exc)
            raise

    return told


def _reason(text: str, code: str | None = None) -> tuple[str, str]:
    """English and Arabic for staff, from one two-language message. No message text."""
    found = _ARABIC.search(text or "")
    english = (text or "")[: None if found is None else found.start()].strip()
    arabic = "" if found is None else text[found.start():].strip()
    english = english or "The approved send was refused."
    arabic = arabic or "رُفض الإرسال المعتمد."
    if code:
        english, arabic = f"{english} [{code}]", f"{arabic} [{code}]"
    return english, arabic


def _refusal_reason(exc: PolicyRefused) -> tuple[str, str]:
    if exc.policy_id == "approval.withdrawn":
        return flow_sql.WITHDRAWN
    if exc.policy_id == "approval.expired":
        return _reason(exc.safe_message)
    return _reason(exc.safe_message, exc.policy_id)


_NOT_SENDABLE = (
    "The waiting run names no action that sends this draft.",
    "التشغيل المنتظر لا يسمّي إجراء يرسل هذه المسودة.",
)
_NOT_THIS_APPROVAL = (
    "The approval on record is not the one this run waited for.",
    "الاعتماد المسجّل ليس الذي انتظره هذا التشغيل.",
)
_NO_APPROVED_TEXT = (
    "The approval names no text that can be sent.",
    "الاعتماد لا يسمّي نصا يمكن إرساله.",
)
_ALREADY_REFUSED = (
    "The send this run waited for was refused or failed.",
    "الإرسال الذي انتظره هذا التشغيل رُفض أو فشل.",
)
_GAVE_UP = (
    "The approved reply could not be sent after several tries.",
    "تعذّر إرسال الرد المعتمد بعد عدة محاولات.",
)

#: The action roles that answer a message or its sender.
_ANSWERING_ROLES = frozenset({"in_reply_to", "person", "conversation"})

_CLOSED_PERSON = "This person opted out or is restricted. هذا الشخص أوقف الرسائل أو مقيّد."
_BLOCKED = "conversations.person.blocked"
_PRIVATE_REFUSAL = {
    _BLOCKED: (
        "This person blocked the account. حظر هذا الشخص الحساب."
    ),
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
_CONTENT_GONE = (
    "The platform says this message no longer exists. Nothing was sent. "
    "تقول المنصة إن هذه الرسالة لم تعد موجودة. لم يُرسل شيء."
)
_SOURCE_ERASED = (
    "The source of this reply was erased, so it is not sent. مُحي مصدر هذا الرد، فلن يُرسل."
)
#: A setting someone can change, found changed at the handoff.
_CHANGED_MEANWHILE = (
    "A setting changed while this reply was on its way, so it was not sent. "
    "تغيّر إعداد وهذا الرد في طريقه، فلم يُرسل."
)
#: The stop switch at the handoff. The send waits: it is not ended.
_STOPPED = "The stop-all switch is on. مفتاح الإيقاف الشامل يعمل."
#: What the handoff found, in the words of the send's record.
_EDITED = "The message was edited after this reply was written. عُدّلت الرسالة بعد كتابة هذا الرد."
_REVOKED = {
    "deleted": "The interaction was deleted on its network. حُذف التفاعل على شبكته.",
    "erased": _SOURCE_ERASED,
    "closed": (
        "The owner withdrew consent for this account. سحب المالك موافقته على هذا الحساب."
    ),
    "edited": _EDITED,
    "restricted": _CLOSED_PERSON,
    "blocked": _PRIVATE_REFUSAL[_BLOCKED],
    "opted_out": _CLOSED_PERSON,
    "thread": "The conversation is blocked. المحادثة محظورة.",
    "approval_expired": _EXPIRED_WHILE_WAITING,
    "approver_left": _APPROVER_LEFT,
    "window": _PRIVATE_REFUSAL["conversations.floor.reply_window"],
    "noted": (
        "The platform said the consent was withdrawn or the message is gone. "
        "قالت المنصة إن الموافقة سُحبت أو إن الرسالة لم تعد موجودة."
    ),
}


#: An account that needs signing in is looked at again after this long.
_SIGN_IN_LOOK_S = 60.0


class _SignInNeeded(NotYet):
    """The account needs signing in again. Nothing left, and the reply waits."""

    def __init__(self) -> None:
        super().__init__(datetime.now(timezone.utc) + timedelta(seconds=_SIGN_IN_LOOK_S))
        self.safe_message = (
            "The account needs signing in again. Nothing was sent. "
            "يحتاج الحساب إلى تسجيل الدخول من جديد. لم يُرسل شيء."
        )
        self.args = (self.safe_message,)


class _QuietHold(NotYet):
    """Quiet hours hold this. It waits like any "not before", and says why."""

    def __init__(self, not_before: datetime) -> None:
        super().__init__(not_before)
        self.args = (
            "Quiet hours hold this. It will be sent after them if it still may. "
            "ساعات الهدوء تؤجّل هذا. سيُرسل بعدها إن ظلّ مسموحا.",
        )


def _refuse_incomplete_flow(flow: Flow) -> None:
    """What an active flow must have. The database keeps the same rules."""
    if flow.status is not FlowStatus.ACTIVE:
        return
    said = ""
    if flow.approval is FlowApproval.POLICY and flow.approval_policy_id is None:
        said = (
            "A flow that asks by policy needs an approval policy. "
            "التدفق الذي يطلب الاعتماد بسياسة يحتاج إلى سياسة اعتماد."
        )
    elif flow.stopped:
        said = (
            "A flow cannot be active and stopped. لا يكون التدفق نشطا وموقوفا معا."
        )
    else:
        for scope, chosen in (
            (flow.person_scope, flow.person_id), (flow.circuit_scope, flow.circuit_id),
            (flow.workspace_scope, flow.workspace_id),
        ):
            if (scope is LimitScope.ANY) != (chosen is None):
                said = (
                    "A flow limited to one person, circuit or workspace must name it, "
                    "and only such a flow names one. "
                    "التدفق المقيّد بشخص أو دائرة أو مساحة عمل يجب أن يسمّيها، "
                    "ولا يسمّيها غيره."
                )
    if said:
        raise ConfigError(said)


@dataclass(frozen=True, slots=True)
class FlowTrial:
    """What an example message would do, without storing or sending it."""

    matched: tuple
    asked: Bilingual
    action_id: str = ""
    approval_policy_id: object = None


class FlowService:
    """Creates flows and runs the ones that match. Nothing here is wired."""

    #: The longest one approved send, or one run's cards, may take. The resume
    #: itself has no deadline: ending it would end the others under way.
    item_deadline_s = _COMPLETION_DEADLINE_S

    def __init__(
        self, store: FlowStorePort, conversations: ConversationStorePort | None = None,
        registries: object | None = None, governor: object | None = None,
        effects: object | None = None, network: object | None = None, drafting: object | None = None,
        approvals: object | None = None, adapters: object | None = None,
        modules: object | None = None, triage: IncomingTriage | None = None,
    ) -> None:
        #: Sorts a new message before the agent answers it. None: nothing does.
        self._triage = triage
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
        if approvals is not None:
            subscribe = getattr(approvals, "set_cards_changed", None)
            if subscribe is not None:
                # Every desk of a directory, now and later, reports a change.
                subscribe(self._cards_changed)
            elif hasattr(approvals, "_cards_changed"):
                approvals._cards_changed = self._cards_changed

    async def _apply_reconciliation(
        self, ctx, effect_id, account_id, network_id, result, *,
        checked_by: str, post_key: str | None = None,
    ):
        """Write one network check onto its effect, publication and run."""
        touched: list = []
        record = await flow_sql.apply_reconciliation(
            self._store, ctx, effect_id, account_id, network_id, result,
            checked_by=checked_by, post_key=post_key, touched=touched,
        )
        if result.outcome is not Outcome.UNKNOWN:
            for interaction_id in touched:
                if interaction_id is not None:
                    await self._release_inbound(ctx, interaction_id)
        return record

    async def _lease_reconciliations(self, ctx) -> list:
        """The unsettled sends due to be asked about, leased for their next wait."""
        await self._conversations.settle_publications(ctx, self._effects.get)
        return await flow_sql.lease_reconciliations(self._store, ctx)

    async def _return_reconciliation(self, ctx, effect_id) -> None:
        """The platform refused the sign-in: that lease was not an attempt."""
        await flow_sql.return_reconciliation(self._store, ctx, effect_id)

    async def _give_up_reconciling(self, ctx, effect_id, account_id, network_id) -> None:
        """No answer within the bound: unknown, and a person must look."""
        await flow_sql.give_up(self._store, ctx, effect_id, account_id, network_id)

    async def create(self, ctx: Context, flow: Flow) -> FlowId:
        """Store a flow.

        A subject-scoped flow is refused: no evaluator exists yet, and a flow
        that silently never matches is worse than a refusal.
        """
        ctx.require("behaviour.manage")
        if isinstance(flow, Flow):
            self._refuse_unsupported_flow(flow)
            _refuse_incomplete_flow(flow)
        return await self._store.create_flow(ctx, flow)

    async def update(self, ctx: Context, flow: Flow) -> None:
        """Change a flow. A run waiting under it is checked against the new one before it sends."""
        ctx.require("behaviour.manage")
        if isinstance(flow, Flow):
            self._refuse_unsupported_flow(flow)
            _refuse_incomplete_flow(flow)
        await self._store.update_flow(ctx, flow)

    async def flows(self, ctx: Context, status: FlowStatus | None = None) -> tuple[Flow, ...]:
        """The organisation's flows, or those in one state."""
        ctx.require("behaviour.view")
        return tuple(await self._store.list_flows(ctx, status=status))

    async def get(self, ctx: Context, flow_id: FlowId) -> Flow:
        """One flow."""
        ctx.require("behaviour.view")
        found = await self._store.get_flow(ctx, flow_id)
        if found is None:
            raise ConfigError("The flow is not stored. التدفق غير مسجّل.")
        return found

    async def try_message(
        self, ctx: Context, account_id, text: str, *, kind: str = "conversations.mention",
        person_id=None, language: str | None = None,
    ) -> FlowTrial:
        """What an example message would match and ask. Nothing is stored and nothing is sent.

        The governor's steps are not run: they are asked when a real message is decided.
        """
        ctx.require("behaviour.view")
        account = await self._conversations.get_account(ctx, account_id)
        now = datetime.now(timezone.utc)
        private = kind == "conversations.private_message"
        example = Interaction(
            id=InteractionId(new_id()), account_id=account_id, network=account.network, kind=kind,
            external_id="", visibility=Visibility.PRIVATE if private else Visibility.PUBLIC,
            occurred_at=now, received_at=now, person_id=person_id, text=text, language=language,
        )
        found = await self._matching(ctx, example, account)
        if not found:
            return FlowTrial((), Bilingual("No flow matches.", "لا تدفق يطابقها."))
        flow = await self._store.get_flow(ctx, found[0])
        asked = (
            Bilingual("A draft is kept and nothing is sent.", "تُحفظ مسودة ولا يُرسل شيء.")
            if flow.action_id == "flows.draft" else
            Bilingual("The flow's approval policy is asked.", "تُسأل سياسة اعتماد التدفق.")
            if flow.approval is FlowApproval.POLICY else
            Bilingual(
                "The flow asks nobody; the organisation's checks still decide.",
                "لا يسأل التدفق أحدا، وتبقى فحوص الجهة هي الحاكمة.")
        )
        return FlowTrial(tuple(found), asked, flow.action_id, flow.approval_policy_id)

    def _refuse_unsupported_flow(self, flow: Flow) -> None:
        """One rule for create and update: no flow that can never be evaluated."""
        require_flow_action(self._registries, flow.action_id)
        if flow.subject:
            raise PolicyRefused(
                "A subject-scoped flow cannot be evaluated yet. "
                "لا يمكن تقييم تدفق مقيّد بموضوع بعد.",
                policy_id="flows.subject",
            )

    async def pause(self, ctx: Context, flow_id: FlowId) -> None:
        """Stop matching until resumed."""
        ctx.require("behaviour.manage")
        await self._store.set_status(ctx, flow_id, FlowStatus.PAUSED)

    async def resume(self, ctx: Context, flow_id: FlowId) -> None:
        """Match again."""
        ctx.require("behaviour.manage")
        flow = await self._store.get_flow(ctx, flow_id)
        if flow is None or flow.status is FlowStatus.ARCHIVED:
            raise ConfigError("The flow is not stored or is archived. التدفق غير مسجّل أو مؤرشف.")
        self._refuse_unsupported_flow(flow)
        _refuse_incomplete_flow(replace(flow, status=FlowStatus.ACTIVE))
        await self._store.set_status(ctx, flow_id, FlowStatus.ACTIVE)

    async def archive(self, ctx: Context, flow_id: FlowId) -> None:
        """Keep the flow and stop matching it."""
        ctx.require("behaviour.manage")
        await self._store.set_status(ctx, flow_id, FlowStatus.ARCHIVED)

    async def match(self, ctx: Context, interaction_id: InteractionId) -> list[FlowId]:
        """Flows whose trigger and conditions match this interaction. Any network."""
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        account = await self._conversations.get_account(ctx, interaction.account_id)
        return await self._matching(ctx, interaction, account)

    async def _matching(self, ctx, interaction, account) -> list[FlowId]:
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

    @_tells_when_held
    @_tells_when_refused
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
        if getattr(interaction, "unreadable", False):
            raise PolicyRefused(
                "This message cannot be read, so nothing is written for it. "
                "لا يمكن قراءة هذه الرسالة، فلا يُكتب لها شيء.",
                policy_id="flows.unreadable",
            )
        self._refuse_closed(await self._closed_person(ctx, interaction))
        if getattr(interaction, "revision", 0):
            # An edit of a message that was already answered gets no second reply.
            answered = next((
                run for run in await self._store.runs_for_interaction(ctx, interaction_id)
                if run.answer_id is not None
                and run.status in (FlowRunStatus.DONE, FlowRunStatus.UNKNOWN)
            ), None)
            if answered is not None:
                await self._release_inbound(ctx, interaction_id)
                return answered.id
        if self._triage is not None:
            await self._screen(ctx, interaction)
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
        if (
            interaction.visibility is Visibility.PRIVATE
            and not self._private_action(network_action)
        ):
            raise PolicyRefused(
                "A private interaction is not published. التفاعل الخاص لا يُنشر.",
                policy_id="flows.visibility",
            )
        output = await self._ask_agent(ctx, interaction, flow)
        now = datetime.now(timezone.utc)
        draft = Draft(
            id=DraftId(new_id()), account_id=interaction.account_id, action=network_action,
            state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
            conversation_id=getattr(interaction, "conversation_id", None),
        )
        version = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=output.text,
            language=output.language or "en", written_at=now, by_agent=True,
            source_revision=getattr(interaction, "revision", 0), **_mark(output),
        )
        await self._conversations.create_draft(ctx, draft, version)
        try:
            run_id, _result = await self._send(
                ctx, interaction, draft, version, flow, action, network_action,
            )
        except PolicyRefused as exc:
            if exc.policy_id in (_BLOCKED, "runtime.dispatch"):
                # They blocked the account while the draft was written, or the
                # send has nowhere to go: staff hear why nothing was sent.
                await self._keep_refused(
                    ctx, interaction, draft, flow, action, _refusal_reason(exc),
                )
            raise
        return run_id

    async def _ask_agent(self, ctx, interaction, flow):
        """The agent's draft. No message is lost, and none is tried without end.

        A refusal is told to a person by ``run``. Anything else that gives no
        draft keeps the work for a later try after a longer wait; after a day of
        that it is a refusal too, and a person is told.
        """
        account = await self._conversations.get_account(ctx, interaction.account_id)
        workspace = account.workspace_id
        request = AgentRequest(
            trigger=flow.trigger_id, kind=DraftKind.REPLY,
            outside=(FencedText(
                FenceSource.NETWORK_MENTION, interaction.text, origin=interaction.external_id,
                language=interaction.language,
            ),),
            account_id=interaction.account_id, language=interaction.language,
            person_id=interaction.person_id,
            conversation_id=getattr(interaction, "conversation_id", None),
            history=(await self._answered(ctx, interaction)
                     + await self._exchange(ctx, interaction)),
            **self._style_of(interaction),
            unseen_attachment=getattr(interaction, "has_attachment", False),
        )
        try:
            return await self._drafting.draft_reply(
                ctx if workspace is None else ctx.in_workspace(workspace), request,
            )
        except (PolicyRefused, KillSwitchEngaged):
            raise
        except Exception as exc:
            if not is_answer(exc):
                since = await self._store.held_since(
                    ctx, interaction.id, datetime.now(timezone.utc),
                )
                if since is None or not _overdue(since):
                    if isinstance(exc, CouldNotTell):
                        raise
                    raise CouldNotTell("the agent's draft") from exc
            raise PolicyRefused(_NO_DRAFT, policy_id="flows.agent") from exc

    async def _answered(self, ctx, interaction) -> tuple[FencedText, ...]:
        """What a public message answers: our post from the record, else what the network says."""
        if interaction.visibility is Visibility.PRIVATE:
            return ()
        parent = interaction.in_reply_to_external_id
        if parent:
            ours = await self._conversations.publication_by_external_id(
                ctx, interaction.account_id, parent)
            if ours is not None and ours.draft_id is not None:
                versions = await self._conversations.versions(ctx, ours.draft_id)
                if versions and versions[-1].text:
                    return (FencedText(
                        FenceSource.NETWORK_POST, versions[-1].text[:_EARLIER_CHARS],
                        origin="our-post"),)
        adapter = self._adapter_if_known(interaction)
        if not isinstance(adapter, AnsweredWordsPort):
            return ()
        try:
            said = await adapter.answered(ctx, interaction.account_id, interaction.external_id)
        except KazSocialError as exc:  # the draft is made without it
            if could_not_tell(exc) and not isinstance(exc, NotYet):
                raise  # our own read failed: drafted later, with the words
            logger.warning("What a message answers was not read: %s", type(exc).__name__)
            return ()
        return tuple(
            FencedText(
                FenceSource.NETWORK_POST if item.ours else FenceSource.NETWORK_MENTION,
                item.text[:_EARLIER_CHARS], origin="answered")
            for item in said[:_ANSWERED] if item.text)

    async def _exchange(self, ctx, interaction) -> tuple[FencedText, ...]:
        """What was said in this conversation before this message, oldest first.

        The last few messages, and after each the reply that was sent to it.
        """
        conversation = getattr(interaction, "conversation_id", None)
        if conversation is None:
            return ()
        page = await self._conversations.interactions(
            ctx, interaction.account_id, PageRequest(limit=_LOOKED_AT), frozenset(),
        )
        earlier = [
            item for item in page.items  # newest first
            if item.conversation_id == conversation and item.id != interaction.id
            and item.occurred_at <= interaction.occurred_at and item.text and not item.unreadable
        ][:_EARLIER]
        said: list[FencedText] = []
        for item in reversed(earlier):
            source = (
                FenceSource.PRIVATE_MESSAGE if item.visibility is Visibility.PRIVATE
                else FenceSource.NETWORK_MENTION
            )
            said.append(FencedText(
                source, item.text[:_EARLIER_CHARS], origin=item.external_id,
                language=item.language,
            ))
            for run in await self._store.runs_for_interaction(ctx, item.id):
                if (
                    run.status is not FlowRunStatus.DONE or run.action_id == "flows.draft"
                    or run.draft_id is None
                ):
                    continue
                versions = await self._conversations.versions(ctx, run.draft_id)
                if versions and versions[-1].text:
                    said.append(FencedText(
                        FenceSource.NETWORK_POST, versions[-1].text[:_EARLIER_CHARS],
                        origin="our-reply",
                    ))
        return tuple(said)

    async def _give_up_held(self, ctx, interaction_id, reason) -> None:
        """Record the end of a held reply that no other path recorded."""
        if await self._store.held_since(ctx, interaction_id) is None:
            return
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        await flow_sql.start_run(self._store, ctx, FlowRun(
            id=FlowRunId(new_id()), flow_id=None,
            action_id=(
                "flows.send_private" if interaction.visibility is Visibility.PRIVATE
                else "flows.answer"
            ),
            status=FlowRunStatus.REFUSED, ask_kind=AskKind.QUESTION,
            interaction_id=interaction.id, account_id=interaction.account_id,
            person_id=interaction.person_id,
        ), reason=reason)
        await self._release_inbound(ctx, interaction.id)

    async def _tell_unanswered(self, ctx, interaction_id, exc: PolicyRefused) -> None:
        """A run for a refusal that stored none. No word of a private message."""
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        runs = await self._store.runs_for_interaction(ctx, interaction_id)
        if getattr(interaction, "revision", 0):
            # Edited since: a run for the earlier words does not speak for these.
            runs = [
                run for run in runs if run.draft_id is not None and (
                    await self._conversations.get_draft(ctx, run.draft_id)
                ).state is not DraftState.DISCARDED
            ]
        if runs:
            return  # the refusal is on a run, which its own path told or not
        private = interaction.visibility is Visibility.PRIVATE
        fixed = exc.policy_id in _PRIVATE_REFUSAL or exc.policy_id.startswith("flows.")
        reason = _refusal_reason(exc) if fixed or not private else _reason(
            "A rule refused the reply to this private message. "
            "رفضت قاعدة الرد على هذه الرسالة الخاصة.", exc.policy_id,
        )
        await self._keep_refused(
            ctx, interaction, None, None,
            "flows.send_private" if private else "flows.answer", reason,
        )

    async def _hand_to_person(self, ctx, interaction_id) -> None:
        """A message that ended the process each time it was read: a run that says so."""
        await self._tell_unanswered(ctx, interaction_id, PolicyRefused(
            "The agent stopped three times while reading this message. A person must answer it. "
            "توقف الوكيل ثلاث مرات أثناء قراءة هذه الرسالة. يجب أن يرد عليها شخص.",
            policy_id="flows.interrupted"))

    def _denial_for_staff(self, decision) -> tuple[str, str]:
        """Why the governor refused. For a floor it is the floor's declared title."""
        said = decision.reason
        if said is None:
            return ("The governor refused this.", "رفض الضابط هذا.")
        return (said.en, said.ar)

    async def reply_now(
        self, ctx: Context, interaction_id: InteractionId, draft_id: DraftId,
    ) -> EffectResult | ApprovalPending:
        """Send *draft_id* as the reply to this interaction.

        An approved template is copied into the draft before this call, so the
        method names the draft. The result is what the network did, or
        ``ApprovalPending`` when a person must approve first. A handled
        reply asks ``ConversationStorePort.release_interaction_text``. The job
        ``clear_expired_private_text`` still clears rows whose expiry passed.
        """
        await self._require_active(ctx)
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        await self._refuse_while_waiting(ctx, interaction_id)
        draft = await self._conversations.get_draft(ctx, draft_id)
        version = (await self._conversations.versions(ctx, draft_id))[-1]
        matched = await self.match(ctx, interaction_id)
        flow = await self._store.get_flow(ctx, matched[0]) if matched else None
        record = await self._record(
            ctx, interaction, draft, version, flow, draft.action,
            flow_action=(
                "flows.send_private" if self._private_action(draft.action) else "flows.answer"
            ),
        )
        record = replace(record, asked_by=_member(ctx))
        _run_id, result = await self._execute(ctx, record)
        return result

    async def submit_reply(
        self, ctx: Context, draft_id: DraftId, send_at: datetime | None = None,
    ) -> UUID:
        """Ask for approval of a member's reply or new post; it is sent when approved,
        not before *send_at*.

        The same path as every reply, always asking a person's policy. The
        caller has checked the member's right over the draft. The result is the
        approval request's id, or the run's while no desk could open one.
        """
        member = _member(ctx)
        if member is None:
            raise PolicyRefused(
                "Only a member submits a draft. لا يرسل المسودة للاعتماد إلا عضو.",
                policy_id="flows.member",
            )
        await self._require_active(ctx)
        draft = await self._conversations.get_draft(ctx, draft_id)
        if draft.in_reply_to is None:
            if draft.action != "conversations.publish":
                raise PolicyRefused(
                    "This draft answers no message and is not a new post. "
                    "هذه المسودة لا ترد على رسالة وليست منشورًا جديدًا.",
                    policy_id="flows.post",
                )
            interaction = NewPost(draft.id, draft.account_id)
            flow, flow_action = None, "flows.publish"
        else:
            interaction = await self._conversations.get_interaction(ctx, draft.in_reply_to)
            self._refuse_closed(await self._closed_person(ctx, interaction))
            matched = await self.match(ctx, interaction.id)
            flow = await self._store.get_flow(ctx, matched[0]) if matched else None
            flow_action = (
                "flows.send_private" if self._private_action(draft.action) else "flows.answer"
            )
        if send_at is not None and (send_at.tzinfo is None or send_at <= _now()):
            raise PolicyRefused(
                "Choose a time to come, with its time zone. اختر وقتاً قادماً مع منطقته الزمنية.",
                policy_id="flows.time",
            )
        await self._refuse_while_waiting(ctx, interaction.id)
        version = (await self._conversations.versions(ctx, draft_id))[-1]
        record = await self._record(
            ctx, interaction, draft, version, flow, draft.action, flow_action=flow_action,
        )
        record = replace(record, asked_by=member, approval_required=True, send_at=send_at)
        run_id, result = await self._execute(ctx, record)
        if not isinstance(result, ApprovalPending):
            return run_id
        state = await self._waiting(ctx, await self._store.get_run(ctx, run_id))
        return state.request_id or run_id

    async def send_times(
        self, ctx: Context, account_id, draft_ids: tuple[DraftId, ...],
    ) -> tuple[str, dict]:
        """The account's workspace zone, and the time chosen for each draft that waits for one.

        The caller passes only an account and drafts this member may see.
        """
        account = await self._conversations.get_account(ctx, account_id)

        async def work(session):
            zone = await session.fetch_value(
                "select kazsocial_workspace_timezone(%s, %s)",
                (ctx.tenant_id, account.workspace_id),
            )
            rows = await session.fetch_all(
                "select draft_id, send_at from flow_runs where tenant_id = %s "
                "and draft_id = any(%s::uuid[]) and status = 'waiting_for_approval' "
                "and send_at is not null",
                (ctx.tenant_id, list(draft_ids)),
            )
            return zone or "UTC", {row["draft_id"]: row["send_at"] for row in rows}

        return await flow_sql._db(self._store).transaction(ctx, work)

    async def set_send_time(self, ctx: Context, draft_id: DraftId, send_at: datetime) -> None:
        """Change a submitted reply's time, until it begins."""
        if send_at.tzinfo is None or send_at <= _now():
            raise PolicyRefused(
                "Choose a time to come, with its time zone. اختر وقتاً قادماً مع منطقته الزمنية.",
                policy_id="flows.time",
            )
        run_id = await self._store.waiting_of_draft(ctx, draft_id)
        if run_id is None or not await self._store.change_send_time(ctx, run_id, send_at):
            raise PolicyRefused(
                "This time can no longer be changed. لم يعد بالإمكان تغيير هذا الوقت.",
                policy_id="flows.time",
            )

    async def take_back(self, ctx: Context, draft_id: DraftId) -> None:
        """Withdraw a submitted reply before its time begins: nothing is sent.

        A send that has started holds its run past this point and is not undone.
        """
        run_id = await self._store.waiting_of_draft(ctx, draft_id)
        # Moving the time first proves the run waits and has not begun.
        if run_id is None or not await self._store.change_send_time(
            ctx, run_id, _now() + timedelta(days=365),
        ):
            raise PolicyRefused(
                "This can no longer be taken back. لم يعد بالإمكان سحبه.", policy_id="flows.time",
            )
        run = await self._store.get_run(ctx, run_id)
        await self._end_waiting(ctx, run, FlowRunStatus.REFUSED, reason=_reason(_TAKEN_BACK))

    async def _wait_for_time(self, ctx, run, request_id) -> None:
        """``NotYet`` before the run's time; a refusal once it is too late or expired."""
        send_at, reached = await self._store.send_time(ctx, run.id)
        if send_at is None:
            return
        now = _now()
        if now < send_at:
            raise NotYet(min(send_at, now + timedelta(seconds=_TIME_LOOK_S)))
        if request_id is not None and await self._sql_true(
            ctx, "select kazsocial_approval_expired(%s)", (request_id,),
        ):
            raise PolicyRefused(_EXPIRED_WHILE_WAITING, policy_id="flows.expired")
        if reached is not None:
            return
        decided = None if request_id is None else await self._decided_at(ctx, request_id)
        # An approval given after the time is not the worker having been down.
        if now - max(send_at, decided or send_at) > _LATE:
            raise PolicyRefused(_LATE_SEND, policy_id="flows.late")
        await self._store.mark_due(ctx, run.id)

    async def _decided_at(self, ctx, request_id) -> datetime | None:
        async def work(session):
            return await session.fetch_value(
                "select kazsocial_approval_decided_at(%s)", (request_id,),
            )

        return await flow_sql._db(self._store).transaction(ctx, work)

    async def draft_from_brief(
        self, ctx: Context, account_id: ConnectedAccountId, brief: DraftBrief,
    ) -> DraftId:
        """The agent writes a post from *brief*, as this member's draft. Nothing is sent."""
        member = _member(ctx)
        if member is None:
            raise NotPermitted("draft.create")
        await self._require_active(ctx)
        account = await self._conversations.get_account(ctx, account_id)
        workspace = account.workspace_id
        await self._require_right(ctx, "draft.create", account)
        if self._drafting is None:
            raise NotWired("flows.draft_from_brief")
        asked = "\n".join((brief.topic, *brief.points, *brief.links))
        output = await self._drafting.draft_post(
            ctx if workspace is None else ctx.in_workspace(workspace),
            AgentRequest(
                trigger="flows.member_request", kind=DraftKind.POST, instructions=asked,
                account_id=account_id, language=brief.language.value,
                persona_id=brief.persona_id, requested_by=member,
            ),
        )
        now = _now()
        draft = Draft(
            id=DraftId(new_id()), account_id=account_id, action="conversations.publish",
            state=DraftState.DRAFTING, created_at=now, created_by=member,
        )
        return await self._conversations.create_draft(ctx, draft, DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=output.text,
            language=output.language, written_at=now, by_agent=True,
            needs_person=bool(output.needs_human),
        ))

    async def _require_right(
        self, ctx: Context, permission: str, account, member: UUID | None = None,
    ) -> None:
        """``NotPermitted`` unless this member holds *permission* over the account."""
        workspace = account.workspace_id

        async def may(session):
            return await session.fetch_value(
                "select kazsocial_member_may(%s, %s, %s, %s, %s, "
                "kazsocial_workspace_org_unit(%s, %s))",
                (ctx.tenant_id, member or ctx.actor.id, permission, workspace, account.id,
                 ctx.tenant_id, workspace),
            )

        if await flow_sql._db(self._store).transaction(ctx, may) is not True or (
            ctx.workspace_id is not None and ctx.workspace_id != workspace
        ):
            raise NotPermitted(permission)

    async def delete_post(
        self, ctx: Context, publication_id: PublicationId,
    ) -> EffectResult | DeletionPending:
        """Delete one of our own published posts on its network. It cannot be undone.

        The governor decides. Where a person must approve it, a request of its
        own is opened about this publication and nothing is deleted until it is
        approved. The journal holds one attempt per publication, and an unknown
        outcome is never tried again.
        """
        member = _member(ctx)
        if member is None:
            raise NotPermitted("post.delete")
        await self._require_active(ctx)
        return await self._delete(ctx, publication_id, member)

    async def _delete(
        self, ctx: Context, publication_id, member: UUID,
    ) -> EffectResult | DeletionPending:
        publication = await self._conversations.get_publication(ctx, publication_id)
        account = await self._conversations.get_account(ctx, publication.account_id)
        await self._require_right(ctx, "post.delete", account, member)
        if publication.state is PublicationState.DELETED:
            raise PolicyRefused("It is already deleted. حُذف من قبل.", policy_id="flows.deleted")
        if publication.state is not PublicationState.PUBLISHED or not publication.external_id:
            raise PolicyRefused(
                "Only a published post is deleted. لا يُحذف إلا منشور نُشر.", policy_id="flows.post",
            )
        await self._require_signed_in(ctx, account.id)
        network = str(account.network)
        method, role = self._binding(network, "conversations.delete")
        draft, version = await self._sent_words(ctx, publication)
        # With the words kept, an approval and the permit are bound to them.
        # Without them the permit names the post, and no approval can be shown.
        proposed = ProposedAction(
            action="conversations.delete", account_id=account.id,
            text=publication.external_id if version is None else version.text,
            draft_id=None if version is None else draft.id,
            draft_version=None if version is None else version.number,
            subject_id=None if version is None else publication.id,
        )
        key = f"conversations.delete:{publication.id}"
        # An attempt that left, or may have, is the answer: nothing is asked again.
        earlier = await self._effect_status(ctx, key)
        if earlier in _MAY_HAVE_LEFT:
            if earlier in ("done", "reconciled_done"):
                await self._conversations.set_publication_state(
                    ctx, publication.id, PublicationState.DELETED, None, "",
                )
                return EffectResult(Outcome.DONE, EffectId(publication.id))
            return EffectResult(Outcome.UNKNOWN, EffectId(publication.id))
        decision = await self._governor.decide(ctx, proposed, UseKind.MENTION, asked_by=member)
        if decision.unread:
            raise CouldNotTell("what the governor needs")
        if (
            decision.outcome is GovernorOutcome.ASK and version is not None
            and self._approvals is not None
        ):
            return await self._ask_to_delete(ctx, publication, proposed, draft, version)
        if decision.outcome is not GovernorOutcome.ALLOW:
            said = decision.reason
            raise PolicyRefused(
                "The governor refused this. رفض الضابط هذا." if said is None
                else f"{said.en} {said.ar}",
                policy_id=decision.step.value if decision.step else "governor.decide",
            )
        intent = EffectIntent(
            kind="conversations.delete", target=str(account.id), idempotency_key=key,
            request_digest=content_digest(proposed.text), summary="A post is deleted.",
            workspace_id=account.workspace_id, network=network,
            draft_id=proposed.draft_id, draft_version=proposed.draft_version,
        )
        permit = await self._governor.permit(ctx, decision.id)
        adapter = self._adapter_for(network)
        hung = NewPost(publication.id, account.id)

        async def still_allowed() -> bool:
            return await self._governor.recheck(
                ctx, proposed, UseKind.MENTION, decision.id, asked_by=member,
            ) is None

        async def act(journal) -> EffectResult:
            if not await still_allowed():
                return EffectResult(Outcome.REFUSED, journal.id, detail=_STOPPED)
            try:
                return await perform_network(
                    adapter, method, role, ctx, permit, hung, None, None, self._conversations,
                    target=(publication.external_id,), still_allowed=still_allowed,
                )
            except (RefusedBeforeEffect, DeliveryNotStarted) as exc:
                return EffectResult(Outcome.REFUSED, journal.id, detail=exc.safe_message)
            except CredentialsRefused as exc:
                await self._conversations.require_sign_in(
                    ctx, account.id, account.connected_at,
                    withdrawn=isinstance(exc, ConsentWithdrawn),
                )
                return EffectResult(Outcome.REFUSED, journal.id, detail=_SIGNED_OUT)
            except Exception as exc:
                return EffectResult(
                    Outcome.UNKNOWN, journal.id,
                    detail=getattr(exc, "safe_message", None)
                    or "The outcome is unknown. النتيجة غير معروفة.",
                )

        result = await self._effects.perform(
            ctx, intent, act, autonomous=False, permit=permit, retry_refused=True,
        )
        if result.outcome is Outcome.DONE:
            await self._conversations.set_publication_state(
                ctx, publication.id, PublicationState.DELETED, None, "",
            )
            if decision.approval_request_id is not None:
                await self._record_execution(ctx, decision.approval_request_id)
        return result

    async def _sent_words(self, ctx: Context, publication):
        """The draft and the version that left as this post. Neither when not kept."""
        if publication.draft_id is None or publication.effect_id is None:
            return None, None
        sent = await self._effects.get(ctx, publication.effect_id)
        draft = await self._conversations.get_draft(ctx, publication.draft_id)
        latest = (await self._conversations.versions(ctx, draft.id))[-1]
        if sent is None or not latest.text or content_digest(latest.text) != sent.request_digest:
            return None, None
        return draft, latest

    async def _ask_to_delete(self, ctx, publication, proposed, draft, version) -> DeletionPending:
        """One request about this publication, and its cards. Asking again reuses both."""
        hung = NewPost(publication.id, proposed.account_id, new_post=False, deleting=True)
        request_id = await self._approvals.open_request(ctx, hung, draft, version, proposed)
        try:
            await self._approvals.send_card(ctx, hung, request_id, draft, version)
        except PolicyRefused as exc:
            logger.warning("A deletion's card was not sent: %s", exc.policy_id)
        return DeletionPending(request_id)

    async def _delete_approved(self, ctx: Context, publication_id, member) -> bool:
        """Carry out an approved deletion. False keeps the completion for another try."""
        if member is None:
            return True
        await self._require_active(ctx)
        try:
            result = await self._delete(
                ctx, PublicationId(UUID(str(publication_id))), UUID(str(member)),
            )
        except (PolicyRefused, NotPermitted) as exc:
            logger.warning("An approved deletion was not carried out: %s", type(exc).__name__)
            return True
        return getattr(result, "detail", "") not in (STALE_EFFECT, IN_FLIGHT_EFFECT)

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

    async def draft_template(
        self, ctx: Context, interaction_id: InteractionId, template_id: MessageTemplateId,
    ) -> DraftId:
        """A draft that answers this private message with an approved template.

        Its text is the template's recorded wording. Send it with
        :meth:`send_private`, which holds it to the floors, the opt-out and
        approval of any private send; only the reply window does not close it.
        """
        await self._require_active(ctx)
        interaction = await self._conversations.get_interaction(ctx, interaction_id)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        template = await self._conversations.get_template(ctx, template_id)
        if (
            interaction.visibility is not Visibility.PRIVATE
            or template.account_id != interaction.account_id
            or template.status is not TemplateStatus.APPROVED
            or not template.body
        ):
            raise PolicyRefused(
                "This template does not answer this message. هذا القالب لا يرد على هذه الرسالة.",
                policy_id="flows.send_private",
            )
        now = datetime.now(timezone.utc)
        member = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None
        draft = Draft(
            id=DraftId(new_id()), account_id=interaction.account_id,
            action=_DRAFT_ACTION[Visibility.PRIVATE], state=DraftState.DRAFTING,
            created_at=now, in_reply_to=interaction.id,
            conversation_id=interaction.conversation_id, created_by=member,
        )
        return await self._conversations.create_draft(ctx, draft, DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=template.body,
            language=template.language, written_at=now, written_by=member,
            extras={"template_id": str(template.id)},
        ))

    async def send_private(
        self, ctx: Context, account_id: ConnectedAccountId, person_id: NetworkPersonId,
        draft_id: DraftId,
    ) -> EffectResult | ApprovalPending:
        """Send *draft_id* to this person, after a permit, only if they wrote first.

        The wording is the draft. The result is what the network did, or
        ``ApprovalPending`` when a person must approve first. Expired
        private text stays the job ``clear_expired_private_text``.
        """
        await self._require_active(ctx)
        draft = await self._conversations.get_draft(ctx, draft_id)
        if draft.in_reply_to is None:
            raise PolicyRefused(
                "A private send names the message it answers. الإرسال الخاص يسمّي الرسالة التي يرد عليها.",
                policy_id="flows.send_private",
            )
        if not self._private_action(draft.action):
            raise PolicyRefused(
                "This draft is not a private message. هذه المسودة ليست رسالة خاصة.",
                policy_id="flows.send_private",
            )
        interaction = await self._conversations.get_interaction(ctx, draft.in_reply_to)
        self._refuse_closed(await self._closed_person(ctx, interaction))
        await self._refuse_while_waiting(ctx, interaction.id)
        version = (await self._conversations.versions(ctx, draft_id))[-1]
        matched = await self.match(ctx, interaction.id)
        flow = await self._store.get_flow(ctx, matched[0]) if matched else None
        record = await self._record(
            ctx, interaction, draft, version, flow, draft.action,
            flow_action="flows.send_private", person_id=person_id, account_id=account_id,
        )
        record = replace(record, asked_by=_member(ctx))
        _run_id, result = await self._execute(ctx, record)
        return result

    async def _refuse_while_waiting(self, ctx, interaction_id) -> None:
        """A waiting run holds its interaction: nothing else answers it, before any permit."""
        runs = await self._store.runs_for_interaction(ctx, interaction_id)
        if any(run.status is FlowRunStatus.WAITING_FOR_APPROVAL for run in runs):
            raise PolicyRefused(flow_sql.WAITING_HOLDS, policy_id="flows.waiting")

    def _private_action(self, network_action: str) -> bool:
        """Whether the registry gives this action exactly one visibility, private.

        No answer, or two answers, is a refusal. It never defaults to public or
        private.
        """
        visibility = action_visibility(self._registries, network_action)
        if visibility is None:
            raise PolicyRefused(
                "The action has no single visibility. الإجراء بلا ظهور واحد.",
                policy_id="flows.visibility",
            )
        return visibility == "private"

    async def _semantics(
        self, network_id: str, network_action: str, interaction_kind: str,
    ) -> ActionSemantics:
        """Resolve what an action does, once, from the registry.

        Visibility has exactly one answer. A use kind, the port method, the
        role and the template handling follow from it. A caller cannot choose
        a different visibility for the same action.
        """
        private = self._private_action(network_action)
        use = (
            UseKind.PRIVATE_MESSAGE if private
            else UseKind.SUMMON if interaction_kind == "conversations.summon"
            else UseKind.MENTION
        )
        method, role = self._binding(network_id, network_action)
        return ActionSemantics(network_action, private, use, method, role)

    async def _record(
        self, ctx, interaction, draft, version, flow, network_action: str, *,
        flow_action: str | None = None, person_id=None, account_id=None,
        expected: tuple[int, str] | None = None,
    ) -> SendRecord:
        """Build the one record a send uses, from stored facts only.

        It refuses a draft that does not belong to this account, interaction,
        action and conversation, an interaction deleted on its network, and a
        version that is not the claimed decision's own version and digest
        (``expected``), or one superseded since.
        """
        if account_id is not None and account_id != interaction.account_id:
            raise PolicyRefused(
                "The private send does not match this account. الإرسال الخاص لا يطابق هذا الحساب.",
                policy_id="flows.send_private",
            )
        if getattr(interaction, "deleted_on_network_at", None) is not None:
            raise PolicyRefused(
                "The interaction was deleted on its network. حُذف التفاعل على شبكته.",
                policy_id="flows.deleted",
            )
        if draft.state is DraftState.DISCARDED and getattr(interaction, "revision", 0):
            raise PolicyRefused(_EDITED, policy_id="flows.edited")
        if not network_action:
            raise PolicyRefused(
                "This flow action is not sent from here. هذا الإجراء لا يُرسل من هنا.",
                policy_id="flows.action",
            )
        if (flow_action == "flows.publish") != isinstance(interaction, NewPost):
            raise PolicyRefused(
                "A new post answers no message. المنشور الجديد لا يرد على رسالة.",
                policy_id="flows.action",
            )
        account = await self._conversations.get_account(ctx, interaction.account_id)
        semantics = await self._semantics(
            str(account.network), network_action, interaction.kind,
        )
        if (
            getattr(draft, "account_id", None) != interaction.account_id
            or getattr(draft, "in_reply_to", None) != _answers(interaction)
            or getattr(draft, "action", None) != network_action
            or getattr(version, "draft_id", None) != draft.id
        ):
            raise PolicyRefused(
                "The draft does not belong to this interaction. المسودة لا تخص هذا التفاعل.",
                policy_id="flows.draft",
            )
        if (
            getattr(draft, "conversation_id", None) != getattr(interaction, "conversation_id", None)
            and (
                getattr(draft, "conversation_id", None) is not None
                or getattr(interaction, "conversation_id", None) is not None
            )
            and semantics.private
        ):
            raise PolicyRefused(
                "The draft is for another conversation. المسودة لمحادثة أخرى.",
                policy_id="flows.draft",
            )
        latest = (await self._conversations.versions(ctx, draft.id))[-1]
        digest = content_digest(version.text)
        if expected is not None:
            number, wanted = expected
            if (
                version.number != number or digest != wanted
                or latest.number != number or content_digest(latest.text) != wanted
            ):
                raise PolicyRefused(
                    "The revision changed after approval. تغيّر النص بعد الاعتماد.",
                    policy_id="approval.superseded",
                )
        conversation = None
        if interaction.conversation_id is not None:
            conversation = await self._conversations.get_conversation(
                ctx, interaction.conversation_id,
            )
        person = None
        if interaction.person_id is not None:
            try:
                person = await self._conversations.get_person(ctx, interaction.person_id)
            except (ConfigError, NotWired) as exc:
                if could_not_tell(exc):
                    raise
                person = None
        key = await self._send_key(
            ctx, network_action, interaction.id, draft.id, version.number,
            version.source_revision, digest,
        )
        approval_required = False
        approval_policy = None
        if flow is not None:
            approval_policy = flow.approval_policy_id
            approval_required = flow.approval is FlowApproval.POLICY or approval_policy is not None
        return SendRecord(
            account=account, interaction=interaction, conversation=conversation,
            person=person, draft=draft, version=version, digest=digest, flow=flow,
            flow_action=flow_action or network_action, semantics=semantics,
            audience=person_id if person_id is not None else interaction.person_id,
            approval_required=approval_required, approval_policy_id=approval_policy,
            key=key,
        )

    async def _send_key(
        self, ctx, action: str, interaction_id, draft_id, version: int, revision, digest: str,
    ) -> str:
        """The journal key of this draft's send. One draft always gets the same one.

        The plain key is one send of this version of the reply. While it may
        have left, it stays the key for every draft, so nothing is sent twice.
        Once it proves that nothing left and it is another draft's, this draft
        gets a key of its own. A row that only stopped on a read is still being
        tried, by whatever draft comes next (an automatic retry writes a new
        one), and keeps its age; once a run of this interaction has ended since,
        that reply is given up and the row is like any other. The row's draft is
        the publication's, or its text where no publication was written.
        """
        plain = _effect_key(action, interaction_id, version, revision)
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_one(
                "with n as (select * from kazsocial_effect_never_left(%s, %s)) "
                "select n.free and (not n.unread or exists ("
                "select 1 from flow_runs run where run.tenant_id = %s "
                "and coalesce(run.interaction_id, run.draft_id) = %s "
                "and run.action_id <> 'flows.draft' "
                "and run.status in ('refused', 'failed') and run.updated_at >= n.first_at"
                ")) as free, e.request_digest, "
                "kazsocial_publication_draft(%s, e.id) as draft_id "
                "from n, kazsocial_effect_delivery(%s, %s) e",
                (
                    ctx.tenant_id, plain, ctx.tenant_id, interaction_id,
                    ctx.tenant_id, ctx.tenant_id, plain,
                ),
            )

        row = await database.transaction(ctx, work)
        if row is None or row["free"] is not True:
            return plain
        found = row["draft_id"]
        mine = (
            str(found) == str(draft_id) if found is not None
            else str(row["request_digest"]) == digest
        )
        return plain if mine else _effect_key(
            action, interaction_id, version, revision, draft_id,
        )

    async def _execute(
        self, ctx, record: SendRecord, *, waiting=None, claimed_decision=None,
    ) -> tuple[FlowRunId | None, EffectResult | ApprovalPending]:
        """The only place a send is decided, permitted, claimed, dispatched and settled.

        Every route hands its record here. It asks the governor, waits when the
        answer is ASK, takes the permit, requires that permit to name this exact
        record, claims the slot and the journal, runs the final gate,
        dispatches, records the outcome and releases only what it claimed.
        A recovery passes the decision it already claimed instead of asking again.
        A lasting refusal of a waiting run ends that run and releases its slot;
        a missing approval keeps it waiting.
        """
        try:
            run_id, result = await self._execute_route(
                ctx, record, waiting=waiting, claimed_decision=claimed_decision,
            )
            return run_id, result
        except PolicyRefused as exc:
            if waiting is None or exc.policy_id in _KEEP_WAITING:
                raise
            await self._end_waiting(
                ctx, waiting, FlowRunStatus.REFUSED, reason=_refusal_reason(exc),
            )
            raise

    async def _execute_route(
        self, ctx, record: SendRecord, *, waiting=None, claimed_decision=None,
    ) -> tuple[FlowRunId | None, EffectResult | ApprovalPending]:
        """The run id is None when this attempt stored no run of its own."""
        # Before anything is decided or claimed: a refusal here would end the work.
        await self._require_signed_in(ctx, record.interaction.account_id)
        self._refuse_public(record)
        if record.semantics.private:
            self._refuse_private(await self._private_problem(ctx, record))
        if claimed_decision is not None:
            decision = claimed_decision
        else:
            decision = await self._governor.decide(
                ctx, record.proposed(), record.semantics.use,
                requires_approval=record.approval_required or waiting is not None,
                approval_policy_id=record.approval_policy_id, **_asked(record),
            )
        if decision.outcome is GovernorOutcome.DENY:
            await self._require_signed_in(ctx, record.interaction.account_id)
        if decision.unread:
            # Not a no: no refused run, no release, no end for a waiting run.
            raise CouldNotTell("what the governor needs")
        if (
            decision.action != record.network_action
            or decision.account_id != record.interaction.account_id
            or decision.draft_id != record.draft.id
            or decision.draft_version != record.version.number
            or decision.content_digest != record.digest
        ):
            raise PolicyRefused(
                "The decision is not for this draft. القرار ليس لهذه المسودة.",
                policy_id="governor.permit",
            )
        # The bound runs from the first hold, whatever the answer is now. A send
        # that may already have left is settled by its journal instead.
        since = await self._store.held_since(ctx, record.interaction.id)
        held_too_long = (
            since is not None and _overdue(since)
            and await self._effect_status(ctx, record.effect_key()) not in _MAY_HAVE_LEFT
        )
        if decision.outcome is GovernorOutcome.ASK and not held_too_long:
            if waiting is not None:
                asked = (await self._waiting(ctx, waiting)).request_id
                # A claimed one may have left: its journal is read first.
                if (
                    asked is not None and await self._ran_out(ctx, asked)
                    and not await self._request_claimed(ctx, asked)
                ):
                    raise PolicyRefused(_EXPIRED_WHILE_WAITING, policy_id="approval.expired")
                if await self._ask_a_person(ctx, record, waiting, decision):
                    raise PolicyRefused(
                        "A person is asked to approve this. طُلب من شخص اعتماد هذا.",
                        policy_id="approval.replaced",
                    )
                raise PolicyRefused(
                    "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                    policy_id="approval",
                )
            return await self._wait(ctx, record, decision)
        if (
            not held_too_long and decision.outcome is GovernorOutcome.HOLD
            and decision.not_before is not None
        ):
            since = await self._store.held_since(
                ctx, record.interaction.id, decision.not_before,
            )
            if _may_wait(since, decision.not_before):
                # Nothing is recorded as ended: the work, or the approval, waits.
                raise _QuietHold(decision.not_before)
            held_too_long = True
        if held_too_long or decision.outcome is not GovernorOutcome.ALLOW:
            floor = "quota" if held_too_long else (
                decision.floor_ids[0] if decision.floor_ids else (
                    decision.step.value if decision.step else "governor.decide"
                )
            )
            if waiting is not None:
                said = decision.reason
                raise PolicyRefused(
                    _HELD_TOO_LONG if held_too_long
                    else "The governor refused this. رفض الضابط هذا." if said is None
                    else f"{said.en} {said.ar}",
                    policy_id=floor,
                )
            why = self._denial_for_staff(decision)
            await flow_sql.start_run(self._store, ctx, FlowRun(
                id=FlowRunId(new_id()), flow_id=None if record.flow is None else record.flow.id,
                action_id=record.flow_action, status=FlowRunStatus.REFUSED,
                ask_kind=AskKind.QUESTION, interaction_id=_answers(record.interaction),
                account_id=record.interaction.account_id, person_id=record.audience,
                draft_id=record.draft.id, decision_id=decision.id,
            ), reason=(
                _reason(_HELD_TOO_LONG) if held_too_long
                else why if since is not None and not decision.floor_ids
                else None if since is None and _ordinary_denial(decision)
                else (f"{why[0]} [{floor}]", f"{why[1]} [{floor}]")
            ))
            await self._release_inbound(ctx, record.interaction.id)
            raise PolicyRefused(
                "The governor refused this. رفض الضابط هذا.", policy_id=floor,
            )
        if waiting is not None and decision.approval_request_id is None:
            raise PolicyRefused(
                "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                policy_id="approval",
            )
        state = Waiting() if waiting is None else await self._waiting(ctx, waiting)
        if waiting is not None and state.request_id is not None and (
            str(decision.approval_request_id) != str(state.request_id)
        ):
            raise PolicyRefused(
                "The approval is not the one this run waits for. "
                "الاعتماد ليس الذي ينتظره هذا التشغيل.",
                policy_id="approval.request",
            )
        if waiting is None and record.send_at is not None:
            raise PolicyRefused(
                "A time to send needs an approval to wait for. وقت الإرسال يحتاج اعتماداً ينتظره.",
                policy_id="flows.time",
            )
        if claimed_decision is not None:
            permit = await self._governor._permit_for_claimed(
                ctx, decision.id, record.effect_key(),
            )
        else:
            permit = await self._governor.permit(ctx, decision.id)
        _require_bound_permit(permit, record)
        answer_id, post_key, result, owned, stored = await self._deliver(
            ctx, record, permit, waiting_run_id=None if waiting is None else waiting.id,
            approval_request_id=decision.approval_request_id,
        )
        if stored:
            # Another delivery claimed this slot and journal; its run is the
            # record. A waiting run is settled from that stored outcome.
            if waiting is not None and result.detail not in (STALE_EFFECT, IN_FLIGHT_EFFECT):
                await self._settle_waiting_from_result(ctx, waiting, decision, result)
            return None, result
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            if waiting is not None and result.detail == STALE_EFFECT:
                stored_effect = await self._effects.get(ctx, result.effect_id)
                if stored_effect is not None and stored_effect.status not in (
                    EffectStatus.PENDING, EffectStatus.RUNNING,
                ):
                    await self._settle_recorded(
                        ctx, waiting, stored_effect.status.value, decision.approval_request_id,
                    )
            return None, result
        status = _settled_status(result)
        if waiting is None:
            run = FlowRun(
                id=FlowRunId(new_id()), flow_id=None if record.flow is None else record.flow.id,
                action_id=record.flow_action, status=status, ask_kind=AskKind.QUESTION,
                interaction_id=_answers(record.interaction),
                account_id=record.interaction.account_id,
                person_id=record.audience, draft_id=record.draft.id, decision_id=decision.id,
            )
            if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
                if owned:
                    await self._store.release_answer(
                        ctx, record.interaction.account_id, post_key, result.effect_id,
                    )
                await flow_sql.start_run(
                    self._store, ctx, run,
                    reason=(
                        _reason(result.detail, _BLOCKED)
                        if result.detail == _PRIVATE_REFUSAL[_BLOCKED]
                        else _reason(result.detail)
                        if result.detail in (
                            _WAIT_TOO_LONG, _WAITED_TOO_LONG, _CHANGED_MEANWHILE,
                            _HELD_TOO_LONG, _EXPIRED_WHILE_WAITING, _APPROVER_LEFT, _CONTENT_GONE,
                            *_REVOKED.values(),
                        ) or since is not None
                        else None
                    ),
                )
                await self._release_inbound(ctx, record.interaction.id)
                if result.detail == _APPROVER_LEFT:
                    await self._close_lapsed(ctx, decision.approval_request_id)
                return run.id, result
            run = FlowRun(
                id=run.id, flow_id=run.flow_id, action_id=run.action_id, status=run.status,
                ask_kind=run.ask_kind, interaction_id=run.interaction_id,
                account_id=run.account_id, person_id=run.person_id, draft_id=run.draft_id,
                decision_id=run.decision_id, answer_id=answer_id,
            )
            await self._store.start_run(ctx, run)
            if status is FlowRunStatus.DONE:
                await self._release_inbound(ctx, record.interaction.id)
            if (
                status is FlowRunStatus.DONE
                and decision.approval_request_id is not None
                and self._approvals is not None
            ):
                await self._record_execution(ctx, decision.approval_request_id)
            return run.id, result
        try:
            await self._finish_waiting(
                ctx, waiting, decision.id, status, _reason(result.detail),
            )
        except ConfigError as exc:
            # A network deletion can take the run away while its send is in
            # flight. The erasing left it to this send, so staff hear from here.
            if could_not_tell(exc):
                raise
            if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
                await flow_sql.tell_run_gone(
                    self._store, ctx, _reason(result.detail), waiting.id, result.effect_id,
                )
        if result.detail == _APPROVER_LEFT:
            await self._close_lapsed(ctx, decision.approval_request_id)
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
            await self._store.release_answer(
                ctx, record.interaction.account_id, post_key,
                result.effect_id if owned else None, waiting_run_id=waiting.id,
            )
        elif (
            status is FlowRunStatus.DONE
            and self._approvals is not None
            and decision.approval_request_id is not None
        ):
            await self._record_execution(ctx, decision.approval_request_id)
        if status is not FlowRunStatus.UNKNOWN:
            await self._release_inbound(ctx, record.interaction.id)
        return waiting.id, result

    async def _send(
        self, ctx, interaction, draft, version, flow, flow_action: str, network_action: str,
        person_id=None, account_id=None,
    ):
        """Build the record and run the one send path. A dispatch gap is a refusal."""
        network_action = _network_action_for(self._registries, flow_action) or network_action
        try:
            record = await self._record(
                ctx, interaction, draft, version, flow, network_action,
                flow_action=flow_action, person_id=person_id, account_id=account_id,
            )
        except (ConfigError, NotWired) as exc:
            if could_not_tell(exc):
                raise
            refused = exc
        except PolicyRefused as exc:
            if exc.policy_id != "runtime.dispatch":
                raise
            refused = exc
        else:
            run_id, result = await self._execute(ctx, record)
            if run_id is None:
                run_id = await self._met_another_attempt(ctx, record, result)
            return run_id, result
        # Nothing was sent and no journal was opened: the run says why.
        run_id = await self._keep_refused(
            ctx, interaction, draft, flow, flow_action, _reason(refused.safe_message),
        )
        return run_id, EffectResult(Outcome.REFUSED, new_id(), detail=refused.safe_message)

    async def _met_another_attempt(self, ctx, record: SendRecord, result) -> FlowRunId:
        """The stored run for a reply that met another attempt at the same message.

        While the other attempt may still land, ``CouldNotTell`` keeps the work:
        it is tried again after a growing wait and nothing is finished.
        """
        unsettled = CouldNotTell("whether an earlier attempt to answer this message landed")
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            raise unsettled
        effect = await self._effects.get(ctx, result.effect_id)
        if effect is None or effect.status in (EffectStatus.PENDING, EffectStatus.RUNNING):
            raise unsettled
        interaction = record.interaction
        post_key = _delivery_key(interaction, record.account)
        runs = await self._store.runs_for_interaction(ctx, interaction.id)
        if any(run.status is FlowRunStatus.WAITING_FOR_APPROVAL for run in runs):
            raise unsettled
        if effect.status in (
            EffectStatus.REFUSED, EffectStatus.RECONCILED_ABSENT, EffectStatus.ABANDONED,
        ):
            await self._store.release_answer(ctx, interaction.account_id, post_key, effect.id)
            if effect.idempotency_key != record.effect_key():
                # Another attempt sent nothing: the next try claims a free slot.
                raise unsettled
            ended = (FlowRunStatus.REFUSED, FlowRunStatus.FAILED)
            found = [run.id for run in runs if run.status in ended]
            return found[-1] if found else await self._keep_refused(
                ctx, interaction, record.draft, record.flow, record.flow_action, None,
            )
        # It was sent, or may have been: there is no second reply.
        sent = (FlowRunStatus.DONE, FlowRunStatus.UNKNOWN)
        answered = next((run.id for run in runs if run.status in sent), None)
        if answered is not None:
            return answered
        slot = await flow_sql.slot_of(self._store, ctx, interaction.account_id, post_key)
        if slot is None or str(slot[1]) != str(effect.id):
            return await self._keep_refused(
                ctx, interaction, record.draft, record.flow, record.flow_action, _reason(
                    "Another attempt to answer this message was sent, or may have been, "
                    "so this reply is not sent. أُرسلت محاولة أخرى للرد على هذه الرسالة، "
                    "أو ربما أُرسلت، فلن يُرسل هذا الرد."
                ),
            )
        # It left and its run was never stored: the run is stored now.
        status = (
            FlowRunStatus.UNKNOWN if effect.status is EffectStatus.UNKNOWN
            else FlowRunStatus.DONE
        )
        run_id = FlowRunId(new_id())
        await self._store.start_run(ctx, FlowRun(
            id=run_id, flow_id=None if record.flow is None else record.flow.id,
            action_id=record.flow_action, status=status, ask_kind=AskKind.QUESTION,
            interaction_id=_answers(interaction), account_id=interaction.account_id,
            person_id=record.audience, answer_id=slot[0],
        ))
        if status is FlowRunStatus.DONE:
            await self._release_inbound(ctx, interaction.id)
        return run_id

    async def _keep_refused(self, ctx, interaction, draft, flow, flow_action: str, reason):
        """Store a run that ended before any send, and tell staff why."""
        run_id = FlowRunId(new_id())
        await flow_sql.start_run(self._store, ctx, FlowRun(
            id=run_id, flow_id=None if flow is None else flow.id, action_id=flow_action,
            status=FlowRunStatus.REFUSED, ask_kind=AskKind.QUESTION,
            interaction_id=_answers(interaction), account_id=interaction.account_id,
            person_id=interaction.person_id, draft_id=None if draft is None else draft.id,
        ), reason=reason)
        await self._release_inbound(ctx, interaction.id)
        return run_id

    def _waiting_action(self, flow_action: str, draft) -> str | None:
        """The network action a waiting run sends. None when it sends nothing.

        A shared flow action says only that a reply waits. What was approved is
        the draft's own action, a module's own included, and its declared
        visibility. A run that names a private send never sends a public one.
        A module's own flow action stays its own network action.
        """
        named = _network_action_for(self._registries, flow_action)
        if named is None or flow_action not in _NETWORK_ACTION:
            return named
        action = str(getattr(draft, "action", "") or "")
        visibility = action_visibility(self._registries, action)
        if visibility is None or (
            flow_action == "flows.send_private" and visibility != "private"
        ):
            return None
        return action

    async def _publish_approved(self, ctx: Context, interaction_id: InteractionId) -> EffectResult:
        """Send the reply that an approved request now permits. One send.

        The waiting run's own flow is loaded, and its approval mode and policy
        are used. A flow that is gone, not active or has changed its policy
        since the run waited refuses the run instead of sending: the stricter
        answer. The run names the exact request it waits for, and only that
        request may release it.
        """
        # Before the approval is claimed: a suspension leaves it as it is.
        await self._require_active(ctx)
        runs = await self._store.runs_for_interaction(ctx, interaction_id)
        waiting = next(
            (run for run in runs if run.status is FlowRunStatus.WAITING_FOR_APPROVAL), None,
        )
        if waiting is None or waiting.draft_id is None:
            raise PolicyRefused(
                "Nothing is waiting for approval. لا شيء ينتظر الاعتماد.", policy_id="approval",
            )
        try:
            interaction = await self._hung(ctx, waiting)
            self._refuse_closed(await self._closed_person(ctx, interaction))
            state = await self._waiting(ctx, waiting)
            # Before anything is asked or claimed: quiet hours, caps and stops
            # are asked when the time has come.
            await self._wait_for_time(ctx, waiting, state.request_id)
            flow = await self._waiting_flow(ctx, waiting, state)
            draft = await self._conversations.get_draft(ctx, waiting.draft_id)
            version = (await self._conversations.versions(ctx, waiting.draft_id))[-1]
            network_action = self._waiting_action(str(waiting.action_id), draft)
            if network_action is None:
                raise PolicyRefused(
                    "This flow action is not sent from here. هذا الإجراء لا يُرسل من هنا.",
                    policy_id="flows.action",
                )
            record = await self._record(
                ctx, interaction, draft, version, flow, network_action,
                flow_action=str(waiting.action_id), person_id=waiting.person_id,
            )
            record = replace(record, asked_by=state.asked_by)
            # A post edited since it was submitted is not asked about again by
            # itself: its writer submits it.
            if (
                isinstance(interaction, NewPost) and state.request_id is not None
                and await self._latest_request(ctx, record) is None
            ):
                raise PolicyRefused(_POST_EDITED, policy_id="flows.edited")
            waiting, state = await self._adopt_request(ctx, record, waiting, state)
            if await self._moderation_rules_moved(ctx, state.request_id):
                # A moderation rule was added or changed after the person's yes.
                # That yes covered the old rules, so the same words are asked again.
                await self._reask_for_new_moderation(ctx, record, waiting, state)
                raise PolicyRefused(
                    "The moderation rules changed after the approval; a person is asked again. "
                    "تغيّرت قواعد المراجعة بعد الاعتماد، فيُسأل شخص مرة أخرى.",
                    policy_id="approval.replaced",
                )
            _run_id, result = await self._execute(ctx, record, waiting=waiting)
            return result
        except PolicyRefused as exc:
            if exc.policy_id not in _KEEP_WAITING:
                await self._end_waiting(
                    ctx, waiting, FlowRunStatus.REFUSED, reason=_refusal_reason(exc),
                )
            raise

    async def _hung(self, ctx, run):
        """What a waiting run's send hangs on: its message, or a new post's draft."""
        if run.action_id != "flows.publish":
            return await self._conversations.get_interaction(ctx, run.interaction_id)
        draft = await self._conversations.get_draft(ctx, run.draft_id)
        return NewPost(draft.id, draft.account_id)

    async def _ask_a_person(self, ctx, record: SendRecord, waiting, decision) -> bool:
        """Replace a request that was approved with no vote by one that needs a person.

        Only where a person's yes changes the answer, as under crisis watch. A
        setting that now asks a person does not come here: the old approval has
        lapsed, and ``_end_if_lapsed`` refuses the run first. The cards are
        marked unsent first, so a stop on the way still ends with cards going out.
        """
        if self._governor is None or decision.step not in (
            CheckStep.NETWORK_FLOOR, CheckStep.CIRCUIT, CheckStep.QUOTA, CheckStep.SUBJECT,
            CheckStep.MODERATION, CheckStep.APPROVAL,
        ):
            return False
        state = await self._waiting(ctx, waiting)
        if state.request_id is None or not await self._governor._unvoted(ctx, state.request_id):
            return False
        await flow_sql.cards_unsent(self._store, ctx, waiting.id)
        request_id = await self._governor._ask_a_person(
            ctx, state.request_id, record.proposed(), record.draft.id, record.version.number,
            record.approval_policy_id,
        )
        if request_id is None:
            return False
        await self._store.set_waiting_request(
            ctx, waiting.id, request_id, record.approval_policy_id,
        )
        return True

    async def _moderation_rules_moved(self, ctx: Context, request_id) -> bool:
        """Whether outgoing moderation rules changed after the approval's yes.

        A read that could not happen keeps the work waiting and retries; it
        never reads as "unchanged". A stand-in governor cannot prove a change
        and answers False.
        """
        governor = self._governor
        if governor is None or request_id is None:
            return False
        try:
            return await governor._moderation_basis_changed(ctx, request_id)
        except CouldNotTell:
            raise
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the moderation rules") from exc
            return True

    async def _reask_for_new_moderation(self, ctx: Context, record: SendRecord, waiting, state) -> None:
        """Supersede the stale approval and put a fresh card for the same words."""
        await flow_sql.cards_unsent(self._store, ctx, waiting.id)
        request_id = await self._governor._reask_after_rule_change(
            ctx, state.request_id, record.proposed(), record.draft.id,
            record.version.number, record.approval_policy_id,
        )
        if request_id is None:
            # Already claimed or closed: do not open a duplicate. The hand-off
            # guard or recovery settles the send that may be under way.
            raise PolicyRefused(
                "The approval no longer permits this send. الاعتماد لم يعد يسمح بهذا الإرسال.",
                policy_id="governor.permit",
            )
        await self._store.set_waiting_request(
            ctx, waiting.id, request_id, record.approval_policy_id,
        )

    async def _latest_request(self, ctx, record: SendRecord):
        """The newest request for this exact binding, whatever its status."""
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_one(
                "select id, status, policy_id from kazsocial_latest_request(%s, %s, %s, %s, %s)",
                (
                    record.interaction.id, record.draft.id, record.version.number,
                    record.network_action, record.interaction.account_id,
                ),
            )

        return await database.transaction(ctx, work)

    async def _adopt_request(self, ctx, record: SendRecord, waiting, state: Waiting):
        """The request this waiting run waits for, stored on the run.

        The run keeps the request it already names when that request is still
        pending or approved. It adopts the newest one when it lost the id, and
        opens a replacement only when the newest is superseded. A closed
        request is not replaced: its completion settles the run.
        """
        if state.request_id is not None:
            current = await self._request_state(ctx, state.request_id)
            if current in ("pending", "approved"):
                return waiting, state
            if current is not None and current != "superseded":
                raise PolicyRefused(
                    "The approval is closed. الاعتماد مغلق.", policy_id="approval.closed",
                )
        latest = await self._latest_request(ctx, record)
        policy = record.approval_policy_id
        if latest is not None and str(latest["status"]) in ("pending", "approved") and (
            policy is None
            or (latest["policy_id"] is not None and str(latest["policy_id"]) == str(policy))
        ) and not (
            # An approval that ran out is not waited for: it never permits.
            str(latest["status"]) == "approved" and await self._ran_out(ctx, latest["id"])
        ):
            request_id = latest["id"]
            await self._store.set_waiting_request(
                ctx, waiting.id, request_id, policy,
            )
            return waiting, replace(state, request_id=request_id, policy_id=policy)
        return await self._open_waiting_request(ctx, record, waiting)

    async def _open_waiting_request(self, ctx, record: SendRecord, waiting):
        """Name the exact request a waiting run waits for, when it has none yet."""
        if self._approvals is None:
            raise PolicyRefused(
                "A person must approve this first. يجب أن يعتمد شخص هذا أولا.",
                policy_id="approval",
            )
        request_id = await self._approvals.open_request(
            ctx, record.interaction, record.draft, record.version, record.proposed(),
            policy_id=record.approval_policy_id,
        )
        await self._store.set_waiting_request(
            ctx, waiting.id, request_id, record.approval_policy_id,
        )
        return waiting, Waiting(request_id=request_id, policy_id=record.approval_policy_id)

    async def _runs_for_interaction(self, ctx, interaction_id):
        """Runs already stored for this interaction. Intake does not start another."""
        return await self._store.runs_for_interaction(ctx, interaction_id)

    async def _next_resume_at(self, ctx: Context) -> datetime | None:
        """When the earliest stored completion, card retry or approval expiry is due.

        Each store is asked through its owner: the card retry through this
        module's store, the approval completion through the events function,
        and the pending approval's expiry through the governor's function.
        None when nothing stored is waiting.
        """
        moments = [
            await self._store.next_card_attempt_at(ctx),
            await flow_sql.next_reconciliation_at(self._store, ctx),
        ]
        database = flow_sql._db(self._store)

        async def read(session):
            return (
                await session.fetch_value(
                    "select kazsocial_next_approval_completion_at(%s)", (ctx.tenant_id,),
                ),
                await session.fetch_value(
                    "select kazsocial_next_approval_expiry(%s)", (ctx.tenant_id,),
                ),
            )

        moments.extend(await database.transaction(ctx, read))
        cleanup = getattr(self._approvals, "next_card_cleanup_at", None)
        if cleanup is not None:
            moments.append(await cleanup(ctx))
        return min((moment for moment in moments if moment is not None), default=None)

    async def _resume_completed(self, ctx: Context) -> int:
        """Resume each approval that left pending. One event is one outcome.

        Approved sends the waiting run once. Rejected, expired, cancelled and
        changes-requested refuse that run and do not send. Superseded and
        escalated do not send, and the run stays for a replacement approval.
        A second worker finds the event leased or the run already settled.

        The same worker first drains the cards that a crash left unsent. The
        waiting run is the durable record: it names its request and whether
        its cards were sent, and each card's journal key is the request and the
        link, so a card sent before the crash is not sent again.

        Different accounts do not wait for each other. One account's cards and
        completions run one at a time, oldest first, and at most as many
        accounts at once as the database pool serves. Each has its own
        deadline, and the failure of one cancels no other: it is raised when
        the others are done. While one is under way, newly due work of other
        accounts is picked up.
        """
        if not await self._active(ctx):
            return 0
        database = flow_sql._db(self._store)
        limit = getattr(database, "pool_limit", None)
        limit = max(1, limit - 1) if isinstance(limit, int) and limit > 0 else _AT_ONCE

        running: dict[asyncio.Task, str] = {}
        #: Accounts this call starts nothing more for, and what it already ran.
        halted: set[str] = set()
        ran: set = set()
        failures: list[BaseException] = []
        done = 0
        stopped = False
        clear = getattr(self._approvals, "clear_cards", None)

        if clear is not None:
            # Beside the sends and under no account: a slow chat app holds none.
            running[asyncio.create_task(self._clear_cards(ctx, clear))] = _CLEANUP

        async def look() -> None:
            await self.advance_approvals(ctx)
            await self._record_due_executions(ctx, database)
            cards: dict[str, list] = {}
            for waiting in await self._store.waiting_runs_without_cards(ctx, now=_now()):
                if waiting.id not in ran:
                    cards.setdefault(str(waiting.account_id), []).append(waiting)
            for account, waiting in cards.items():
                if _sending(running) < limit and account not in halted | set(running.values()):
                    ran.update(item.id for item in waiting)
                    running[asyncio.create_task(self._cards_of(ctx, waiting))] = account
            for event_id, account in await flow_sql.due_completions(self._store, ctx):
                if _sending(running) >= limit:
                    return
                account = account or str(event_id)
                if event_id in ran or account in halted | set(running.values()):
                    continue
                ran.add(event_id)
                running[asyncio.create_task(
                    self._complete(ctx, database, event_id))] = account

        look_again = True
        try:
            while True:
                if look_again and not stopped:
                    try:
                        await asyncio.wait_for(look(), self.item_deadline_s)
                    except Exception as exc:  # what is under way is not cut off
                        failures.append(exc)
                        stopped = True
                if not running:
                    break
                finished, _ = await asyncio.wait(
                    running, timeout=_LOOK_AGAIN_S, return_when=asyncio.FIRST_COMPLETED,
                )
                # The end of the card clean-up frees no place, so it is no reason to look.
                look_again = not finished or any(
                    running[task] != _CLEANUP for task in finished
                )
                for task in finished:
                    account = running.pop(task)
                    try:
                        done += int(await task)
                    except TimeoutError:
                        halted.add(account)
                        logger.warning("An approved send ran past its deadline.")
                    except KillSwitchEngaged as exc:
                        halted.add(account)
                        failures.append(exc)
                        stopped = stopped or exc.scope in _EVERYTHING
                    except Exception as exc:
                        halted.add(account)
                        failures.append(exc)
        except asyncio.CancelledError:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
            raise
        if failures:
            # A switch over everything says more than one account's fault.
            raise next(
                (exc for exc in failures
                 if isinstance(exc, KillSwitchEngaged) and exc.scope in _EVERYTHING),
                failures[0],
            )
        return done

    async def _clear_cards(self, ctx, clear) -> int:
        """Cards whose words are gone. It sends nothing, so it counts as nothing done."""
        try:
            await asyncio.wait_for(clear(ctx), self.item_deadline_s)
        except Exception as exc:
            logger.warning(
                "Staff cards with removed words were not replaced: %s. They are kept "
                "and tried again.", type(exc).__name__,
            )
        return 0

    async def _complete(self, ctx, database, event_id) -> int:
        """Lease and handle one due completion, within its deadline. 1 when handled."""
        return await asyncio.wait_for(
            self._complete_leased(ctx, database, event_id), self.item_deadline_s,
        )

    async def _complete_leased(self, ctx, database, event_id) -> int:
        event = await self._lease_completion(ctx, database, event_id)
        if event is None:
            return 0
        try:
            if event.get("exhausted"):
                await self._fail_completion(ctx, database, event)
                return 1
            if await self._apply_completion(ctx, event):
                await self._dispatch_completion(ctx, database, event["id"])
                return 1
        except Exception as exc:
            if not could_not_tell(exc):
                raise
            if isinstance(exc, NotYet):
                # Expected: a platform said when. Nothing is wrong or lost.
                logger.info("An approved send waits and is tried again when it may go.")
            else:
                logger.warning(
                    "An approval completion could not be read (%s). The reply stays "
                    "approved and is tried again. If this repeats, check the database.",
                    type(exc).__name__,
                )
            await self._defer_completion(
                ctx, database, event["id"], getattr(exc, "not_before", None),
            )
        return 0

    async def _defer_completion(self, ctx, database, event_id, not_before=None) -> None:
        """The approved reply stays approved and waits. The attempt is not counted."""

        async def work(session):
            if not_before is None:
                await session.execute("select kazsocial_defer_approval_completion(%s)", (event_id,))
            else:
                await session.execute(
                    "select kazsocial_defer_approval_completion_until(%s, %s)",
                    (event_id, not_before),
                )

        await database.transaction(ctx, work)

    async def _record_due_executions(self, ctx, database) -> None:
        """Record each done send whose approval does not say so yet. A fault waits."""

        async def work(session):
            await session.fetch_value(
                "select kazsocial_record_due_executions(%s)", (ctx.tenant_id,),
            )

        try:
            await database.transaction(ctx, work)
        except Exception as exc:
            logger.warning(
                "Executions were not recorded (%s). Sent replies may show their approval "
                "as not sent until a later pass records them.", type(exc).__name__,
            )

    async def _cards_of(self, ctx: Context, waiting_runs) -> int:
        """One account's unsent cards, oldest first. Counts as no completion."""
        for waiting in waiting_runs:
            try:
                await asyncio.wait_for(self._drain_card(ctx, waiting), self.item_deadline_s)
            except Exception as exc:
                logger.warning(
                    "A waiting run's cards were not drained: %s", type(exc).__name__,
                )
        return 0

    async def _drain_cards(self, ctx: Context) -> int:
        """Send the cards of every waiting run that has not sent them all.

        A lasting refusal ends its run as refused. A passing fault, such as a
        transport or database error, is retried with a bounded, increasing
        delay; when it persists the run gets a recorded end state. The reason
        is logged without any message text or secret.
        """
        done = 0
        for waiting in await self._store.waiting_runs_without_cards(ctx, now=_now()):
            try:
                if await self._drain_card(ctx, waiting):
                    done += 1
            except Exception as exc:
                logger.warning(
                    "A waiting run's cards were not drained: %s", type(exc).__name__,
                )
        return done

    async def _drain_card(self, ctx, waiting) -> bool:
        """One waiting run's cards. True when they were sent.

        A fault is stored on the run with an increasing wait (up to an hour)
        and nothing sleeps here, so one failing run does not delay the others
        and a poll or webhook returns at once. The run ends only when its
        approval request expires or is closed.
        """
        if await self._request_closed(ctx, waiting):
            # Expired with its cards never sent: nobody was asked, so staff hear it.
            state = await self._waiting(ctx, waiting)
            expired = str(await self._request_state(ctx, state.request_id)) == "expired"
            await self._end_waiting(
                ctx, waiting, FlowRunStatus.REFUSED,
                reason=_reason(
                    "The approval request expired before anyone was sent it. "
                    "انتهت مهلة طلب الاعتماد قبل أن يصل إلى أحد.",
                ) if expired else None,
            )
            return False
        try:
            await self._send_waiting_cards(ctx, waiting)
            return True
        except PolicyRefused as exc:
            if exc.policy_id in _KEEP_WAITING:
                await self._card_held(ctx, waiting, exc)
                return False
            if exc.policy_id == _DESK_CLOSED:
                await self._card_fault(ctx, waiting, exc)
                return False
            logger.warning("A waiting run is refused: %s", exc.policy_id)
            await self._end_waiting(
                ctx, waiting, FlowRunStatus.REFUSED, reason=_refusal_reason(exc),
            )
            return False
        except KillSwitchEngaged as exc:
            logger.warning("A card waits for the stop switch to clear: %s", exc.scope)
            await self._card_held(ctx, waiting, exc)
            return False
        except Exception as exc:
            await self._card_fault(ctx, waiting, exc)
            return False

    async def _request_closed(self, ctx, waiting) -> bool:
        """True when the request this run waits for was rejected, expired or cancelled."""
        state = await self._waiting(ctx, waiting)
        if state.request_id is None:
            return False
        status = await self._request_state(ctx, state.request_id)
        return status is not None and str(status) in _CLOSED_REQUESTS

    async def _card_fault(self, ctx, waiting, exc: Exception) -> None:
        """Store the fault and the next attempt; a fault in recording it is logged."""
        state = await self._waiting(ctx, waiting)
        attempts = state.card_attempts + 1
        delay = _card_retry_delay(attempts)
        logger.warning(
            "A card fault waits for attempt %d in %d s: %s",
            attempts, delay, type(exc).__name__,
        )
        try:
            await self._store.record_card_fault(
                ctx, waiting.id, attempts=attempts,
                next_attempt_at=_now() + timedelta(seconds=delay),
                error=type(exc).__name__,
            )
        except Exception as record_exc:
            logger.warning(
                "The card fault could not be recorded: %s", type(record_exc).__name__,
            )

    async def _card_held(self, ctx, waiting, exc: Exception) -> None:
        """A card that may not go yet gets its own next time, a fixed wait on.

        It is not a fault, so no attempt is counted. Left due at once, it would
        be read ahead of the cards behind it every time.
        """
        try:
            state = await self._waiting(ctx, waiting)
            await self._store.record_card_fault(
                ctx, waiting.id, attempts=state.card_attempts,
                next_attempt_at=_now() + timedelta(seconds=_CARD_HELD_S),
                error=type(exc).__name__,
            )
        except Exception as record_exc:
            logger.warning(
                "The card's next time could not be recorded: %s", type(record_exc).__name__,
            )

    async def _send_waiting_cards(self, ctx, waiting) -> None:
        if waiting.draft_id is None or (
            waiting.interaction_id is None and waiting.action_id != "flows.publish"
        ):
            await self._end_waiting(ctx, waiting, FlowRunStatus.FAILED, reason=_NOT_SENDABLE)
            return
        interaction = await self._hung(ctx, waiting)
        draft = await self._conversations.get_draft(ctx, waiting.draft_id)
        versions = await self._conversations.versions(ctx, waiting.draft_id)
        if not versions:
            await self._end_waiting(ctx, waiting, FlowRunStatus.FAILED, reason=_NOT_SENDABLE)
            return
        version = versions[-1]
        state = await self._waiting(ctx, waiting)
        flow = await self._waiting_flow(ctx, waiting, state)
        network_action = self._waiting_action(str(waiting.action_id), draft)
        if network_action is None:
            await self._end_waiting(ctx, waiting, FlowRunStatus.REFUSED, reason=_NOT_SENDABLE)
            return
        record = await self._record(
            ctx, interaction, draft, version, flow, network_action,
            flow_action=str(waiting.action_id), person_id=waiting.person_id,
        )
        await self._resend_cards(ctx, record, waiting, state)

    async def _cards_changed(self, ctx: Context) -> None:
        """A reviewer linked: every waiting run asks its eligible reviewers again.

        The journal key is the request and the link, so a card already sent is
        not sent twice; only a reviewer who was not asked yet receives one.
        """
        await flow_sql.clear_cards_mark(self._store, ctx)

    async def _run_already_settled(self, ctx, interaction_id, payload) -> bool:
        """True when the run this event names is already settled, so nothing is lost."""
        draft_id = payload.get("draft_id")
        for run in await self._store.runs_for_interaction(ctx, interaction_id):
            if run.status is FlowRunStatus.WAITING_FOR_APPROVAL:
                continue
            if draft_id and str(run.draft_id) != str(draft_id):
                continue
            return True
        return False

    async def _fail_completion(self, ctx, database, event) -> None:
        """The last retry: end the waiting run, release its slot, fail the event."""
        payload = _event_payload(event["payload"])
        subject = payload.get("subject_id")
        if subject is not None:
            interaction_id = InteractionId(UUID(str(subject)))
            run = await self._waiting_run(ctx, interaction_id, payload)
            if run is not None:
                await self._end_waiting(
                    ctx, run, FlowRunStatus.FAILED,
                    reason=_GAVE_UP if str(payload.get("status")) == "approved" else None,
                )

        async def work(session):
            await session.execute(
                "select kazsocial_fail_approval_completion(%s, %s)",
                (event["id"], "no waiting run for the approval"),
            )

        await database.transaction(ctx, work)

    async def _lease_completion(self, ctx, database, event_id):
        """This pending completion, leased so a second worker skips it, or None."""

        async def work(session):
            return await session.fetch_one(
                "select id, aggregate_id, payload, attempts, exhausted "
                "from kazsocial_lease_completion_of(%s, %s)",
                (ctx.tenant_id, event_id),
            )

        return await database.transaction(ctx, work)

    async def _dispatch_completion(self, ctx, database, event_id) -> None:
        async def work(session):
            await session.execute(
                "select kazsocial_dispatch_approval_completion(%s)", (event_id,),
            )

        await database.transaction(ctx, work)

    async def _apply_completion(self, ctx, event) -> bool:
        """Handle one leased completion. False keeps it pending for a bounded retry.

        An approved completion with no waiting run is not consumed: the run may
        be stored a moment later. The lease counts attempts and records a
        failure after the last one, so nothing is dropped silently. A closed
        request is consumed even when there is no run: nothing will send.
        """
        payload = _event_payload(event["payload"])
        status = str(payload.get("status") or "")
        subject = payload.get("subject_id")
        if subject is None:
            return False
        if payload.get("action") == "conversations.delete":
            # A deletion has no waiting run: the request is its own record.
            if status == "approved":
                return await self._delete_approved(ctx, subject, payload.get("requested_by"))
            return True
        interaction_id = InteractionId(UUID(str(subject)))
        if status == "approved":
            return await self._resume_approved(ctx, interaction_id, payload, event["aggregate_id"])
        if status in _CLOSED:
            await self._refuse_waiting(ctx, interaction_id, payload)
        return True

    async def _ran_out(self, ctx, request_id) -> bool:
        return await self._sql_true(ctx, "select kazsocial_approval_expired(%s)", (request_id,))

    async def _approval_lapsed(self, ctx, request_id) -> bool:
        return await self._sql_true(ctx, "select kazsocial_approval_lapsed(%s)", (request_id,))

    async def _close_lapsed(self, ctx, request_id) -> None:
        database = flow_sql._db(self._store)

        async def work(session):
            await session.execute("select kazsocial_close_lapsed_approval(%s)", (request_id,))

        await database.transaction(ctx, work)

    async def _end_if_lapsed(self, ctx, run, request_id) -> bool:
        """End a waiting run whose approval no longer counts, and say why.

        A run whose send may have left is not ended here: the journal settles it.
        """
        if run is None or not await self._approval_lapsed(ctx, request_id):
            return False
        state = await self._waiting(ctx, run)
        if str(state.request_id) != str(request_id):
            return False
        held = None if run.answer_id is None else await flow_sql.held_effect(
            self._store, ctx, run.answer_id,
        )
        if held is not None and held[1] not in ("refused", "failed", "reconciled_absent"):
            return False
        await self._end_waiting(ctx, run, FlowRunStatus.REFUSED, reason=_reason(_APPROVER_LEFT))
        await self._close_lapsed(ctx, request_id)
        return True

    async def _resume_approved(self, ctx, interaction_id, payload, request_id) -> bool:
        waiting = await self._waiting_run(ctx, interaction_id, payload)
        if await self._end_if_lapsed(ctx, waiting, request_id):
            return True
        if waiting is not None:
            named = (await self._waiting(ctx, waiting)).request_id
            if (
                named is not None and str(named) != str(request_id)
                and await self._request_state(ctx, request_id) == "superseded"
            ):
                return True  # the run waits for the replacement, which has its own event
        try:
            result = await self._publish_approved(ctx, interaction_id)
        except PolicyRefused as exc:
            if exc.policy_id == "approval.replaced":
                return True
            if exc.policy_id in _APPROVAL_RETRY and not await self._request_claimed(
                ctx, request_id,
            ):
                return False
            return await self._recover_approved(ctx, interaction_id, payload, request_id)
        if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
            return False
        return True

    async def _recover_approved(self, ctx, interaction_id, payload, request_id) -> bool:
        """The approval was claimed, or it no longer permits a send.

        A journal row settles the run and does not send again. It is looked up
        by the claimed decision's own draft version, never the latest one: a
        version written after the send must not hide it. A missing journal row
        after the claim is sent once, through the governor. A superseded or
        inconsistent claim gets a recorded end state instead of waiting for
        ever. The claimed decision's request must be the run's own request,
        under the run's policy.
        """
        run = await self._waiting_run(ctx, interaction_id, payload)
        if run is None or run.draft_id is None:
            return await self._run_already_settled(ctx, interaction_id, payload)
        state = await self._waiting(ctx, run)
        draft = await self._conversations.get_draft(ctx, run.draft_id)
        network_action = self._waiting_action(str(run.action_id), draft)
        if network_action is None:
            await self._end_waiting(ctx, run, FlowRunStatus.REFUSED, reason=_NOT_SENDABLE)
            return True
        if self._governor is None:
            return False
        decision_id = await self._latest_allow(ctx, request_id)
        if decision_id is None:
            return False
        try:
            decision = await self._governor._decisions.get(ctx, decision_id)
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the claimed decision") from exc
            return False
        if (
            state.request_id is None or decision.approval_request_id is None
            or str(decision.approval_request_id) != str(state.request_id)
        ):
            await self._end_waiting(
                ctx, run, FlowRunStatus.REFUSED, reason=_NOT_THIS_APPROVAL,
            )
            return True
        if state.policy_id is not None:
            stored_policy = await self._request_policy(ctx, state.request_id)
            if stored_policy is None or str(stored_policy) != str(state.policy_id):
                await self._end_waiting(
                    ctx, run, FlowRunStatus.REFUSED, reason=_NOT_THIS_APPROVAL,
                )
                return True
        try:
            flow = await self._waiting_flow(ctx, run, state)
        except PolicyRefused:
            return True
        if (
            decision.draft_id != run.draft_id or decision.draft_version is None
            or not decision.content_digest
        ):
            await self._end_waiting(ctx, run, FlowRunStatus.FAILED, reason=_NO_APPROVED_TEXT)
            return True
        versions = await self._conversations.versions(ctx, run.draft_id)
        version = next(
            (item for item in versions if item.number == decision.draft_version), None,
        )
        key = await self._send_key(
            ctx, network_action, interaction_id, run.draft_id, decision.draft_version,
            getattr(version, "source_revision", None), decision.content_digest,
        )
        effect = await self._effect_status(ctx, key)
        if effect is not None:
            return await self._settle_recorded(ctx, run, effect, request_id)
        if version is None or content_digest(version.text) != decision.content_digest:
            await self._end_waiting(
                ctx, run, FlowRunStatus.REFUSED, reason=flow_sql.WITHDRAWN,
            )
            return True
        if not await self._request_claimed(ctx, request_id):
            await self._end_if_lapsed(ctx, run, request_id)
            return True
        if await self._ran_out(ctx, request_id):
            await self._end_waiting(
                ctx, run, FlowRunStatus.REFUSED, reason=_reason(_EXPIRED_WHILE_WAITING),
            )
            return True
        interaction = await self._hung(ctx, run)
        try:
            record = await self._record(
                ctx, interaction, draft, version, flow, network_action,
                flow_action=str(run.action_id), person_id=run.person_id,
                expected=(decision.draft_version, decision.content_digest),
            )
        except PolicyRefused as exc:
            await self._end_waiting(
                ctx, run, FlowRunStatus.REFUSED,
                reason=(
                    flow_sql.WITHDRAWN if exc.policy_id == "approval.superseded"
                    else _refusal_reason(exc)
                ),
            )
            return True
        record = replace(record, asked_by=state.asked_by)
        try:
            _run_id, result = await self._execute(
                ctx, record, waiting=run, claimed_decision=decision,
            )
            if result.detail in (STALE_EFFECT, IN_FLIGHT_EFFECT):
                return False  # it may still land: the completion stays pending
        except PolicyRefused:
            return True
        except ConfigError as exc:
            if could_not_tell(exc):
                raise
            await self._end_waiting(
                ctx, run, FlowRunStatus.REFUSED, reason=_reason(exc.safe_message),
            )
            return True
        return True

    async def _end_waiting(self, ctx, run, status: FlowRunStatus, *, reason=None) -> None:
        """Record the end of a waiting run that will not send, and release its slot.

        A run whose send was journalled is not ended against that journal: a
        send in flight stays waiting until it is settled or reconciled, and a
        done or unknown one ends as that.
        """
        held = None if run.answer_id is None else await flow_sql.held_effect(
            self._store, ctx, run.answer_id,
        )
        if held is not None:
            _effect_id, state = held
            if state in ("pending", "running"):
                return
            if state in ("done", "reconciled_done"):
                status = FlowRunStatus.DONE
            elif state == "unknown":
                status = FlowRunStatus.UNKNOWN
        try:
            await self._finish_waiting(ctx, run, run.decision_id, status, reason)
        except ConfigError as exc:
            if could_not_tell(exc):
                raise
            return
        if run.answer_id is None or run.account_id is None:
            return
        post_key = await self._answer_key(ctx, run.answer_id)
        if post_key:
            await self._store.release_answer(
                ctx, run.account_id, post_key, waiting_run_id=run.id,
            )

    async def _finish_waiting(self, ctx, run, decision_id, status, reason) -> None:
        """Settle a waiting run. A refused or failed one tells staff why, atomically.

        A run whose source was erased was told in the erasing transaction
        (flows 0009), so it is not told again.
        """
        if (
            reason is not None and status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED)
            and not await self._source_erased(ctx, run.draft_id)
        ):
            await flow_sql.finish_waiting(
                self._store, ctx, run.id, decision_id, status, reason=reason,
            )
        else:
            await self._store.finish_waiting(ctx, run.id, decision_id, status)

    async def _source_erased(self, ctx, draft_id) -> bool:
        """True when the draft's text was emptied. A draft that cannot be read is not."""
        if draft_id is None:
            return False
        try:
            versions = await self._conversations.versions(ctx, draft_id)
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the draft") from exc
            return False
        return bool(versions) and versions[-1].text == ""

    async def _refuse_waiting(self, ctx, interaction_id, payload) -> None:
        run = await self._waiting_run(ctx, interaction_id, payload)
        if run is None:
            return
        # A member who submitted it is told how the request ended.
        reason = None
        if (await self._waiting(ctx, run)).asked_by is not None:
            reason = _reason(_NOT_APPROVED)
        await self._end_waiting(ctx, run, FlowRunStatus.REFUSED, reason=reason)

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

    async def _waiting_flow(self, ctx, waiting, state: Waiting):
        """The waiting run's own flow, checked against what it waited under.

        A flow that is gone, not active, or that changed its policy since the
        run waited refuses the run. That is the stricter answer: an approval
        under the old policy must not release it. A run that never had a flow
        (the governor's public approval setting asked) keeps what it stored.
        """
        flow = None
        if waiting.flow_id is not None:
            flow = await self._store.get_flow(ctx, waiting.flow_id)
            if (
                flow is None or flow.status is not FlowStatus.ACTIVE
                or flow.approval_policy_id != state.policy_id
            ):
                stale = PolicyRefused(
                    "The flow that asked for this approval changed. "
                    "تغيّر التدفق الذي طلب الاعتماد.",
                    policy_id="approval.stale",
                )
                await self._end_waiting(
                    ctx, waiting, FlowRunStatus.REFUSED, reason=_refusal_reason(stale),
                )
                raise stale
        elif state.policy_id is not None:
            gone = PolicyRefused(
                "The flow that asked for this approval is gone. "
                "ذهب التدفق الذي طلب الاعتماد.",
                policy_id="approval.stale",
            )
            await self._end_waiting(
                ctx, waiting, FlowRunStatus.REFUSED, reason=_refusal_reason(gone),
            )
            raise gone
        return flow

    async def _settle_waiting_from_result(self, ctx, run, decision, result) -> None:
        """Settle a waiting run from an outcome another delivery already stored."""
        status = _settled_status(result)
        try:
            await self._finish_waiting(
                ctx, run, decision.id, status, _reason(result.detail),
            )
        except ConfigError as exc:
            if could_not_tell(exc):
                raise
            return
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED):
            if run.answer_id is not None and run.account_id is not None:
                post_key = await self._answer_key(ctx, run.answer_id)
                if post_key:
                    await self._store.release_answer(
                        ctx, run.account_id, post_key, waiting_run_id=run.id,
                    )
        elif (
            status is FlowRunStatus.DONE and self._approvals is not None
            and decision.approval_request_id is not None
        ):
            await self._record_execution(ctx, decision.approval_request_id)
        if status is not FlowRunStatus.UNKNOWN and run.interaction_id is not None:
            await self._release_inbound(ctx, run.interaction_id)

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
            await self._finish_waiting(
                ctx, run, run.decision_id, status, _ALREADY_REFUSED,
            )
        except ConfigError as exc:
            if could_not_tell(exc):
                raise
            return True
        if status in (FlowRunStatus.REFUSED, FlowRunStatus.FAILED) and run.answer_id is not None:
            post_key = await self._answer_key(ctx, run.answer_id)
            if post_key and run.account_id is not None:
                await self._store.release_answer(
                    ctx, run.account_id, post_key, waiting_run_id=run.id,
                )
        elif status is FlowRunStatus.DONE and self._approvals is not None:
            await self._record_execution(ctx, request_id)
        return True

    async def _record_execution(self, ctx, request_id) -> None:
        """Note that the approved send happened. A fault here is not a failed send.

        The message already left, so the run, the publication and the private
        text are settled whatever this write does.
        """
        try:
            await self._approvals.mark_sent(ctx, request_id)
        except Exception as exc:
            logger.warning(
                "An execution was not recorded (%s). The message was sent; approval "
                "request %s still shows it as not sent. The worker records it on a later "
                "pass. If it stays so, compare the request with the effect journal.",
                type(exc).__name__, request_id,
            )

    async def _effect_status(self, ctx, key: str):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_effect_status(%s, %s)", (ctx.tenant_id, key),
            )

        return await database.transaction(ctx, work)

    async def _request_claimed(self, ctx, request_id) -> bool:
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_approval_is_claimed(%s)", (request_id,),
            )

        return await database.transaction(ctx, work) is True

    async def _waiting(self, ctx, run) -> Waiting:
        """What a waiting run names beyond its FlowRun row."""
        row = await flow_sql.waiting_state(self._store, ctx, run.id)
        if row is None:
            return Waiting()
        return Waiting(
            row["approval_request_id"], row["approval_policy_id"], row["cards_sent_at"],
            int(row["card_attempts"] or 0), row["card_next_attempt_at"], row["asked_by"],
        )

    async def _request_state(self, ctx, request_id):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value("select kazsocial_request_state(%s)", (request_id,))

        return await database.transaction(ctx, work)

    async def _request_policy(self, ctx, request_id):
        """The policy a stored request was opened under, from the governor's own function."""
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_request_policy(%s)", (request_id,),
            )

        return await database.transaction(ctx, work)

    async def _latest_allow(self, ctx, request_id):
        database = flow_sql._db(self._store)

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_latest_allow(%s)", (request_id,),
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

    async def _wait(self, ctx, record: SendRecord, decision):
        """Store the waiting run first, then open the request and send the cards.

        A card cannot be answered before its run exists. The run is the durable
        record of the cards still to send: it names the exact request it waits
        for and carries ``cards_sent_at``, which the worker drains. A retry
        after a crash at any step finds the run and repeats only the durable
        work: the request under its binding key and the cards under the
        request-and-link key. The desk's journal skips a card already sent.
        """
        if self._approvals is None:
            raise PolicyRefused(
                "A person must approve this first. يجب أن يعتمد شخص هذا أولا.", policy_id="approval",
            )
        runs = await self._store.runs_for_interaction(ctx, record.interaction.id)
        waiting = next(
            (run for run in runs if run.status is FlowRunStatus.WAITING_FOR_APPROVAL), None,
        )
        if waiting is not None:
            if (
                getattr(record.interaction, "revision", 0)
                and waiting.draft_id is not None and waiting.draft_id != record.draft.id
                and (
                    await self._conversations.get_draft(ctx, waiting.draft_id)
                ).state is DraftState.DISCARDED
            ):
                # It waits for the words before the edit, and its send is not
                # over. These words are asked about when it is.
                raise CouldNotTell("whether the reply to the earlier words is over")
            await self._resend_cards(ctx, record, waiting, await self._waiting(ctx, waiting))
            return waiting.id, ApprovalPending(waiting.id)
        run_id = FlowRunId(new_id())
        answer = FlowAnswer(
            id=new_id(), account_id=record.interaction.account_id,
            post_key=_delivery_key(record.interaction, record.account),
        )
        try:
            await self._store.start_reply(ctx, FlowRun(
                id=run_id, flow_id=None if record.flow is None else record.flow.id,
                action_id=record.flow_action, status=FlowRunStatus.WAITING_FOR_APPROVAL,
                ask_kind=AskKind.QUESTION, interaction_id=_answers(record.interaction),
                account_id=record.interaction.account_id, person_id=record.audience,
                draft_id=record.draft.id, decision_id=decision.id, answer_id=answer.id,
            ), answer, policy_id=record.approval_policy_id, asked_by=record.asked_by,
                **({} if record.send_at is None else {"send_at": record.send_at}))
        except Exception:
            slot = await flow_sql.slot_of(
                self._store, ctx, record.interaction.account_id, answer.post_key,
            )
            if slot is None or slot[1] is None:
                raise
            # Another attempt holds the slot: settle what it did, then try again.
            await self._met_another_attempt(
                ctx, record, EffectResult(Outcome.UNKNOWN, slot[1]),
            )
            raise CouldNotTell("whether another attempt holds this message")
        stored = await self._store.get_run(ctx, run_id)
        try:
            await self._resend_cards(ctx, record, stored, Waiting())
        except PolicyRefused as exc:
            if exc.policy_id == _DESK_CLOSED:
                await self._card_fault(ctx, stored, exc)
                return run_id, ApprovalPending(run_id)
            # No desk, no draft or no policy: the run is refused, not left silent.
            await self._end_waiting(
                ctx, stored, FlowRunStatus.REFUSED, reason=_refusal_reason(exc),
            )
            raise
        return run_id, ApprovalPending(run_id)

    async def _resend_cards(
        self, ctx, record: SendRecord, waiting, state: Waiting,
    ) -> None:
        """The run exists; finish the request and the cards it did not send yet.

        The request is reopened under the run's policy, which returns the same
        pending request or supersedes it and opens the named one. The run then
        names that request. Each card is journaled under the request and the
        link, so a card sent before a crash is not sent again.
        """
        if waiting.draft_id is None:
            raise PolicyRefused(
                "This waiting run names no draft. تشغيل الانتظار بلا مسودة.",
                policy_id="approval",
            )
        draft = await self._conversations.get_draft(ctx, waiting.draft_id)
        versions = await self._conversations.versions(ctx, waiting.draft_id)
        if not versions:
            raise PolicyRefused(
                "This waiting run has no live version. تشغيل الانتظار بلا نسخة حية.",
                policy_id="approval",
            )
        version = versions[-1]
        _waiting, state = await self._adopt_request(ctx, record, waiting, state)
        deliveries = await self._approvals.send_card(
            ctx, record.interaction, state.request_id, draft, version,
        )
        retryable: list[str] = []
        settled: list[str] = []
        for delivery in deliveries:
            if delivery.outcome is Outcome.UNKNOWN:
                logger.warning(
                    "The card for link %s under request %s is unknown and not resent: %s",
                    delivery.link_id, state.request_id, delivery.detail,
                )
            elif delivery.outcome is Outcome.REFUSED:
                if delivery.retryable:
                    retryable.append(delivery.detail)
                else:
                    settled.append(delivery.detail)
        if retryable:
            # A refusal that never reached the chat app: retried under the same
            # key with the stored, increasing delay, never on every pass.
            raise _CardRefused(retryable[0])
        # Every eligible reviewer's card is settled: done, unknown and never
        # resent, or refused by the chat app itself and never retried. Say so
        # on the run, so it is not drained for ever and an administrator reads
        # why when no reviewer could be asked.
        note = ""
        if settled:
            note = (
                "The chat app refused the card for "
                f"{len(settled)} reviewer(s): " + "; ".join(sorted(set(settled)))
            )
        await self._store.mark_cards_sent(ctx, waiting.id, note=note)
        await self._release_inbound(ctx, record.interaction.id)

    async def _deliver(
        self, ctx, record: SendRecord, permit, *, waiting_run_id=None, approval_request_id=None,
    ):
        """Claim, gate, dispatch and record one send. Returns what this call owns.

        ``owned`` is true only when this call claimed the answer slot and the
        journal row. Only the owner releases the slot.
        """
        _require_bound_permit(permit, record)
        interaction, draft, version = record.interaction, record.draft, record.version
        closed = await self._final_gate(ctx, record, approval_request_id)
        post_key = _delivery_key(interaction, record.account)
        if closed:
            return (
                new_id(), post_key, EffectResult(Outcome.REFUSED, new_id(), detail=closed),
                False, False,
            )
        try:
            adapter, method, role = self._prepare_dispatch(record)
        except (ConfigError, PolicyRefused, NotWired) as exc:
            return (
                new_id(), post_key, EffectResult(
                    Outcome.REFUSED, new_id(), detail=exc.safe_message,
                ), False, False,
            )
        try:
            target = await network_target(
                role, ctx, interaction, record.audience, self._conversations,
            )
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("whom to send to") from exc
            return (
                new_id(), post_key, EffectResult(
                    Outcome.REFUSED, new_id(), detail=exc.safe_message,
                ), False, False,
            )
        now = datetime.now(timezone.utc)
        publication_id = new_id()
        answer_id = new_id()
        intent = EffectIntent(
            kind=record.network_action, target=str(interaction.account_id),
            idempotency_key=record.effect_key(),
            request_digest=record.digest,
            summary="A reply through the effect journal.",
            workspace_id=record.account.workspace_id,
            network=str(record.account.network),
            interaction_id=_answers(interaction), draft_id=draft.id,
            draft_version=version.number,
        )
        owned = {"value": False}
        reached = {"value": False}
        unread = {"value": False}
        later: list[datetime] = []
        suspended = {"value": False}
        stopped: list[str] = []
        signed_out: list[CredentialsRefused | None] = []
        #: Set when what the platform said is noted, to be applied after the send.
        noted: list[bool] = []

        def nothing_left():
            unread["value"] = True
            return RefusedBeforeEffect(_UNREAD_SEND, reason="could_not_tell")

        async def slot(session, effect_id):
            reached["value"] = True
            won, existing = await flow_sql.claim_delivery(
                session, ctx, answer_id, interaction.account_id, post_key, effect_id, intent,
                waiting_run_id=waiting_run_id,
            )
            owned["value"] = bool(won)
            return won, existing

        unwritten: list[tuple] = []

        async def note(state, external_id, detail) -> None:
            """Write what became of this send on its own record. It never raises.

            What the network did is already known here. A record that could not
            be written must not turn it into an unknown outcome.
            """
            try:
                await self._conversations.set_publication_state(
                    ctx, publication_id, state, external_id, detail,
                )
            except Exception as exc:
                logger.warning("A publication was not updated: %s", type(exc).__name__)
                unwritten.append((state, external_id, detail))

        async def platform_said(interaction_id=None) -> None:
            """The permanent note, before the publication and the journal.

            Without an id: consent withdrawn. With one: that message is gone.
            When it cannot be written the send is not finished: the journal row
            stays started, and reconciliation asks the platform again.
            """
            try:
                await self._conversations.note_platform_said(
                    ctx, interaction.account_id, interaction_id)
            except Exception as exc:
                logger.warning("What a platform said was not noted: %s", type(exc).__name__)
                raise NotRecorded(_NOT_NOTED) from exc
            noted.append(True)

        async def record_attempt(journal) -> None:
            await self._conversations.record_publication(ctx, Publication(
                id=publication_id, account_id=interaction.account_id,
                action=record.network_action, state=PublicationState.PENDING,
                created_at=now, draft_id=draft.id, effect_id=journal.id,
                permit_id=permit.id,
            ))

        async def refused_early(journal, detail: str) -> EffectResult:
            """A lasting refusal before the send. The row is kept as this draft's.

            A later draft of the same reply reads whose send was refused from
            its publication.
            """
            try:
                await record_attempt(journal)
            except Exception as exc:
                if is_answer(exc):
                    raise
                raise nothing_left() from exc
            await note(PublicationState.FAILED, None, detail)
            return EffectResult(Outcome.REFUSED, journal.id, detail=detail)

        async def act(journal):
            content = OutgoingContent(
                text=version.text, language=version.language,
                template_id=_template_id(version) if record.semantics.private else None,
                extras={"effect_id": journal.id},
            )
            # Read now, not when the wait was asked for: a worker that was away
            # must not send long after the bound.
            if journal.attempt > 1 and _overdue(journal.created_at):
                return await refused_early(journal, _WAITED_TOO_LONG)
            if approval_request_id is not None:
                # The votes are counted again: a voter may have left since.
                try:
                    lapsed = await self._approval_lapsed(ctx, approval_request_id)
                except Exception as exc:
                    raise nothing_left() from exc
                if lapsed:
                    return await refused_early(journal, _APPROVER_LEFT)
            if approval_request_id is not None:
                # An approval that ran out before this try is not used.
                try:
                    expired = await self._sql_true(
                        ctx, "select kazsocial_approval_expired(%s)", (approval_request_id,),
                    )
                except Exception as exc:
                    raise nothing_left() from exc
                if expired:
                    return await refused_early(journal, _EXPIRED_WHILE_WAITING)
            try:
                await record_attempt(journal)
            except Exception as exc:
                if is_answer(exc):
                    raise
                raise nothing_left() from exc
            # Asked last, before anything leaves or a token is used up.
            try:
                suspended["value"] = not await self._active(ctx)
            except Exception as exc:
                await note(PublicationState.FAILED, None, _UNREAD_SEND)
                raise nothing_left() from exc
            if suspended["value"]:
                await note(PublicationState.FAILED, None, _SUSPENDED_SEND)
                raise nothing_left()
            erased = False
            if role in _ANSWERING_ROLES:
                # The message's short-lived token, once and only for the send
                # that answers it. A send of unknown outcome finds it used.
                try:
                    token = await take_reply_token(
                        self._conversations,
                        (getattr(adapter, "config", None) or {}).get("secrets"), ctx,
                        interaction.account_id, interaction.id,
                    )
                except Exception as exc:
                    await note(
                        PublicationState.FAILED, None, _UNREAD_SEND,
                    )
                    raise nothing_left() from exc
                # Erased is not "none": the send stops below, and no other way
                # of sending is tried.
                erased = token.state is ReplyTokenState.ERASED
                content = replace(content, reply_token=token)
            # Asked last: an attempt that lost its lease may have been answered
            # as absent, and it does not leave.
            try:
                held = await self._effects.renew(ctx, journal)
            except Exception as exc:
                await note(PublicationState.FAILED, None, _UNREAD_SEND)
                raise nothing_left() from exc
            if not held:
                await note(PublicationState.FAILED, None, _LEASE_LOST)
                return EffectResult(Outcome.REFUSED, journal.id, detail=_LEASE_LOST)
            # The handoff. The reads above took time. What the organisation can
            # set is asked again: the stop switch, the governor's steps, the
            # approval this send needs and the flow that sends it.
            try:
                # Read first: what changes from here on is asked anew.
                settings = await self._governor.send_settings(
                    ctx, str(record.account.network), record.interaction.account_id,
                    record.network_action, record.semantics.use,
                )
                # A flow's conditions are not asked again only of a send that a
                # person approved while its run waited.
                changed = await self._changed_meanwhile(
                    ctx, record, permit.decision_id,
                    None if waiting_run_id is None else approval_request_id,
                )
                if (
                    changed == _CHANGED_MEANWHILE and approval_request_id is not None
                    and await self._ran_out(ctx, approval_request_id)
                ):
                    changed = _EXPIRED_WHILE_WAITING
            except _SignInNeeded as exc:
                signed_out.append(None)
                await note(PublicationState.FAILED, None, _SIGNED_OUT)
                unread["value"] = True
                raise RefusedBeforeEffect(_SIGNED_OUT, reason="could_not_tell") from exc
            except NotYet as exc:
                # Quiet hours began on the way. It waits, within the same bound.
                try:
                    since = await self._store.held_since(ctx, interaction.id, exc.not_before)
                except Exception as read:
                    await note(PublicationState.FAILED, None, _UNREAD_SEND)
                    raise nothing_left() from read
                if not _may_wait(min(since, journal.created_at), exc.not_before):
                    await note(PublicationState.FAILED, None, _HELD_TOO_LONG)
                    return EffectResult(Outcome.REFUSED, journal.id, detail=_HELD_TOO_LONG)
                await note(PublicationState.FAILED, None, _HELD)
                later.append(exc.not_before)
                unread["value"] = True
                raise RefusedBeforeEffect(_HELD, reason="could_not_tell") from exc
            except Exception as exc:
                await note(PublicationState.FAILED, None, _UNREAD_SEND)
                raise nothing_left() from exc
            if changed == _STOPPED:
                stopped.append("switch")
                await note(PublicationState.FAILED, None, _STOPPED)
                raise nothing_left()
            if changed:
                await note(PublicationState.FAILED, None, changed)
                return EffectResult(Outcome.REFUSED, journal.id, detail=changed)
            # The last question (``_send_stopped``), and nothing is read after
            # it here. What it needs of the adapter is asked first.
            try:
                no_window = record.semantics.private and getattr(
                    await adapter.capabilities(ctx, interaction.account_id),
                    "reply_window", None,
                ) is False
                revoked = await self._send_stopped(
                    ctx, record, permit.decision_id, no_window, settings)
            except Exception as exc:
                await note(PublicationState.FAILED, None, _UNREAD_SEND)
                raise nothing_left() from exc
            if revoked == "suspended":
                suspended["value"] = True
                await note(PublicationState.FAILED, None, _SUSPENDED_SEND)
                raise nothing_left()
            if revoked in ("stop_pending", "settings_changed"):
                # A request to stop waits for another post's outcome, or a
                # setting moved since the governor was asked: neither a yes nor
                # a no, so the send is held.
                if not erased:
                    await note(PublicationState.FAILED, None, _UNREAD_SEND)
                    raise nothing_left()
                revoked = ""
            if revoked == "stopped":
                stopped.append("switch")
                await note(PublicationState.FAILED, None, _STOPPED)
                raise nothing_left()
            if revoked == "signed_out":
                signed_out.append(None)
                await note(PublicationState.FAILED, None, _SIGNED_OUT)
                unread["value"] = True
                raise RefusedBeforeEffect(_SIGNED_OUT, reason="could_not_tell")
            revoked = revoked or ("erased" if erased else "")
            if revoked:
                detail = _REVOKED.get(revoked, _CHANGED_MEANWHILE)
                await note(PublicationState.FAILED, None, detail)
                return EffectResult(Outcome.REFUSED, journal.id, detail=detail)
            # The reads above may have used up the permit's few seconds. The
            # adapter refuses it then, and that must not read as unknown. No
            # read comes after this.
            if datetime.now(timezone.utc) >= permit.expires_at - _PERMIT_MARGIN:
                await note(PublicationState.FAILED, None, _UNREAD_SEND)
                raise nothing_left()
            async def still_allowed() -> bool:
                """The last question again, as a write is about to leave."""
                return not await self._send_stopped(
                    ctx, record, permit.decision_id, no_window, settings)

            try:
                result = await perform_network(
                    adapter, method, role, ctx, permit, interaction, record.audience,
                    content, self._conversations, target=target, still_allowed=still_allowed,
                )
            except CredentialsRefused as exc:
                if isinstance(exc, ConsentWithdrawn):
                    await platform_said()
                await note(PublicationState.FAILED, None, _SIGNED_OUT)
                signed_out.append(exc)
                unread["value"] = True
                raise RefusedBeforeEffect(_SIGNED_OUT, reason="could_not_tell") from exc
            except ContentGone:
                if _answers(interaction) is not None:
                    await platform_said(interaction.id)
                await note(PublicationState.FAILED, None, _CONTENT_GONE)
                return EffectResult(Outcome.REFUSED, journal.id, detail=_CONTENT_GONE)
            except (RefusedBeforeEffect, DeliveryNotStarted) as exc:
                await note(
                    PublicationState.FAILED, None, exc.safe_message,
                )
                if could_not_tell(exc):
                    raise nothing_left() from exc
                not_before = getattr(exc, "not_before", None)
                if isinstance(not_before, datetime):
                    if not _may_wait(journal.created_at, not_before):
                        return EffectResult(
                            Outcome.REFUSED, journal.id, detail=_WAIT_TOO_LONG,
                        )
                    later.append(_aware(not_before))
                    unread["value"] = True
                    raise RefusedBeforeEffect(_NOT_YET, reason="could_not_tell") from exc
                return EffectResult(Outcome.REFUSED, journal.id, detail=exc.safe_message)
            except Exception as exc:
                detail = (
                    exc.safe_message if isinstance(
                        exc, (DeliveryUnknown, ConfigError, PolicyRefused, NotWired),
                    ) else "The outcome is unknown. النتيجة غير معروفة."
                )
                # What the platform said of the account or the message holds,
                # whatever became of this send (``perform_network``).
                said = exc.__cause__ if isinstance(exc, DeliveryUnknown) else None
                if isinstance(said, ConsentWithdrawn):
                    await platform_said()
                elif isinstance(said, ContentGone) and _answers(interaction) is not None:
                    await platform_said(interaction.id)
                if isinstance(said, CredentialsRefused):
                    signed_out.append(said)
                await note(PublicationState.OUTCOME_UNKNOWN, None, detail)
                # Closed before the journal is finished: a worker that dies
                # there leaves a withdrawn account closed for good.
                if isinstance(said, ConsentWithdrawn):
                    await self._conversations.apply_platform_notes(
                        ctx, interaction.account_id)
                return EffectResult(Outcome.UNKNOWN, journal.id, detail=detail)
            if result.outcome is Outcome.DONE:
                state = PublicationState.PUBLISHED
            elif result.outcome is Outcome.UNKNOWN:
                state = PublicationState.OUTCOME_UNKNOWN
            else:
                state = PublicationState.FAILED
            await note(
                state, result.external_id, result.detail,
            )
            return result

        try:
            result = await self._effects.perform(
                ctx, intent, act, autonomous=True, slot=slot, permit=permit,
            )
        except PolicyRefused as exc:
            # The permit named this record above. Only its few seconds ran out,
            # on slow reads: nothing left, and another try gets a new one.
            if exc.policy_id == "effects.permit" and datetime.now(timezone.utc) >= permit.expires_at:
                raise CouldNotTell("the permit in time") from exc
            raise
        if noted:
            await self._conversations.apply_platform_notes(ctx, interaction.account_id)
        if unwritten:
            # once more, now that the journal has the outcome
            await note(*unwritten[0])
        if unread["value"]:
            # The journal row is refused and reusable. An automatic send holds
            # no slot; a waiting run keeps its own.
            if owned["value"] and waiting_run_id is None:
                await self._store.release_answer(
                    ctx, interaction.account_id, post_key, result.effect_id,
                )
            if signed_out:
                if signed_out[0] is not None:
                    # The sign-in the send was made with, read before it.
                    await self._conversations.require_sign_in(
                        ctx, interaction.account_id, record.account.connected_at,
                        withdrawn=isinstance(signed_out[0], ConsentWithdrawn),
                    )
                raise _SignInNeeded()
            if suspended["value"]:
                raise KillSwitchEngaged("suspended")
            if stopped:
                raise KillSwitchEngaged(stopped[0])
            if later:
                raise NotYet(later[0])
            raise CouldNotTell("what the send needs")
        if signed_out:
            # The send ended unknown, and the sign-in was refused all the same.
            try:
                await self._conversations.require_sign_in(
                    ctx, interaction.account_id, record.account.connected_at,
                    withdrawn=isinstance(signed_out[0], ConsentWithdrawn),
                )
            except Exception as exc:  # the send is over: its outcome still stands
                logger.warning("A sign-in was not marked: %s", type(exc).__name__)
        if result.detail == STALE_EFFECT:
            await self._reconcile_stale(ctx, interaction, result.effect_id, post_key)
        elif (
            owned["value"] and result.outcome in (Outcome.DONE, Outcome.UNKNOWN)
            and result.detail != IN_FLIGHT_EFFECT
        ):
            # An absent answer given while it was leaving released the slot.
            try:
                held = await flow_sql.restore_slot(
                    self._store, ctx, answer_id, interaction.account_id, post_key,
                    result.effect_id, waiting_run_id,
                )
            except Exception as exc:  # the send is over: its outcome still stands
                logger.warning("An answer slot was not restored: %s", type(exc).__name__)
            else:
                if held is None:  # another send holds the key: its run is the record
                    return answer_id, post_key, result, False, True
                answer_id = held
        return answer_id, post_key, result, owned["value"], (
            reached["value"] and not owned["value"]
        )

    async def _changed_meanwhile(
        self, ctx, record: SendRecord, decision_id, approval_request_id=None,
    ) -> str:
        """Why a setting changed since the decision stops this send. Empty: none does.

        A read that did not happen raises: it is neither a yes nor a no.
        """
        # A request to stop that may answer a post still on its way arrived
        # meanwhile: this raises, and the send waits.
        for person_id in _person_ids(record.audience, record.interaction.person_id):
            await self._person_closed(ctx, person_id)
        needs_person = record.approval_required
        flow = record.flow
        if flow is not None:
            fresh = await self._store.get_flow(ctx, flow.id)
            # Its status and approval setting are the last question's. The
            # conditions are not asked again of what a person approved.
            if fresh is None or (
                not needs_person and approval_request_id is None
                and not await self._conditions(
                    ctx, fresh, record.interaction, record.account,
                )
            ):
                return _CHANGED_MEANWHILE
        found = await self._governor.recheck(
            ctx, record.proposed(), record.semantics.use, decision_id,
            requires_approval=needs_person, approval_policy_id=record.approval_policy_id,
            **_asked(record),
        )
        if found is None:
            return ""
        # A sign-in refused meanwhile is no change of a setting: the send waits.
        await self._require_signed_in(ctx, record.interaction.account_id)
        if found.unread:
            raise CouldNotTell("what the governor needs")
        if found.outcome is GovernorOutcome.HOLD and found.not_before is not None:
            raise _QuietHold(found.not_before)
        if found.step is CheckStep.STOP_ALL:
            return _STOPPED
        return _CHANGED_MEANWHILE

    async def _send_stopped(
        self, ctx, record: SendRecord, decision_id, no_window: bool, settings: tuple,
    ) -> str:
        """What has ended the right to send, as of one moment. Empty: nothing has.

        One statement (``kazsocial_send_stopped``), so that everything it reads
        held together: the organisation, the account, a platform's note, the
        stop switches, the approval, the draft's version, what ``people`` and
        the message forbid, a private send's window or template, the flow, and
        that crisis mode, the circuit and the module and option switches are
        as ``settings`` found them before the governor was asked. A change of
        one holds the send, and the governor is asked anew.

        Asked before it, at the hand-off, and not again with it: the network's
        floors, quiet hours, blackouts, posting caps and quotas (the circuit's
        daily limit among them), subjects, moderation, the flow's conditions
        and a newly required approval; and who a circuit admits by a person's
        groups or a member's standing. One of these changed between the
        hand-off and the write does not stop this one send; the next one meets
        it. A failed read raises, and nothing leaves.
        """
        database = flow_sql._db(self._store)
        people = list(_person_ids(record.audience, record.interaction.person_id))
        flow = record.flow
        modules, options, stood = settings
        args = (
            ctx.tenant_id, _answers(record.interaction), record.draft.id,
            record.version.number, people, record.interaction.account_id, record.network_action, decision_id,
            None if flow is None else flow.id,
            None if flow is None else flow.approval.value,
            None if flow is None else flow.approval_policy_id,
            record.semantics.private, record.interaction.conversation_id,
            _template_id(record.version) if record.semantics.private else None,
            record.version.text, no_window, record.semantics.use.value, modules, options,
            stood,
        )

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_send_stopped(%s, %s, %s, %s::integer, %s::uuid[], %s, %s, "
                "%s, %s::uuid, %s, %s::uuid, %s, %s::uuid, %s::uuid, %s, %s, "
                "%s, %s::text[], %s::text[], %s)",
                args,
            )

        return str(await database.transaction(ctx, work) or "")

    async def _final_gate(
        self, ctx, record: SendRecord, approval_request_id=None,
    ) -> str | None:
        """The last check before a network call. None means the send may proceed.

        Every path through ``_deliver`` uses this, including recovery after a
        claim. The interaction is read again first: it may have been deleted on
        its network since the record was built. The feature, the person's
        opt-out and restriction, and the network floors are read again. A floor
        grants only when it is a real ``FloorVerdict`` and ``allowed is True``,
        or it wants a person and a person approved this send's request.
        """
        # Raised, not returned as a refusal: the work waits for the organisation.
        await self._require_active(ctx)
        try:
            fresh = (
                None if _answers(record.interaction) is None
                else await self._conversations.get_interaction(ctx, record.interaction.id)
            )
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the interaction") from exc
            return "The interaction could not be read. تعذّر قراءة التفاعل."
        if getattr(fresh, "deleted_on_network_at", None) is not None:
            return "The interaction was deleted on its network. حُذف التفاعل على شبكته."
        if not await self._outward_open(ctx, record):
            await self._require_signed_in(ctx, record.interaction.account_id)
            return "The action is switched off. الإجراء متوقف."
        if record.semantics.private:
            problem = await self._private_problem(ctx, record)
            if problem:
                return _PRIVATE_REFUSAL.get(
                    problem, "The private send is not allowed. الإرسال الخاص غير مسموح.",
                )
        for person_id in _person_ids(record.audience, record.interaction.person_id):
            closed = await self._person_closed(ctx, person_id)
            if closed:
                return _PRIVATE_REFUSAL.get(closed, _CLOSED_PERSON)
        if await self._floors_closed(ctx, record, approval_request_id):
            return "A network floor refuses this. قاعدة الشبكة ترفض هذا."
        return None

    async def advance_approvals(self, ctx: Context) -> int:
        """Move a chain whose time has passed, then expire what has no chain.

        The next person is asked once: the claim returns them to one worker.
        Cards already sent are asked again through the desk, which sends only
        to whoever may decide now. A closure tells the person who asked.
        A suspended organisation is left as it is.
        """
        if not await self._active(ctx):
            return 0
        database = flow_sql._db(self._store)

        async def work(session):
            moves = await session.fetch_all(
                "select request_id, step_index, kind, member_id, locale, "
                "reason_en, reason_ar from kazsocial_advance_approval_chain(%s)",
                (ctx.tenant_id,),
            )
            await session.execute(
                "select kazsocial_expire_due_approvals(%s)", (ctx.tenant_id,),
            )
            closed = await session.fetch_all(
                "select request_id, step_index, kind, member_id, locale, "
                "reason_en, reason_ar from kazsocial_claim_approval_closures(%s)",
                (ctx.tenant_id,),
            )
            ask = list({row["request_id"] for row in moves if row["kind"] == "ask"})
            if ask:
                await session.execute(
                    "update flow_runs set cards_sent_at = null, card_next_attempt_at = null "
                    "where tenant_id = %s and approval_request_id = any(%s::uuid[]) "
                    "and status = 'waiting_for_approval'",
                    (ctx.tenant_id, ask),
                )
            return list(moves) + list(closed)

        rows = await database.transaction(ctx, work)
        tell = getattr(self, "on_approval_move", None)
        #: Requests with a notice that could not be stored. They are told next time.
        untold = set()
        for row in rows if tell is not None else ():
            try:
                await tell(ctx, (row,))
            except Exception as exc:  # One notice never holds up the other approvals.
                untold.add(row["request_id"])
                logger.warning("an approval notice was not stored: %s", type(exc).__name__)

        async def mark(session):
            for row in rows:
                if row["request_id"] in untold or (tell is None and row["kind"] != "ask"):
                    continue
                await session.execute(
                    "select kazsocial_mark_approval_told(%s, %s, %s)",
                    (ctx.tenant_id, row["request_id"], row["kind"]),
                )

        if rows:
            await database.transaction(ctx, mark)
        return len(rows)

    async def _active(self, ctx) -> bool:
        """False while the organisation is suspended. A failed read raises.

        A store with no database has no organisation status to read.
        """
        database = (getattr(self._store, "config", None) or {}).get("database")
        return True if database is None else await tenant_active(database, ctx)

    async def _require_active(self, ctx) -> None:
        if not await self._active(ctx):
            raise KillSwitchEngaged("suspended")

    async def _require_signed_in(self, ctx, account_id) -> None:
        """Raises, so that the work is kept, while the account needs a new sign-in."""
        account = await self._conversations.get_account(ctx, account_id)
        if getattr(account, "status", None) is AccountStatus.NEEDS_REAUTH:
            raise _SignInNeeded()

    async def _outward_open(self, ctx, record: SendRecord) -> bool:
        """The feature step again, immediately before the network call."""
        if self._governor is None:
            return False
        try:
            decision = await self._governor.check_feature(ctx, record.proposed())
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the switches") from exc
            return False
        if decision is not None and decision.unread:
            raise CouldNotTell("the switches")
        return decision is None

    async def _floors_closed(
        self, ctx, record: SendRecord, approval_request_id=None,
    ) -> bool:
        """True when the adapter's floors do not all grant this send."""
        try:
            adapter = self._adapter_for(str(record.account.network))
            check = getattr(adapter, "check", None)
            if check is None:
                return True
            proposed = record.proposed()
            facts = getattr(self._governor, "_with_facts", None)
            if facts is not None:
                proposed = await facts(ctx, proposed)
            verdicts = tuple(await check(ctx, proposed))
            declared = network_floors(self._registries, str(record.account.network))
            if declared is None or floor_gap(declared, verdicts, self._registries) is not None:
                return True
            asks = []
            for verdict in verdicts:
                if floor_verdict_problem(verdict) is not None:
                    return True
                if verdict.allowed is True:
                    continue
                if not verdict.needs_person:
                    return True
                asks.append(verdict)
            if asks and not (
                approval_request_id is not None
                and await self._governor._a_person_approved(ctx, approval_request_id)
            ):
                # Without a person's yes, only floors whose checks the decision
                # found clear of these words stay open. No model is asked here.
                if not all(item.check for item in asks):
                    return True
                if await self._governor._still_asking(ctx, proposed, asks, models=False):
                    return True
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the network's floors") from exc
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
        if reconcile is None or getattr(account, "closed", False):
            return
        try:
            found = await reconcile(ctx, account.id, stored.id)
        except CredentialsRefused as exc:
            await self._conversations.require_sign_in(
                ctx, account.id, account.connected_at,
                withdrawn=isinstance(exc, ConsentWithdrawn),
            )
            return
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

    async def _screen(self, ctx, interaction) -> None:
        """Triage a message before anything answers it.

        The verdict is kept with the message, and the governor reads it: a
        crisis, a threat or a legal threat waits for a person. A triage that
        could not run keeps the work for later: the agent does not answer what
        nobody has looked at.
        """
        kind = (
            "private_message" if interaction.visibility is Visibility.PRIVATE
            else "network_post"
        )
        try:
            sender = None
            if interaction.person_id is not None:
                person = await self._conversations.get_person(ctx, interaction.person_id)
                sender = person.external_user_id
            await self._triage.triage(ctx, ModerationInput(
                ModerationStage.INCOMING, interaction.text, interaction.language,
                external_user_id=sender, account_id=interaction.account_id,
                subject_ref=f"{kind}:{interaction.id}",
            ))
        except Exception as exc:
            raise CouldNotTell("the triage") from exc

    async def _keep_draft(self, ctx, interaction, flow):
        """Store a draft and do not send it. ``flows.draft`` is not a public reply."""
        output = await self._ask_agent(ctx, interaction, flow)
        now = datetime.now(timezone.utc)
        action = _DRAFT_ACTION.get(interaction.visibility)
        if action is None:
            raise PolicyRefused(
                "The interaction's visibility is not known. ظهور التفاعل غير معروف.",
                policy_id="flows.visibility",
            )
        draft = Draft(
            id=DraftId(new_id()), account_id=interaction.account_id, action=action,
            state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
            conversation_id=getattr(interaction, "conversation_id", None),
        )
        version = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=output.text,
            language=output.language or "en", written_at=now, by_agent=True,
            source_revision=getattr(interaction, "revision", 0), **_mark(output),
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
        if flow.circuit_scope is LimitScope.ONE and not await self._circuit(
            ctx, flow, account, interaction,
        ):
            return False
        if flow.group_ref:
            if interaction.person_id is None:
                return False
            try:
                person = await self._conversations.get_person(ctx, interaction.person_id)
            except Exception as exc:
                raise CouldNotTell("the person's groups") from exc
            if flow.group_ref not in tuple(getattr(person, "tags", ()) or ()):
                return False
        if flow.subject:
            logger.warning(
                "Flow %s is subject-scoped and cannot be evaluated: it does not match.",
                flow.id,
            )
            return False
        if flow.language and (interaction.language or "").casefold() != flow.language.casefold():
            return False
        return _in_hours(flow, datetime.now(timezone.utc))

    async def _circuit(self, ctx, flow, account, interaction) -> bool:
        """Whether the flow's circuit is the one that governs this use on this account.

        The circuit is resolved by the governor's own answer, not by the
        existence of an unarchived row with that id: a flow scoped to another
        use's circuit must not match.
        """
        if flow.circuit_id is None:
            return False
        network_action = _network_action_for(self._registries, flow.action_id)
        if network_action is None:
            return False
        private = self._private_action(network_action)
        use = (
            UseKind.PRIVATE_MESSAGE if private
            else UseKind.SUMMON if interaction.kind == "conversations.summon"
            else UseKind.MENTION
        )
        resolve = getattr(self._governor, "_effective_circuit", None)
        if resolve is None:
            return False
        try:
            governing = await resolve(ctx, account.id, use)
        except Exception as exc:
            raise CouldNotTell("the circuit") from exc
        return governing is not None and governing.id == flow.circuit_id

    async def _private_problem(self, ctx, record: SendRecord) -> str | None:
        """Why this private send must not be permitted. None means it may be asked.

        Every private action, shared or a module's own, gets this: the draft,
        the interaction, the account, the person and the thread are one send.
        The opt-out, reply window and approved template are read before a
        permit. A conversation-role network with no stored thread is a
        refusal, not an unknown network outcome.
        """
        account_id = record.interaction.account_id
        person_id = record.audience
        interaction = record.interaction
        draft = record.draft
        version = record.version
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
        except (ConfigError, NotWired) as exc:
            raise CouldNotTell("the person") from exc
        if (
            person.account_id != interaction.account_id
            or str(person.network) != str(interaction.network)
        ):
            return "flows.send_private"
        thread = None
        if interaction.conversation_id is not None:
            try:
                thread = await self._conversations.get_conversation(ctx, interaction.conversation_id)
            except (ConfigError, NotWired) as exc:
                if could_not_tell(exc):
                    raise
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
            account = record.account
            _method, role = self._binding(str(account.network), record.network_action)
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
        except Exception as exc:
            if not is_answer(exc):
                raise CouldNotTell("the network's capabilities") from exc
            return "conversations.floor.reply_window"
        if getattr(found, "private_messages", False) is not True:
            return "flows.send_private"
        if template is not None and getattr(found, "approved_templates", False) is not True:
            return "conversations.floor.reply_window"
        if not await self._sql_true(
            ctx, "select kazsocial_private_open(%s, %s, %s::uuid, %s::uuid, %s, %s)",
            (
                ctx.tenant_id, account.id, interaction.conversation_id, template,
                version.text, getattr(found, "reply_window", None) is False,
            ),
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

    def _refuse_public(self, record: SendRecord) -> None:
        """A private interaction never runs a public action. The record decides."""
        if (
            record.interaction.visibility is Visibility.PRIVATE
            and not record.semantics.private
        ):
            raise PolicyRefused(
                "A private interaction is not published. التفاعل الخاص لا يُنشر.",
                policy_id="flows.visibility",
            )

    async def _closed_person(self, ctx, interaction) -> str | None:
        """An opt-out or a restriction, read from the stored person. Intake does not write these."""
        return await self._person_closed(ctx, getattr(interaction, "person_id", None))

    async def _person_closed(self, ctx, person_id) -> str | None:
        """An opt-out or a restriction on one stored person.

        A person who cannot be read raises ``CouldNotTell``: nothing is sent,
        and it is not taken for an opt-out.
        """
        if person_id is None:
            return None
        try:
            person = await self._conversations.get_person(ctx, person_id)
            pending = await self._conversations.stop_pending(ctx, person_id)
        except Exception as exc:
            raise CouldNotTell("the person") from exc
        if getattr(person, "restricted", False):
            return "conversations.person.restricted"
        if person.blocked_us:
            return _BLOCKED
        if "never_reply" in tuple(getattr(person, "tags", ()) or ()):
            return "conversations.floor.private_opt_out"
        if pending:
            # Neither a yes nor a no yet: the work waits for the send's outcome.
            raise CouldNotTell("whether the person asked to stop")
        return None

    @staticmethod
    def _refuse_closed(policy_id: str | None) -> None:
        if not policy_id:
            return
        raise PolicyRefused(
            _PRIVATE_REFUSAL.get(policy_id, _CLOSED_PERSON), policy_id=policy_id,
        )

    def _prepare_dispatch(self, record: SendRecord):
        """The adapter, method and role. A gap here is a refusal before delivery.

        The journal and the publication are not opened until this succeeds.
        A missing adapter, a missing binding, a missing method, an attribute
        that is not callable or not async, a declared stub, or a missing
        argument is proven. It is not an unknown send.
        """
        adapter = self._adapter_for(str(record.account.network))
        method, role = record.semantics.method, record.semantics.role
        if role not in {"in_reply_to", "person", "conversation", "new", "external"}:
            raise PolicyRefused(
                "The action role is not one this runtime calls. دور الإجراء غير معروف.",
                policy_id="runtime.dispatch",
            )
        bound = getattr(adapter, method, None)
        if bound is None:
            raise PolicyRefused(
                "The adapter has no such method. المحول بلا هذه الدالة.",
                policy_id="runtime.dispatch",
            )
        if not callable(bound):
            raise PolicyRefused(
                "The adapter's method is not callable. دالة المحول غير قابلة للنداء.",
                policy_id="runtime.dispatch",
            )
        if not inspect.iscoroutinefunction(bound):
            raise PolicyRefused(
                "The adapter's method is not async. دالة المحول ليست غير متزامنة.",
                policy_id="runtime.dispatch",
            )
        if _is_declared_stub(bound):
            raise PolicyRefused(
                "The adapter's method is declared but not wired. "
                "دالة المحول معلنة لكنها غير موصولة.",
                policy_id="runtime.dispatch",
            )
        if role == "conversation" and record.interaction.conversation_id is None:
            raise PolicyRefused(
                "The private conversation has no id. المحادثة الخاصة بلا معرّف.",
                policy_id="runtime.dispatch",
            )
        if role == "person" and record.audience is None:
            raise PolicyRefused(
                "The private send has no person. الإرسال الخاص بلا شخص.",
                policy_id="runtime.dispatch",
            )
        return adapter, method, role

    def _style_of(self, interaction) -> dict[str, object]:
        """How the account's network counts a text, and whether it asks for the automation notice."""
        adapter = self._adapter_if_known(interaction)
        return {
            "text_length": getattr(adapter, "text_length", None),
            "disclose": bool(getattr(adapter, "asks_disclosure", False)),
        }

    def _adapter_if_known(self, interaction):
        """The adapter to ask about a message, or None: the draft is made either way."""
        try:
            return self._adapter_for(str(interaction.network))
        except KazSocialError:
            return None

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
        from outside is not under ``kazsocial.modules``, so this does not guess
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


def _member(ctx) -> UUID | None:
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


def _asked(record: SendRecord) -> dict:
    """What the governor is told about who asked: nothing for an automatic send."""
    return {} if record.asked_by is None else {"asked_by": record.asked_by}


def _effect_key(
    action: str, interaction_id, version: int, revision: int | None, draft_id=None,
) -> str:
    """The journal key of one send. An answer to edited words is another send.

    *draft_id* names a later draft, used when the plain key is another draft's
    send that never left: see ``FlowService._send_key``.
    """
    draft = "" if draft_id is None else f":{draft_id}"
    key = f"{action}:{interaction_id}{draft}:{version}"
    return f"{key}:e{revision}" if revision else key


def _delivery_key(interaction, account) -> str:
    """The answer slot of one platform message.

    The same on every connection of the platform account: a message answered
    before consent was withdrawn is not answered again after. The database
    computes the same digest (``kazsocial_answer_key``).
    """
    first = getattr(account, "first_connection_id", None) or interaction.account_id
    return hashlib.sha256(f"{first}:{interaction.external_id}".encode()).hexdigest()


def _is_declared_stub(method) -> bool:
    """True when the method always ends in ``not_wired``: it is a declared stub.

    Read from the code object, never by calling it: a call would reach the
    platform. A method with a branch is not a stub: it answers some requests
    and refuses others (a simulator refuses when it cannot reach its server).
    """
    import dis

    code = getattr(method, "__code__", None)
    if code is None:
        return False
    if not {"not_wired", "_not_wired", "NotWired"} & set(code.co_names):
        return False
    return not any(
        op.opcode in dis.hasjrel or op.opcode in dis.hasjabs
        for op in dis.get_instructions(code)
    )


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


def _require_bound_permit(permit, record: SendRecord) -> None:
    """The permit must name this account, action, interaction, draft, version and text."""
    if (
        permit.action != record.network_action
        or permit.account != str(record.interaction.account_id)
        or permit.interaction_id != str(_answers(record.interaction) or "")
        or permit.draft_id != str(record.draft.id)
        or permit.draft_version != record.version.number
        or permit.content_digest != record.digest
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
