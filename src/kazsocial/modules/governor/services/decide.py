"""The governor's one question: may this action happen now?

Every step runs in the fixed order of ``CHECK_ORDER`` and the first refusal ends the check. The
decision is logged before anything acts on it. Only an allowed decision becomes a ``Permit``.
This package is the only place that creates a production permit
(``tests/test_kernel_gates.py`` checks it). The module check uses the private
factory in ``kazsocial.testing.permits``, which a module cannot import.

A step that cannot read what it needs refuses. It does not treat the gap as permission.
It marks that refusal ``unread``: it is not a no, so no work ends on the strength of it.
The database is a required dependency. A profile's missing setting is a refusal of its own.
"""

from __future__ import annotations

import functools

from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.permit import Permit
from kazsocial.kernel.registry import RegistryKind
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import (
    ConversationStorePort, MessageTemplateId, NetworkPort, ProposedAction, ReplyWindow,
    action_visibility,
    content_digest, floor_gap, floor_verdict_problem, network_floors,
)
from kazsocial.modules.governor.kinds import require_action
from kazsocial.modules.governor.ports import (
    ApprovalStore,
    CheckStep,
    Circuit,
    CircuitId,
    CircuitMode,
    CircuitStorePort,
    ClosedResponse,
    CrisisLevel,
    Decision,
    DecisionId,
    DecisionLogPort,
    JudgedAction,
    KillSwitchPort,
    Outcome,
    PolicyStorePort,
    QuietAction,
    SubjectLevel,
    TrustLevel,
    UseKind,
)
from kazsocial.modules.governor.services.engagement import engagement_refusal
from kazsocial.modules.governor.services.subjects import SubjectPolicyService
from kazsocial.modules.governor.services.timing import cap_wait, counted, send_kind
from kazsocial.modules.profiles.ports import SettingRefused
from kazsocial.modules.storage.ports import could_not_tell, is_answer
from kazsocial.modules.moderation.ports import (
    Check, ModerationAction, ModerationClassifierPort, ModerationInput, ModerationStage,
    ModerationStorePort, PublishJudge, clear_checks,
)

#: How many texts' clear answers are remembered for the handoff.
_REMEMBERED = 512
#: What refuses, and what needs no person. Anything else asks one.
_REFUSES = frozenset({ModerationAction.BLOCK, ModerationAction.IGNORE})
_PASSES = frozenset({ModerationAction.ALLOW, ModerationAction.FLAG})
_MODES = {CircuitMode.OPEN.value, CircuitMode.ALLOWLIST.value, CircuitMode.CLOSED.value}


def _policy_scope_refused(exc: BaseException) -> bool:
    """True when the database refused the policy because it does not cover this account."""
    text = str(exc)
    return (
        "the required approval policy does not apply" in text
        or "approval policies conflict" in text
    )
#: Per stored visibility: the setting, and its name in English and Arabic.
_APPROVAL_SETTINGS = {
    "public": ("governor.public_approval", "Public", "العلن"),
    "private": ("governor.private_approval", "Private", "الخاص"),
}
_NO_DATABASE = (
    "The database is not configured.",
    "قاعدة البيانات غير مهيأة.",
)
_FLOOR_GAP = {
    "missing": (
        "A declared floor has no verdict.",
        "قاعدة معلنة بلا حكم.",
    ),
    "unknown": (
        "A floor verdict is not declared for this network.",
        "حكم قاعدة غير معلن لهذه الشبكة.",
    ),
    "duplicate": (
        "A floor has more than one verdict.",
        "لقاعدة أكثر من حكم.",
    ),
}


class _NoDatabase(Exception):
    """The governor was built without the database it requires."""


def _say(en: str, ar: str) -> Bilingual:
    return Bilingual(en, ar)


#: An approved, unclaimed request for this interaction, draft, version, digest, action and account.
_APPROVAL_MATCH = (
    "r.subject_id = %s and r.draft_id = %s and r.draft_version = %s "
    "and r.subject_digest <> '' and r.subject_digest = %s and r.action = %s "
    "and r.status = 'approved' and r.claimed_at is null "
    "and r.account_id = %s "
    "and (r.policy_id is null or exists (select 1 from approval_policies p "
    "where p.tenant_id = r.tenant_id and p.id = r.policy_id and p.action = %s))"
)


#: A deletion says nothing, so what is asked about words is not asked of it.
_DELETE = "conversations.delete"


def _approval_args(proposed: ProposedAction, digest: str) -> tuple:
    return (
        # A new post answers no message: its request is about the draft. A
        # deletion's is about the publication.
        proposed.interaction_id or proposed.subject_id or proposed.draft_id, proposed.draft_id,
        proposed.draft_version, digest,
        proposed.action, proposed.account_id, proposed.action,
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
        moderation: ModerationStorePort,
        registries: object,
        database: object,
        adapters: object | None = None,
        *,
        words: ModerationClassifierPort | None = None,
        publish: PublishJudge | None = None,
    ) -> None:
        #: Judges a reply's words for a floor that names a check. None: a person does.
        self._words = words
        #: The outgoing checks on a draft's final text. None: a person judges.
        self._publish = publish
        #: What floors' checks were last found clear, by organisation and text.
        self._cleared: dict[tuple, frozenset] = {}
        self._circuits = circuits
        self._decisions = decisions
        self._switches = switches
        self._policies = policies
        self._approvals = approvals
        self._people = people
        self._network = network
        self._moderation = moderation
        self._registries = registries
        self._database = database
        #: The step 9 path injects one adapter. A registry asks the account's own network.
        self._adapters = adapters

    async def decide(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None = None, *,
        requires_approval: bool = False, approval_policy_id=None, asked_by=None,
    ) -> Decision:
        """Every step of the check, in order; the decision is logged before it is returned.

        ``requires_approval`` is the flow's own approval mode and
        ``approval_policy_id`` its named policy. The approval step can never
        answer ALLOW for them without a matching approved request.
        ``asked_by`` is the member who asked for a send that another context
        now carries out: a closed circuit that admits members is judged by it.
        """
        if isinstance(proposed, ProposedAction):
            require_action(self._registries, proposed.action)
        found = await self.check_stop_all(ctx, proposed)
        # A floor that wants a person, crisis watch and a careful subject ask
        # for one and end nothing: the checks after them still run, and the
        # approval step looks for the yes they need.
        watch = None
        if found is None:
            found = await self.check_network_floors(ctx, proposed)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = found, None
        if found is None:
            found = await self.check_circuit(ctx, proposed, use, asked_by=asked_by)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = watch or found, None
        if found is None:
            found = await self.check_feature(ctx, proposed)
        if found is None and proposed.action != _DELETE:
            found = await self.check_quota(ctx, proposed)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = watch or found, None
        if found is None and proposed.action != _DELETE:
            found = await self.check_subject(ctx, proposed)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = watch or found, None
        if found is None and proposed.action != _DELETE:
            found = await self.check_moderation(ctx, proposed)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = watch or found, None
        if found is None and proposed.action != _DELETE:
            found = await self.check_person_mark(ctx, proposed)
            if found is not None and found.outcome is Outcome.ASK:
                watch, found = watch or found, None
        if found is None:
            found = await self.check_approval(
                ctx, proposed, requires_approval=requires_approval,
                approval_policy_id=approval_policy_id, person_required=watch is not None,
            )
            if (
                watch is not None and found is not None and found.outcome is Outcome.ASK
                and found.step is CheckStep.APPROVAL
            ):
                found = watch
        if found is None:
            found = self._decision(ctx, proposed, use, Outcome.ALLOW, None, None, ())
        await self._decisions.record(ctx, found)
        return found

    async def recheck(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None,
        decision_id: DecisionId, *, requires_approval: bool = False, approval_policy_id=None,
        asked_by=None,
    ) -> Decision | None:
        """What someone can change since the decision, asked again at the handoff.

        None: the send may still leave. Otherwise the answer that stops it,
        which is not logged as a decision. A send authorised by a request
        keeps that person's yes to an answer of ASK, and the request must
        still permit. A send authorised without one must still need none: a
        setting that now asks a person stops it, and a request that happens to
        permit is not taken in its place.
        """
        authorised = await self._decisions.get(ctx, decision_id)
        request_id = authorised.approval_request_id
        steps = (
            self.check_stop_all,
            functools.partial(self.check_network_floors, models=False),
            functools.partial(
                self.check_circuit, use=use, sent_as=decision_id, asked_by=asked_by,
            ),
            self.check_feature, self.check_quota, self.check_subject,
            functools.partial(self.check_moderation, models=False),
            self.check_person_mark,
        )
        if proposed.action == _DELETE:
            steps = steps[:4]
        watched = False
        for step in steps:
            found = await step(ctx, proposed)
            if found is None:
                continue
            if found.outcome is Outcome.ASK and request_id is not None and not found.unread:
                if (
                    found.step is CheckStep.MODERATION
                    and await self._moderation_basis_changed(ctx, request_id)
                ):
                    # The yes this request carries predates the rule now asking:
                    # it covered the rules as they were, not this new one. Stop;
                    # the waiting path asks the person again under a new request.
                    return found
                watched = watched or found.step in (
                    CheckStep.NETWORK_FLOOR, CheckStep.CIRCUIT, CheckStep.QUOTA,
                    CheckStep.SUBJECT, CheckStep.MODERATION, CheckStep.APPROVAL,
                )
                continue
            return found
        if request_id is None:
            return await self.check_approval(
                ctx, proposed, requires_approval=requires_approval,
                approval_policy_id=approval_policy_id,
            )
        if not await self._request_permits(ctx, request_id) or (
            watched and not await self._a_person_approved(ctx, request_id)
        ):
            return self._deny(
                ctx, proposed, use, CheckStep.APPROVAL,
                "The approval no longer permits this send.", "لم يعد الاعتماد يصرّح بهذا الإرسال.",
            )
        return None

    async def permit(self, ctx: Context, decision_id: DecisionId) -> Permit:
        """Leave for one allowed action, lasting seconds; refused for any other outcome.

        When the decision names an approval request, this claims that request
        in one update before it returns. The update matches the account, the
        action, the interaction, the draft, the version and the content digest.
        A different draft, or a second claim, refuses. The network is not called
        from here.
        """
        decision = await self._decisions.get(ctx, decision_id)
        if decision.outcome is not Outcome.ALLOW:
            raise PolicyRefused(
                "The governor did not allow this. لم يسمح الضابط بهذا.",
                policy_id=decision.step.value if decision.step else "governor.decide",
            )
        if decision.approval_request_id is not None:
            claimed = await self._claim_approval(ctx, decision)
            if not claimed:
                await self._hold_while_suspended(ctx)
                raise PolicyRefused(
                    "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                    policy_id="governor.permit",
                )
        return await self._issue_permit(ctx, decision)

    async def _permit_for_claimed(
        self, ctx: Context, decision_id: DecisionId, idempotency_key: str,
    ) -> Permit:
        """A permit for an approval this governor already claimed, when no effect exists.

        The claim stays. A journal row means the send was started, and this
        refuses. A request that was not claimed refuses too. So does one that
        no longer permits: nothing has been sent, so it is asked again.
        """
        decision = await self._decisions.get(ctx, decision_id)
        if decision.outcome is not Outcome.ALLOW or decision.approval_request_id is None:
            raise PolicyRefused(
                "The governor did not allow this. لم يسمح الضابط بهذا.",
                policy_id="governor.permit",
            )
        if not idempotency_key:
            raise PolicyRefused(
                "The send has no key. الإرسال بلا مفتاح.", policy_id="governor.permit",
            )

        async def work(session):
            claimed = await session.fetch_value(
                "select kazsocial_approval_is_claimed(%s)",
                (decision.approval_request_id,),
            )
            if claimed is not True:
                return False
            existing = await session.fetch_value(
                "select kazsocial_effect_status(%s, %s)",
                (ctx.tenant_id, idempotency_key),
            )
            return existing is None

        if not await self._database.transaction(ctx, work):
            raise PolicyRefused(
                "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                policy_id="governor.permit",
            )
        if not await self._request_permits(ctx, decision.approval_request_id):
            await self._hold_while_suspended(ctx)
            raise PolicyRefused(
                "The approval no longer permits this send. لم يعد الاعتماد يصرّح بهذا الإرسال.",
                policy_id="approval.withdrawn",
            )
        return await self._issue_permit(ctx, decision)

    async def _hold_while_suspended(self, ctx: Context) -> None:
        """Stop without ending anything when the organisation is suspended.

        No approval permits while it lasts. A policy refusal here would be read
        as the approval's end, so it is said as the stop it is.
        """
        if await self._value(ctx, "select kazsocial_tenant_active(%s)", (ctx.tenant_id,)) is not True:
            raise KillSwitchEngaged("suspended")

    async def _permit_life(self, ctx: Context, request_id) -> timedelta:
        """A few seconds, and never past the end of the approval it rests on.

        What is left is counted by the database, whose clock set the end. The
        caller adds it to a moment taken before this question, so a slow answer
        shortens the permit and never lengthens it.
        """
        life = timedelta(seconds=30)
        if request_id is None:
            return life
        left = await self._value(
            ctx,
            "select extract(epoch from "
            "(kazsocial_approval_expires_at(%s, %s) - clock_timestamp()))",
            (ctx.tenant_id, request_id),
        )
        if left is not None:
            life = min(life, timedelta(seconds=float(left)))
        if life <= timedelta(0):
            raise PolicyRefused(
                "The approval does not permit this yet. الاعتماد لا يصرّح بهذا بعد.",
                policy_id="governor.permit",
            )
        return life

    async def _issue_permit(self, ctx: Context, decision: Decision) -> Permit:
        account = await self._people.get_account(ctx, decision.account_id)
        # Taken before the question: what is left was counted after it.
        now = datetime.now(timezone.utc)
        life = await self._permit_life(ctx, decision.approval_request_id)
        return Permit(
            id=new_id(),
            tenant_id=ctx.tenant_id,
            action=decision.action,
            network=str(account.network),
            account=str(decision.account_id),
            decision_id=decision.id,
            issued_at=now,
            expires_at=now + life,
            interaction_id="" if decision.interaction_id is None else str(decision.interaction_id),
            draft_id="" if decision.draft_id is None else str(decision.draft_id),
            draft_version=0 if decision.draft_version is None else int(decision.draft_version),
            content_digest=decision.content_digest,
        )

    async def check_stop_all(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 1: an engaged stop-all switch for the organisation, workspace, account or action refuses."""
        try:
            account = await self._people.get_account(ctx, proposed.account_id)
            switch = await self._switches.engaged_for(
                ctx, workspace_id=account.workspace_id, account_id=proposed.account_id,
                action=proposed.action, autonomous=True,
            )
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.STOP_ALL,
                "The stop-all switch could not be read.", "تعذّر قراءة مفتاح الإيقاف الشامل.",
            )
        if switch is None:
            return None
        return self._deny(
            ctx, proposed, None, CheckStep.STOP_ALL,
            "The stop-all switch is on.", "مفتاح الإيقاف الشامل يعمل.",
        )

    async def check_network_floors(
        self, ctx: Context, proposed: ProposedAction, *, models: bool = True,
    ) -> Decision | None:
        """Step 2: the network's own rules, which no organisation setting can loosen.

        The verdicts must cover the floors that account's network declares in
        the registry. A missing id, an unknown id or a duplicate refuses. A
        network that declares no floors is refused, the same as the check.
        A floor declared by a module that owns no network, such as the shared
        opt-out, may be answered as well. A floor that needs a person answers
        ASK; any refusal among the verdicts wins over it.
        """
        try:
            account = await self._people.get_account(ctx, proposed.account_id)
            declared = network_floors(self._registries, str(account.network))
            network = self._network_for(str(account.network))
            verdicts = tuple(await network.check(ctx, await self._with_facts(ctx, proposed)))
            if declared is None:
                return self._deny(
                    ctx, proposed, None, CheckStep.NETWORK_FLOOR,
                    "The network rules could not be read.", "تعذّر قراءة قواعد الشبكة.",
                )
            if not declared:
                return self._deny(
                    ctx, proposed, None, CheckStep.NETWORK_FLOOR,
                    "The network declares no floors.", "الشبكة لا تعلن قواعد.",
                )
            problem = floor_gap(declared, verdicts, self._registries)
            if problem is not None:
                en, ar = _FLOOR_GAP[problem]
                return self._deny(ctx, proposed, None, CheckStep.NETWORK_FLOOR, en, ar)
            asks = []
            for verdict in verdicts:
                if floor_verdict_problem(verdict) is not None:
                    return self._deny(
                        ctx, proposed, None, CheckStep.NETWORK_FLOOR,
                        "A floor verdict is not a yes or a no.", "حكم القاعدة ليس نعم أو لا.",
                    )
                if verdict.allowed is True:
                    continue
                if verdict.needs_person:
                    asks.append(verdict)
                    continue
                return self._decision(
                    ctx, proposed, None, Outcome.DENY, CheckStep.NETWORK_FLOOR,
                    self._floor_title(verdict.floor_id), (verdict.floor_id,),
                )
            if asks:
                asks = await self._still_asking(ctx, proposed, asks, models=models)
            if asks:
                return self._decision(
                    ctx, proposed, None, Outcome.ASK, CheckStep.NETWORK_FLOOR,
                    self._floor_title(asks[0].floor_id),
                    tuple(item.floor_id for item in asks),
                )
        except Exception as exc:
            refused = self._deny if isinstance(exc, SettingRefused) and not could_not_tell(exc) \
                else self._unread
            return refused(
                ctx, proposed, None, CheckStep.NETWORK_FLOOR,
                "The network rules could not be read.", "تعذّر قراءة قواعد الشبكة.",
            )
        return None

    async def _still_asking(
        self, ctx: Context, proposed: ProposedAction, asks: list, *, models: bool = True,
    ) -> list:
        """The floors of *asks* that a person must still answer.

        A floor that names a check is answered by moderation, on exactly the
        words to be sent. Anything but a clear answer leaves every floor with
        the person. With ``models`` False, at the handoff, no model is asked:
        only what was found clear of these very words counts.
        """
        if self._words is None or not all(item.check for item in asks):
            return asks
        try:
            checks = frozenset(Check(item.check) for item in asks)
            if await self._words_of(ctx, proposed) is None:
                return asks
            key = (ctx.tenant_id, proposed.text, checks)
            if models and self._no_transaction():
                results = await self._words.classify(
                    ctx, ModerationInput(ModerationStage.BEFORE_PUBLISH, proposed.text), checks,
                )
                if len(self._cleared) >= _REMEMBERED:
                    self._cleared.pop(next(iter(self._cleared)))
                self._cleared[key] = clear_checks(results, checks)
            clear = self._cleared.get(key, frozenset())
            return [item for item in asks if Check(item.check) not in clear]
        except Exception:
            return asks

    def _no_transaction(self) -> bool:
        """False while this task holds a database transaction: no model is asked then."""
        held = getattr(self._database, "in_transaction", None)
        return held is None or not held()

    async def _words_of(self, ctx: Context, proposed: ProposedAction):
        """The draft version whose words are all that would be sent, or None.

        A version with extras sends something else or more. A template's words
        are known when its recorded wording is the text; anything else is not.
        """
        if proposed.draft_id is None or proposed.draft_version is None:
            return None
        found = [
            item for item in await self._people.versions(ctx, proposed.draft_id)
            if item.number == proposed.draft_version
        ]
        if len(found) != 1 or found[0].text != proposed.text:
            return None
        extras = found[0].extras
        if not extras:
            return found[0]
        if set(extras) != {"template_id"}:
            return None
        template = await self._people.get_template(
            ctx, MessageTemplateId(UUID(str(extras["template_id"]))))
        return found[0] if template.body == proposed.text else None

    def _floor_title(self, floor_id: str) -> Bilingual:
        """What is stored, told and logged of a floor, to refuse or to ask.

        Never the verdict's own words: they may quote the message, which can be
        deleted while the floor is still deciding.
        """
        try:
            title = self._registries.get(RegistryKind.FLOORS, floor_id).value.title
        except (KeyError, AttributeError, TypeError):
            title = None
        if isinstance(title, Bilingual):
            return title
        return _say("A network floor refused this.", "رفضت قاعدة الشبكة هذا.")

    async def _with_facts(self, ctx: Context, proposed: ProposedAction) -> ProposedAction:
        """*proposed* as a floor sees it: with what storage says about it.

        Every fact is read here and replaces what the caller passed. A fact
        that is not stored stays None. A read that did not happen raises, so
        the floors are not asked and nothing is permitted.
        """
        if not isinstance(proposed, ProposedAction):
            return proposed
        if (
            proposed.interaction_id is None and proposed.person_id is None
            and not isinstance(proposed, JudgedAction)
        ):
            return proposed  # nothing is stored to read, and nothing was claimed
        account = await self._people.get_account(ctx, proposed.account_id)
        interaction = await self._stored(ctx, "get_interaction", proposed.interaction_id)
        thread = await self._stored(
            ctx, "get_conversation", getattr(interaction, "conversation_id", None),
        )
        blocked = None
        for person_id in {proposed.person_id, getattr(interaction, "person_id", None)} - {None}:
            person = await self._stored(ctx, "get_person", person_id)
            if person is None:
                blocked = None
                break
            blocked = bool(blocked) or person.blocked_us
        return JudgedAction(
            **{item.name: getattr(proposed, item.name) for item in fields(ProposedAction)},
            answered_kind=str(getattr(interaction, "kind", "") or ""),
            answered_at=getattr(interaction, "occurred_at", None),
            reply_window_open=(
                None if interaction is None
                else await self._window_open(ctx, account, thread)
            ),
            person_blocked=blocked,
        )

    async def _stored(self, ctx: Context, read: str, item_id):
        """One stored row, or None when there is none to read."""
        method = getattr(self._people, read, None)
        if item_id is None or method is None:
            return None
        try:
            return await method(ctx, item_id)
        except Exception as exc:
            if not is_answer(exc):
                raise
            return None

    async def _window_open(self, ctx: Context, account, thread) -> bool | None:
        """The private reply window, read as the send path reads it. None when unknown."""
        window = getattr(account, "reply_window", ReplyWindow.UNKNOWN)
        if window is ReplyWindow.TIMED:
            ends = getattr(thread, "reply_window_ends_at", None)
            return ends is not None and datetime.now(timezone.utc) < ends
        if window is ReplyWindow.NONE:
            return True
        capabilities = getattr(self._network_for(str(account.network)), "capabilities", None)
        if capabilities is None:
            return None
        try:
            found = await capabilities(ctx, account.id)
        except Exception as exc:
            if not is_answer(exc):
                raise
            return None
        return True if getattr(found, "reply_window", None) is False else None

    async def _effective_circuit(
        self, ctx: Context, account_id, use: UseKind,
    ) -> Circuit | None:
        """The circuit that governs this use on this account, or None for the default."""
        if use is None:
            return None
        rows = await self._circuits.circuits(ctx, account_id)
        return next((row for row in rows if row.use is use and not row.archived), None)

    async def check_circuit(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None, *, sent_as=None,
        asked_by=None,
    ) -> Decision | None:
        """Step 3: who may use the agent for this use. No row uses the organisation's default.

        *sent_as* is a decision already made for this send: the daily limit
        then counts only what was allowed before it.
        """
        if use is None:
            return self._deny(
                ctx, proposed, None, CheckStep.CIRCUIT,
                "The circuit use is not known.", "نوع الاستخدام في الدائرة غير معروف.",
            )
        try:
            match = await self._effective_circuit(ctx, proposed.account_id, use)
        except Exception:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The circuit could not be read.", "تعذّر قراءة الدائرة.",
            )
        if match is None:
            try:
                setting = await self._setting(ctx, "governor.circuit.default")
            except _NoDatabase:
                return self._deny(ctx, proposed, use, CheckStep.CIRCUIT, *_NO_DATABASE)
            except Exception:
                return self._unread(
                    ctx, proposed, use, CheckStep.CIRCUIT,
                    "The circuit default could not be read.", "تعذّر قراءة الوضع الافتراضي للدائرة.",
                )
            if setting is None:
                return self._deny(
                    ctx, proposed, use, CheckStep.CIRCUIT,
                    "The circuit default is not set.", "الوضع الافتراضي للدائرة غير مضبوط.",
                )
            mode = setting
            circuit = None
        else:
            mode = match.mode.value
            circuit = match
        if mode not in _MODES:
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The circuit mode is not known.", "وضع الدائرة غير معروف.",
            )
        if mode == CircuitMode.OPEN.value:
            found = await self._open_circuit(ctx, proposed, use, circuit, sent_as)
        else:
            found = await self._named_circuit(ctx, proposed, use, circuit, mode, asked_by)
        if found is not None and found.outcome is not Outcome.ASK:
            return found
        return await self._engagement(ctx, proposed, use, sent_as) or found

    async def _engagement(
        self, ctx: Context, proposed: ProposedAction, use: UseKind, sent_as=None,
    ) -> Decision | None:
        """The account's rules for answering: bots, verified, followers, replies a day."""
        if proposed.person_id is None or proposed.interaction_id is None:
            return None
        try:
            rules = await self._policies.engagement_rules(ctx, proposed.account_id)
            person = None if rules is None else await self._people.get_person(ctx, proposed.person_id)
        except Exception:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The reply rules could not be read.", "تعذّرت قراءة قواعد الرد.",
            )
        if rules is None:
            return None
        refused = engagement_refusal(rules, person)
        if refused is not None:
            return self._deny(ctx, proposed, use, CheckStep.CIRCUIT, *refused)
        most = rules.max_replies_per_person_per_day
        if most is None:
            return None
        count = await self._asks_today(ctx, proposed.person_id, sent_as, proposed.interaction_id)
        if count is None:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The daily limit could not be read.", "تعذّر قراءة الحد اليومي.",
            )
        if count >= most:
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "This person is past the daily limit.", "تجاوز هذا الشخص الحد اليومي.",
            )
        return None

    async def check_feature(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 4: the network module, the network option, the account and the action option.

        A removed module is not operational. ``kept_floors`` does not turn it back on.
        The action's own option can be off while the network option stays on.
        """
        try:
            account = await self._people.get_account(ctx, proposed.account_id)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.FEATURE,
                "The account could not be read.", "تعذّر قراءة الحساب.",
            )
        network_id = str(account.network)
        title = self._network_title(network_id)
        if title is None:
            en = "The network registry is not available." if self._registries is None else (
                "The account's network is not registered."
            )
            ar = "سجل الشبكات غير متاح." if self._registries is None else "شبكة الحساب غير مسجّلة."
            return self._deny(ctx, proposed, None, CheckStep.FEATURE, en, ar)
        try:
            enabled = await self._option_enabled(ctx, network_id)
        except _NoDatabase:
            return self._deny(ctx, proposed, None, CheckStep.FEATURE, *_NO_DATABASE)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.FEATURE,
                "The feature could not be read.", "تعذّر قراءة الميزة.",
            )
        if enabled is None:
            return self._deny(
                ctx, proposed, None, CheckStep.FEATURE,
                "The feature could not be read.", "تعذّر قراءة الميزة.",
            )
        if enabled is False:
            return self._deny(
                ctx, proposed, None, CheckStep.FEATURE,
                f"{title.en} is switched off.", f"{title.ar} متوقف.",
            )
        from kazsocial.modules.conversations.ports import AccountStatus
        from kazsocial.modules.profiles.ports import module_of, operation_open, option_for_action

        if getattr(account, "status", None) is not AccountStatus.CONNECTED:
            return self._deny(
                ctx, proposed, None, CheckStep.FEATURE,
                "The account is not connected.", "الحساب غير متصل.",
            )
        module_id = module_of(self._registries, network_id)
        if module_id is None or not await operation_open(self._database, ctx, module_id):
            return self._deny(
                ctx, proposed, None, CheckStep.FEATURE,
                "The network module is switched off.", "وحدة الشبكة متوقفة.",
            )
        action_option = option_for_action(self._registries, proposed.action)
        action_module = None if action_option is None else module_of(self._registries, action_option)
        if (
            action_option is None or action_module is None
            or not await operation_open(self._database, ctx, action_module, action_option)
        ):
            return self._deny(
                ctx, proposed, None, CheckStep.FEATURE,
                "The action is switched off.", "الإجراء متوقف.",
            )
        return None

    async def send_settings(
        self, ctx: Context, network_id: str, account_id, action: str, use: UseKind,
    ) -> tuple[list[str], list[str], str]:
        """The stopping settings of one send as they stand (``kazsocial_send_settings``).

        With them the modules and options read, which are those of
        ``check_feature``. A send asks before ``recheck`` and passes all three
        to its last question. A failed read raises.
        """
        from kazsocial.modules.profiles.ports import module_of, option_for_action

        option = option_for_action(self._registries, action) or ""
        modules = [module_of(self._registries, each) or "" for each in (network_id, option)]
        options = [network_id, option]
        found = await self._value(
            ctx, "select kazsocial_send_settings(%s, %s, %s, %s::text[], %s::text[])",
            (ctx.tenant_id, account_id, use.value, modules, options),
        )
        return modules, options, str(found)

    async def check_quota(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 5: posting caps, quiet hours, blackouts and crisis mode.

        A network's own quota is that network's floor. This step reads only the
        organisation's rules. Empty rules are an answer. A missing read is not.
        """
        try:
            caps = await self._policies.posting_caps(ctx, proposed.account_id)
            quiet = await self._policies.quiet_hours(ctx)
            now = datetime.now(timezone.utc)
            blackouts = await self._policies.blackout_periods(ctx, now)
            account = await self._people.get_account(ctx, proposed.account_id)
            workspace_id = account.workspace_id
            if workspace_id is None:
                raise LookupError("the account names no workspace")
            crisis = await self._policies.crisis_mode(ctx, workspace_id)
            escalated = proposed.interaction_id is not None and any(
                item.interaction_id == proposed.interaction_id
                for item in await self._policies.escalations(ctx, None))
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.QUOTA,
                "The quota rules could not be read.", "تعذّر قراءة قواعد الحصة.",
            )
        capped = None
        if _cap_set(caps):
            try:
                kind = send_kind(self._registries, proposed.action, proposed.interaction_id)
                if kind is not None:
                    rows = await self._policies.allowed_since(
                        ctx, proposed.account_id, now - timedelta(days=1))
                    capped = cap_wait(caps, counted(
                        self._registries, rows, proposed.draft_id, proposed.interaction_id), kind, now)
            except Exception:
                return self._unread(
                    ctx, proposed, None, CheckStep.QUOTA,
                    "The posting cap could not be counted.", "تعذّر عدّ سقف النشر.",
                )
        # A workspace's rule is that workspace's alone. One that names none is
        # the organisation's.
        quiet = tuple(rule for rule in quiet if rule.workspace_id in (None, workspace_id))
        found = _quiet(quiet, proposed.account_id, now)
        if found == "unread":
            return self._deny(
                ctx, proposed, None, CheckStep.QUOTA,
                "The quiet hours could not be read.", "تعذّر قراءة ساعات الهدوء.",
            )
        if found == "deny":
            return self._deny(
                ctx, proposed, None, CheckStep.QUOTA,
                "Quiet hours do not allow this.", "ساعات الهدوء لا تسمح بهذا.",
            )
        # Every refusal is looked for before a hold is answered.
        for period in blackouts:
            if getattr(period, "archived", False):
                continue
            if period.workspace_id not in (None, workspace_id):
                continue
            if period.account_ids and proposed.account_id not in period.account_ids:
                continue
            if period.start <= now < period.end:
                return self._deny(
                    ctx, proposed, None, CheckStep.QUOTA,
                    "A blackout period is in force.", "فترة التعتيم سارية.",
                )
        level = None if crisis is None else crisis.level
        if level is CrisisLevel.ACTIVE:
            return self._deny(
                ctx, proposed, None, CheckStep.QUOTA,
                "Crisis mode allows a holding statement only.", "وضع الأزمة يسمح ببيان التثبيت فقط.",
            )
        if level is not CrisisLevel.NONE and level is not CrisisLevel.WATCH:
            return self._deny(
                ctx, proposed, None, CheckStep.QUOTA,
                "The crisis mode is not known.", "وضع الأزمة غير معروف.",
            )
        if found == "hold" or capped is not None:
            ends = [] if capped is None else [capped]
            said = _say("The posting cap holds this.", "سقف النشر يؤجّل هذا.")
            if found == "hold":
                ends.append(_quiet_ends(quiet, proposed.account_id, now))
                said = _say("Quiet hours hold this.", "ساعات الهدوء تؤجّل هذا.")
            return replace(
                self._decision(ctx, proposed, None, Outcome.HOLD, CheckStep.QUOTA, said, ()),
                not_before=max(ends),
            )
        if level is CrisisLevel.WATCH:
            return self._decision(
                ctx, proposed, None, Outcome.ASK, CheckStep.QUOTA,
                _say("Crisis watch needs a person.", "وضع المراقبة يحتاج إلى شخص."), (),
            )
        if escalated:
            return self._decision(
                ctx, proposed, None, Outcome.ASK, CheckStep.QUOTA,
                _say("A person has this conversation.", "هذه المحادثة عند شخص."), (),
            )
        return None

    async def check_subject(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """Step 6: subject policies. No policy is an answer. A policy the service cannot class refuses."""
        try:
            policies = await self._policies.subject_policies(ctx)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.SUBJECT,
                "The subject rules could not be read.", "تعذّر قراءة قواعد الموضوع.",
            )
        active = tuple(item for item in policies if not item.archived)
        if not active:
            return None
        try:
            level = await SubjectPolicyService(self._policies, None).decide(  # type: ignore[arg-type]
                ctx, proposed.account_id, proposed.text, True,
            )
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.SUBJECT,
                "The subject could not be classified.", "تعذّر تصنيف الموضوع.",
            )
        if level is SubjectLevel.FORBIDDEN:
            return self._deny(
                ctx, proposed, None, CheckStep.SUBJECT,
                "The subject is forbidden.", "الموضوع ممنوع.",
            )
        if level is SubjectLevel.CAREFUL:
            return self._decision(
                ctx, proposed, None, Outcome.ASK, CheckStep.SUBJECT,
                _say("The subject needs a person.", "الموضوع يحتاج إلى شخص."), (),
            )
        if level is SubjectLevel.ALLOWED:
            return None
        return self._deny(
            ctx, proposed, None, CheckStep.SUBJECT,
            "The subject could not be classified.", "تعذّر تصنيف الموضوع.",
        )

    async def check_moderation(
        self, ctx: Context, proposed: ProposedAction, *, models: bool = True,
    ) -> Decision | None:
        """Step 7: outgoing moderation of the draft's exact words.

        With a before-publish policy or a blocklist the outgoing checks judge the
        text, and their verdict allows, asks a person or refuses. What cannot be
        told asks a person. What triage held of the message being answered asks
        a person or refuses too. With ``models`` False, at the handoff, no
        detector or model is asked. No policy and no list is an answer.
        """
        try:
            if self._publish is None:
                if not await self._moderation.policies(ctx, ModerationStage.BEFORE_PUBLISH):
                    return None
                return self._moderation_asks(ctx, proposed)
            verdicts = list(await self._triaged(ctx, proposed))
            if (
                await self._moderation.policies(ctx, ModerationStage.BEFORE_PUBLISH)
                or await self._moderation.blocklists(ctx)
            ):
                verdicts.append(await self._judged(ctx, proposed, models))
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.MODERATION,
                "Moderation could not be read.", "تعذّر قراءة المراجعة.",
            )
        if any(action in _REFUSES for action in verdicts):
            return self._deny(
                ctx, proposed, None, CheckStep.MODERATION,
                "Moderation refuses this.", "المراجعة ترفض هذا.",
            )
        if any(action not in _PASSES for action in verdicts):
            return self._moderation_asks(ctx, proposed)
        return None

    def _moderation_asks(self, ctx: Context, proposed: ProposedAction) -> Decision:
        return self._decision(
            ctx, proposed, None, Outcome.ASK, CheckStep.MODERATION,
            Bilingual(
                "Moderation could not classify the text.", "تعذّر على المراجعة تصنيف النص.",
            ),
            (),
        )

    async def _triaged(self, ctx: Context, proposed: ProposedAction) -> tuple:
        """What was kept of triaging the message being answered."""
        if proposed.interaction_id is None:
            return ()
        found = []
        for kind in ("network_post", "private_message"):
            found.extend(
                record.verdict.action for record in await self._moderation.results(
                    ctx, f"{kind}:{proposed.interaction_id}")
                if record.stage is ModerationStage.INCOMING
            )
        return tuple(found)

    async def _judged(
        self, ctx: Context, proposed: ProposedAction, models: bool,
    ) -> ModerationAction:
        """The outgoing verdict on the words. Words that are not known ask a person."""
        version = await self._words_of(ctx, proposed)
        if version is None:
            return ModerationAction.REQUIRE_APPROVAL
        models = models and self._no_transaction()
        verdict = await self._publish.check_before_publish(ctx, ModerationInput(
            ModerationStage.BEFORE_PUBLISH, proposed.text, version.language,
            account_id=proposed.account_id,
            by_agent=getattr(version, "by_agent", True),
            # A verdict is kept once, when it is first given.
            subject_ref=f"draft_version:{version.id}" if models else "",
        ), models=models)
        return verdict.action

    async def check_person_mark(self, ctx: Context, proposed: ProposedAction) -> Decision | None:
        """The agent's own mark on the stored version: a person must look.

        None for words with no draft, or for a version that is not marked. A
        version that cannot be read counts as marked: the answer is unread, so
        it permits nothing and ends nothing.
        """
        if proposed.draft_id is None:
            return None
        try:
            versions = await self._people.versions(ctx, proposed.draft_id)
            version = next(item for item in versions if item.number == proposed.draft_version)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.APPROVAL,
                "Whether the draft needs a person could not be read.",
                "تعذّرت قراءة ما إذا كانت المسودة تحتاج إلى شخص.",
            )
        if not getattr(version, "needs_person", False):
            return None
        return self._decision(
            ctx, proposed, None, Outcome.ASK, CheckStep.APPROVAL,
            _say("The agent asks a person to read this draft.",
                 "يطلب الوكيل أن يقرأ شخص هذه المسودة."), (),
        )

    async def check_approval(
        self, ctx: Context, proposed: ProposedAction, *, requires_approval: bool = False,
        approval_policy_id=None, person_required: bool = False,
    ) -> Decision | None:
        """Step 8: approval, from the action's one visibility and the flow's own mode.

        An action with no single visibility is refused. SQL answers public,
        private, or unknown, and unknown is refused. A flow that requires
        approval, or names a policy, is never allowed without a matching
        approved request, for a public and a private action alike.
        ``person_required`` asks the same, and a request a policy approved with
        no vote does not satisfy it.
        """
        visibility = action_visibility(self._registries, proposed.action)
        if visibility is None:
            return self._deny(
                ctx, proposed, None, CheckStep.APPROVAL,
                "The action's visibility is not declared.", "ظهور الإجراء غير معلن.",
            )
        if requires_approval or person_required or approval_policy_id is not None:
            try:
                request_id = await self._permitting_request(
                    ctx, proposed, approval_policy_id, person_required,
                )
            except _NoDatabase:
                return self._deny(ctx, proposed, None, CheckStep.APPROVAL, *_NO_DATABASE)
            except Exception:
                return self._unread(
                    ctx, proposed, None, CheckStep.APPROVAL,
                    "The approval could not be read.", "تعذّر قراءة الاعتماد.",
                )
            if request_id is not None:
                return self._decision(
                    ctx, proposed, None, Outcome.ALLOW, None, None, (),
                    approval_request_id=request_id,
                )
            return self._decision(
                ctx, proposed, None, Outcome.ASK, CheckStep.APPROVAL,
                _say("A person must approve this first.", "يجب أن يعتمد شخص هذا أولا."), (),
            )
        try:
            stored = await self._value(
                ctx, "select kazsocial_action_visibility(%s)", (proposed.action,),
            )
        except _NoDatabase:
            return self._deny(ctx, proposed, None, CheckStep.APPROVAL, *_NO_DATABASE)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.APPROVAL,
                "The action's visibility could not be read.", "تعذّر قراءة ظهور الإجراء.",
            )
        if stored not in ("public", "private"):
            return self._deny(
                ctx, proposed, None, CheckStep.APPROVAL,
                "The action's visibility is unknown.", "ظهور الإجراء غير معروف.",
            )
        if stored != visibility:
            return self._deny(
                ctx, proposed, None, CheckStep.APPROVAL,
                "The stored visibility does not match the registry.",
                "الظهور المخزّن لا يطابق السجل.",
            )
        # A public and a private action each have their own setting, read the
        # same way. A setting that is not there is never a permission.
        key, name, ar_name = _APPROVAL_SETTINGS[stored]
        try:
            setting = await self._setting(ctx, key)
        except _NoDatabase:
            return self._deny(ctx, proposed, None, CheckStep.APPROVAL, *_NO_DATABASE)
        except Exception:
            return self._unread(
                ctx, proposed, None, CheckStep.APPROVAL,
                f"{name} approval could not be read.", f"تعذّر قراءة اعتماد {ar_name}.",
            )
        if setting is None:
            return self._deny(
                ctx, proposed, None, CheckStep.APPROVAL,
                f"{name} approval is not set.", f"اعتماد {ar_name} غير مضبوط.",
            )
        if setting == "none":
            return None
        if setting == "required":
            try:
                request_id = await self._permitting_request(
                    ctx, proposed, approval_policy_id,
                )
            except _NoDatabase:
                return self._deny(ctx, proposed, None, CheckStep.APPROVAL, *_NO_DATABASE)
            except Exception:
                return self._unread(
                    ctx, proposed, None, CheckStep.APPROVAL,
                    "The approval could not be read.", "تعذّر قراءة الاعتماد.",
                )
            if request_id is not None:
                return self._decision(
                    ctx, proposed, None, Outcome.ALLOW, None, None, (),
                    approval_request_id=request_id,
                )
            return self._decision(
                ctx, proposed, None, Outcome.ASK, CheckStep.APPROVAL,
                _say("A person must approve this first.", "يجب أن يعتمد شخص هذا أولا."), (),
            )
        return self._deny(
            ctx, proposed, None, CheckStep.APPROVAL,
            f"{name} approval is not a known value.", f"قيمة اعتماد {ar_name} غير معروفة.",
        )

    async def _unvoted(self, ctx: Context, request_id) -> bool:
        """True for a request approved with no vote that no send has claimed."""
        return await self._value(
            ctx,
            "select count(*) from approval_requests where id = %s and status = 'approved' "
            "and required_approvals = 0 and claimed_at is null and executed_at is null",
            (request_id,),
        ) == 1

    async def _ask_a_person(
        self, ctx: Context, request_id, proposed: ProposedAction, draft_id, version: int,
        named_policy=None,
    ):
        """Supersede a request nobody voted on and open one a person must approve.

        None when the request is no longer such a one.
        """

        async def work(session):
            return await session.fetch_value(
                "update approval_requests set status = 'superseded' where id = %s "
                "and status = 'approved' and required_approvals = 0 "
                "and claimed_at is null and executed_at is null returning id",
                (request_id,),
            )

        if await self._database.transaction(ctx, work) is None:
            return None
        return await self._open_request(
            ctx, proposed, draft_id, version, named_policy, person_required=True,
        )

    async def _reask_after_rule_change(
        self, ctx: Context, request_id, proposed: ProposedAction, draft_id, version: int,
        named_policy=None,
    ):
        """Supersede an approved, unclaimed request whose rules moved and ask again.

        Unlike ``_ask_a_person`` the earlier request may carry a person's yes.
        That yes covered the moderation rules as they were when it was given,
        not a rule added afterwards, so the person decides the same words under
        the new rule. Only a request that has not been claimed or executed is
        replaced; a send already under way is settled by its journal instead.
        """

        async def work(session):
            return await session.fetch_value(
                "update approval_requests set status = 'superseded' where id = %s "
                "and status = 'approved' and claimed_at is null and executed_at is null "
                "returning id",
                (request_id,),
            )

        if await self._database.transaction(ctx, work) is None:
            return None
        return await self._open_request(
            ctx, proposed, draft_id, version, named_policy, person_required=True,
        )

    async def _open_request(
        self, ctx: Context, proposed: ProposedAction, draft_id, version: int, named_policy=None,
        *, person_required: bool = False,
    ):
        """Open one approval request for the live draft, or return the pending one.

        The policy is the named one when the flow requires it and it covers
        this account and workspace. Otherwise it is the most specific active
        policy for this action. Another account's policy is not a candidate.
        Two policies of equal specificity and priority refuse the request.
        The tally approves it, not this method. The insert is the claim: the
        unique index keeps one pending request for that binding, and a second
        insert returns the stored row.
        """
        account = await self._people.get_account(ctx, proposed.account_id)
        request_id = new_id()
        now = datetime.now(timezone.utc)
        summary = (
            "A private reply is waiting."
            if action_visibility(self._registries, proposed.action) == "private"
            else "A public reply is waiting."
        )
        kind, subject = (
            ("draft", draft_id) if proposed.interaction_id is None
            else ("thread", proposed.interaction_id)
        )
        asker, asked_by = "agent", None
        if proposed.subject_id is not None:
            # A member asks to remove what left: the request names them, and
            # a person always decides.
            kind, subject = "action", proposed.subject_id
            summary = "Delete this post. حذف هذا المنشور."
            asker, asked_by, person_required = "member", ctx.actor.id, True

        async def work(session):
            try:
                policy = await session.fetch_one(
                    "select policy_id as id, required_approvals, expires_after_s "
                    "from kazsocial_resolve_approval_policy(%s, %s, %s, %s, %s)",
                    (
                        ctx.tenant_id, proposed.action, proposed.account_id,
                        account.workspace_id, named_policy,
                    ),
                )
            except Exception as exc:
                if not _policy_scope_refused(exc):
                    raise
                raise PolicyRefused(
                    "The approval policy does not apply to this account. "
                    "سياسة الاعتماد لا تنطبق على هذا الحساب.",
                    policy_id="governor.approval",
                ) from exc
            required = 1 if policy is None else int(policy["required_approvals"])
            seconds = 86400 if policy is None else int(policy["expires_after_s"])
            policy_id = None if policy is None else policy["id"]
            if required == 0 and person_required:
                required = 1
            if required == 0 and await session.fetch_value(
                "select level from crisis_modes where workspace_id = %s",
                (account.workspace_id,),
            ) == CrisisLevel.WATCH.value:
                required = 1  # crisis watch: a person, whatever the policy says
            inserted = await session.fetch_one(
                "insert into approval_requests (id, tenant_id, policy_id, workspace_id, "
                "subject_type, subject_id, draft_id, draft_version, requested_by_kind, "
                "required_approvals, expires_at, summary, action, subject_digest, account_id, "
                "requested_by) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, draft_id, draft_version, subject_id, account_id, action) "
                "where status = 'pending' and executed_at is null "
                "do nothing returning id",
                (
                    request_id, ctx.tenant_id, policy_id, account.workspace_id,
                    kind, subject, draft_id, version, asker, required,
                    now + timedelta(seconds=seconds), summary,
                    proposed.action, content_digest(proposed.text), proposed.account_id,
                    asked_by,
                ),
            )
            if inserted is not None:
                return inserted["id"]
            existing = await session.fetch_one(
                "select id, policy_id from approval_requests "
                "where draft_id = %s and draft_version = %s "
                "and subject_id = %s and account_id = %s and action = %s "
                "and status = 'pending' and executed_at is null "
                "order by created_at, id limit 1",
                (
                    draft_id, version, subject, proposed.account_id, proposed.action,
                ),
            )
            if existing is None:
                raise ConfigError(
                    "The approval request was not stored. لم يُحفظ طلب الاعتماد.",
                )
            if policy_id is not None and str(existing["policy_id"]) != str(policy_id):
                # A request under another policy (or none) is not this flow's.
                # Close it and open the one the flow named.
                await session.execute(
                    "update approval_requests set status = 'superseded' "
                    "where id = %s and status = 'pending' and executed_at is null",
                    (existing["id"],),
                )
                inserted = await session.fetch_one(
                    "insert into approval_requests (id, tenant_id, policy_id, workspace_id, "
                    "subject_type, subject_id, draft_id, draft_version, requested_by_kind, "
                    "required_approvals, expires_at, summary, action, subject_digest, account_id, "
                    "requested_by) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (tenant_id, draft_id, draft_version, subject_id, account_id, action) "
                    "where status = 'pending' and executed_at is null "
                    "do nothing returning id",
                    (
                        request_id, ctx.tenant_id, policy_id, account.workspace_id,
                        kind, subject, draft_id, version, asker, required,
                        now + timedelta(seconds=seconds), summary,
                        proposed.action, content_digest(proposed.text), proposed.account_id,
                    asked_by,
                    ),
                )
                if inserted is None:
                    raise ConfigError(
                        "The approval request was not stored. لم يُحفظ طلب الاعتماد.",
                    )
                return inserted["id"]
            return existing["id"]

        return await self._database.transaction(ctx, work)

    async def _mark_executed(self, ctx: Context, request_id) -> None:
        """Record that the approved request's action ran. A refused or unknown send does not."""

        async def work(session):
            await session.execute(
                "update approval_requests set executed_at = now() where id = %s and executed_at is null",
                (request_id,),
            )

        await self._database.transaction(ctx, work)

    async def save_circuit(self, ctx: Context, circuit: Circuit) -> CircuitId:
        """Add or change a circuit; the change is audited. It counts from the next check,
        and a send already decided is checked again before it leaves.

        Returns the stored row's id: an account and use keep their first one.
        """
        ctx.require("settings.manage")
        refused = await self._circuit_limit(ctx, circuit)
        if refused is not None:
            raise PolicyRefused(f"{refused.en} {refused.ar}", policy_id="governor.circuit.default")
        return await self._circuits.save_circuit(ctx, circuit)

    async def circuits(
        self, ctx: Context, account_id=None, workspace_id=None,
    ) -> tuple[Circuit, ...]:
        """The circuits of one account, of a workspace's accounts, or of the organisation."""
        ctx.require("settings.view")
        if account_id is not None:
            return await self._circuits.circuits(ctx, account_id)
        found: list[Circuit] = []
        for account in await self._people.accounts(ctx, workspace_id, None):
            found.extend(await self._circuits.circuits(ctx, account.id))
        return tuple(found)

    async def preview_circuit(self, ctx: Context, circuit: Circuit) -> CircuitChange:
        """What saving this circuit changes, in words, and why it would be refused."""
        ctx.require("settings.view")
        old = next((
            item for item in await self._circuits.circuits(ctx, circuit.account_id)
            if item.use is circuit.use and not item.archived), None)
        return CircuitChange(
            circuit_lines(old, circuit), await self._circuit_limit(ctx, circuit))

    async def set_circuit_mode(
        self, ctx: Context, account_id, use: UseKind, mode: CircuitMode,
    ) -> CircuitId:
        """Open, only a list, or closed; the rest of the circuit stays."""
        ctx.require("settings.manage")
        old = next((
            item for item in await self._circuits.circuits(ctx, account_id)
            if item.use is use), None)
        circuit = Circuit(id=new_id(), account_id=account_id, use=use, mode=mode) if old is None else (
            replace(old, mode=mode, archived=False))
        return await self.save_circuit(ctx, circuit)

    async def _circuit_limit(self, ctx: Context, circuit: Circuit) -> Bilingual | None:
        """An open circuit is refused where the default is not open: the limit a profile sets.

        Floors are not asked here: no circuit lifts one, their step runs first.
        """
        if circuit.mode is not CircuitMode.OPEN or circuit.archived:
            return None
        try:
            default = await self._setting(ctx, "governor.circuit.default")
        except Exception:
            return _say(
                "The default circuit could not be read.", "تعذّرت قراءة الدائرة الافتراضية.")
        if default in (None, CircuitMode.OPEN.value):
            return None
        return _say(
            "The organisation's default does not let everyone in. Name who may, or change "
            "the default first.",
            "الوضع الافتراضي للجهة لا يسمح للجميع. سمِّ من يُسمح له أو غيّر الوضع الافتراضي أولا.")

    async def _open_circuit(
        self, ctx: Context, proposed: ProposedAction, use: UseKind, circuit: Circuit | None,
        sent_as=None,
    ) -> Decision | None:
        listed = await self._blocked(ctx, proposed)
        if listed is None:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The blocklist could not be read.", "تعذّر قراءة قائمة الحظر.",
            )
        if listed == "deny":
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "This person is on the blocklist.", "هذا الشخص في قائمة الحظر.",
            )
        # A list that asks for review ends nothing: the other limits still refuse.
        review = None if listed != "ask" else self._decision(
            ctx, proposed, use, Outcome.ASK, CheckStep.CIRCUIT,
            _say("A review list needs a person.", "قائمة المراجعة تحتاج إلى شخص."), (),
        )
        limit = None if circuit is None else circuit.per_person_per_day
        if limit is None:
            return review
        if proposed.person_id is None:
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The daily limit could not be read.", "تعذّر قراءة الحد اليومي.",
            )
        count = await self._asks_today(
            ctx, proposed.person_id, sent_as, proposed.interaction_id,
        )
        if count is None:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The daily limit could not be read.", "تعذّر قراءة الحد اليومي.",
            )
        if count >= limit:
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "This person is past the daily limit.", "تجاوز هذا الشخص الحد اليومي.",
            )
        return review

    async def _named_circuit(
        self, ctx: Context, proposed: ProposedAction, use: UseKind, circuit: Circuit | None, mode: str,
        asked_by=None,
    ) -> Decision | None:
        people = () if circuit is None else circuit.allowed_people
        tags = () if circuit is None else circuit.allowed_tags
        lists = () if circuit is None else circuit.allowed_lists
        members = True if circuit is None else circuit.members_allowed
        if proposed.person_id is not None and proposed.person_id in people:
            return None
        person_tags = await self._tags(ctx, proposed.person_id) if tags else ()
        if tags and person_tags is None:
            return self._unread(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The person's groups could not be read.", "تعذّر قراءة مجموعات الشخص.",
            )
        if person_tags and set(person_tags) & set(tags):
            return None
        if mode == CircuitMode.CLOSED.value and members:
            member = ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else asked_by
            if member is not None:
                # The member who sends or asked, while they are still an active
                # one: a context names who they were, not what they are now.
                try:
                    active = await self._value(
                        ctx, "select kazsocial_member_active(%s, %s)", (ctx.tenant_id, member),
                    )
                except Exception:
                    return self._unread(
                        ctx, proposed, use, CheckStep.CIRCUIT,
                        "The member who asked could not be read.", "تعذّر قراءة العضو الطالب.",
                    )
                if active is True:
                    return None
        if lists:
            return self._deny(
                ctx, proposed, use, CheckStep.CIRCUIT,
                "The network list could not be read.", "تعذّر قراءة قائمة الشبكة.",
            )
        return self._deny(
            ctx, proposed, use, CheckStep.CIRCUIT,
            "This person is outside the circuit.", "هذا الشخص خارج الدائرة.",
        )

    async def _blocked(self, ctx: Context, proposed: ProposedAction) -> str | None:
        """``deny``, ``ask`` or ``allow`` by the matching lists' own actions. None: unread."""
        external = None
        if proposed.person_id is not None:
            try:
                person = await self._people.get_person(ctx, proposed.person_id)
                external = person.external_user_id
            except Exception:
                return None
        try:
            hits = await self._moderation.match_blocklists(
                ctx, fold(proposed.text or ""), external, (),
            )
            if not hits:
                return "allow"
            actions = {item.id: item.action for item in await self._moderation.blocklists(ctx)}
        except Exception:
            return None
        # A list that is not found refuses: what it asks for is not known.
        found = {actions.get(hit.list_id, ModerationAction.BLOCK) for hit in hits}
        if found & {ModerationAction.BLOCK, ModerationAction.IGNORE}:
            return "deny"
        return "ask" if ModerationAction.REQUIRE_APPROVAL in found else "allow"

    async def _tags(self, ctx: Context, person_id) -> tuple[str, ...] | None:
        if person_id is None:
            return ()
        try:
            person = await self._people.get_person(ctx, person_id)
        except Exception:
            return None
        return tuple(person.tags)

    async def _asks_today(
        self, ctx: Context, person_id, before=None, interaction_id=None,
    ) -> int | None:
        """How many other interactions of this person were allowed in the last day.

        An interaction counts once, however often it was tried, and the one
        being decided does not count against itself. A decision that names no
        interaction counts by itself.
        """
        query = (
            "select count(distinct coalesce(interaction_id, id)) from governor_decisions "
            "where person_id = %s and outcome = 'allow' "
            "and decided_at >= now() - interval '1 day' "
            "and (%s::uuid is null or interaction_id is distinct from %s::uuid)"
        )
        args: tuple = (person_id, interaction_id, interaction_id)
        if before is not None:
            query += (
                " and id <> %s and decided_at <= "
                "(select decided_at from governor_decisions where id = %s)"
            )
            args += (before, before)
        try:
            found = await self._value(ctx, query, args)
        except Exception:
            return None
        if found is None:
            return None
        return int(found)

    def _network_for(self, network_id: str):
        """The account's adapter when a registry was given. One adapter is the step 9 path."""
        if self._adapters is not None:
            return self._adapters.network(network_id)
        return self._network

    def _network_title(self, network_id: str):
        registries = self._registries
        if registries is None or not hasattr(registries, "get"):
            return None
        try:
            found = registries.get(RegistryKind.NETWORKS, network_id)
        except (KeyError, TypeError):
            return None
        title = getattr(getattr(found, "value", None), "title", None)
        if title is None or not getattr(title, "en", "") or not getattr(title, "ar", ""):
            return None
        return title

    def _decision(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None, outcome: Outcome,
        step: CheckStep | None, reason: Bilingual | None, floors: tuple[str, ...],
        approval_request_id=None,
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
            approval_request_id=approval_request_id,
            floor_ids=floors,
            draft_id=proposed.draft_id,
            draft_version=proposed.draft_version,
            content_digest=content_digest(proposed.text) if proposed.draft_id is not None else "",
        )

    async def _permitting_request(
        self, ctx: Context, proposed: ProposedAction, policy_id=None,
        person_required: bool = False,
    ):
        """The approved request for this binding, under *policy_id* when one is named.

        A flow that names a policy is satisfied only by a request opened under
        that same policy. A request under another policy, or under none, is
        not a match.
        """
        if (
            proposed.draft_id is None
            or proposed.draft_version is None or not proposed.action
        ):
            return None
        digest = content_digest(proposed.text)
        match = _APPROVAL_MATCH
        if person_required:
            match += " and r.required_approvals > 0"
        args = list(_approval_args(proposed, digest))
        if policy_id is not None:
            match += " and r.policy_id = %s"
            args.append(policy_id)

        async def work(session):
            rows = await session.fetch_all(
                "select r.id from approval_requests r "
                "where " + match + " order by r.created_at",
                tuple(args),
            )
            return [row["id"] for row in rows]

        for request_id in await self._database.transaction(ctx, work):
            if await self._request_permits(ctx, request_id):
                return request_id
        return None

    async def _claim_approval(self, ctx: Context, decision: Decision) -> bool:
        """Claim this approval for this draft. A second claim, or a different draft, gets nothing.

        The claim is ``claimed_at``, not ``executed_at``: the action has not run
        yet, and a refused or unknown send must not look done.
        """
        if (
            decision.approval_request_id is None
            or decision.draft_id is None or decision.draft_version is None
            or not decision.content_digest or not decision.action
        ):
            return False

        async def work(session):
            row = await session.fetch_one(
                "update approval_requests r set claimed_at = now() "
                "where r.id = %s and r.tenant_id = %s and "
                # A deletion's request is about its publication, which the
                # decision does not carry: ``decide`` matched it by id.
                + (_APPROVAL_MATCH.replace("r.subject_id = %s", "r.subject_id <> %s")
                   if decision.action == _DELETE else _APPROVAL_MATCH)
                + " and kazsocial_request_permits(r.tenant_id, r.id) returning r.id",
                (
                    decision.approval_request_id, ctx.tenant_id,
                    decision.interaction_id or decision.draft_id, decision.draft_id,
                    decision.draft_version, decision.content_digest, decision.action,
                    decision.account_id, decision.action,
                ),
            )
            return row is not None

        return bool(await self._database.transaction(ctx, work))

    def _deny(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None, step: CheckStep,
        en: str, ar: str,
    ) -> Decision:
        return self._decision(ctx, proposed, use, Outcome.DENY, step, _say(en, ar), ())

    def _unread(
        self, ctx: Context, proposed: ProposedAction, use: UseKind | None, step: CheckStep,
        en: str, ar: str,
    ) -> Decision:
        """A deny because a read failed. It permits nothing, and it is not a no."""
        return replace(self._deny(ctx, proposed, use, step, en, ar), unread=True)

    async def _option_enabled(self, ctx: Context, option_id: str):
        found = await self._value(ctx, "select kazsocial_option_enabled(%s, %s)", (ctx.tenant_id, option_id))
        if found is True or found is False:
            return found
        return None

    async def _setting(self, ctx: Context, key: str) -> str | None:
        found = await self._value(
            ctx, "select kazsocial_tenant_setting_text(%s, %s)", (ctx.tenant_id, key),
        )
        return None if found is None else str(found)

    async def _flag(self, ctx: Context, sql: str, args: tuple) -> bool | None:
        found = await self._value(ctx, sql, args)
        if found is True or found is False:
            return found
        return None

    async def _request_permits(self, ctx: Context, request_id) -> bool:
        """A read that fails raises: it is not a withdrawn approval."""
        if self._database is None:
            return False
        found = await self._value(
            ctx, "select kazsocial_request_permits(%s, %s)", (ctx.tenant_id, request_id),
        )
        return bool(found)

    async def _a_person_approved(self, ctx: Context, request_id) -> bool:
        """False for a request a policy approved with no vote. A failed read raises."""
        return await self._value(
            ctx, "select required_approvals > 0 from approval_requests where id = %s",
            (request_id,),
        ) is True

    async def _moderation_basis_changed(self, ctx: Context, request_id) -> bool:
        """Whether outgoing moderation rules moved after this request's last yes.

        The comparison is with the newest ``approve`` decision on the request,
        so a rule added while several approvers were still deciding is not
        treated as newer than the final yes. A store with no version read (the
        test stand-ins) cannot prove a change and answers False; the real
        Postgres store answers it. A failed read raises, so the caller fails
        closed and retries rather than sending.
        """
        version = getattr(self._moderation, "outgoing_rules_changed_at", None)
        if version is None or self._database is None:
            return False
        approved_at = await self._value(
            ctx,
            "select max(decided_at) from approval_decisions "
            "where tenant_id = %s and request_id = %s and decision = 'approve'",
            (ctx.tenant_id, request_id),
        )
        if approved_at is None:
            return False
        changed_at = await version(ctx)
        if changed_at is None:
            return False
        return changed_at > approved_at

    async def _value(self, ctx: Context, sql: str, args: tuple):
        if self._database is None:
            raise _NoDatabase()

        async def work(session):
            return await session.fetch_value(sql, args)

        return await self._database.transaction(ctx, work)


@dataclass(frozen=True, slots=True)
class CircuitChange:
    """What saving a circuit would change, and why it would be refused."""

    lines: tuple[Bilingual, ...]
    refused: Bilingual | None = None


_MODE_WORDS = {
    CircuitMode.OPEN: ("everyone", "الجميع"),
    CircuitMode.ALLOWLIST: ("only those named", "من سُمّوا فقط"),
    CircuitMode.CLOSED: ("closed to the public", "مغلقة أمام العموم"),
}
_TRUST = {
    TrustLevel.DRAFT_ONLY: ("drafts only", "مسودات فقط"),
    TrustLevel.ASK_FIRST: ("asks first", "يستأذن أولا"),
    TrustLevel.ON_ITS_OWN: ("acts on its own", "يعمل وحده"),
}


def circuit_lines(old: Circuit | None, new: Circuit) -> tuple[Bilingual, ...]:
    """Each difference between the stored circuit and the new one, in both languages."""
    lines = []
    if old is None:
        lines.append(_say("A new circuit for this use.", "دائرة جديدة لهذا الاستخدام."))
    if new.archived:
        return (*lines, _say(
            "The circuit is put away: the organisation's default applies.",
            "تُحفظ الدائرة جانبا ويسري الوضع الافتراضي للجهة."))
    if old is None or old.mode is not new.mode:
        en, ar = _MODE_WORDS[new.mode]
        lines.append(_say(f"Who may use it: {en}.", f"من يستخدمها: {ar}."))
    if old is None or old.trust is not new.trust:
        en, ar = _TRUST[new.trust]
        lines.append(_say(f"Trust: {en}.", f"الثقة: {ar}."))
    if old is None or set(old.allowed_people) != set(new.allowed_people):
        count = len(new.allowed_people)
        lines.append(_say(f"Named people: {count}.", f"الأشخاص المسمّون: {count}."))
    if old is None or set(old.allowed_tags) != set(new.allowed_tags):
        names = ", ".join(new.allowed_tags) or "-"
        lines.append(_say(f"Groups: {names}.", f"المجموعات: {names}."))
    if new.allowed_lists and (old is None or old.allowed_lists != new.allowed_lists):
        lines.append(_say(
            "Network lists are not read yet: they let nobody in.",
            "قوائم الشبكة لا تُقرأ بعد، فلا تُدخل أحدا."))
    if old is None or old.members_allowed != new.members_allowed:
        lines.append(
            _say("Members may use it when it is closed.", "للأعضاء استخدامها وهي مغلقة.")
            if new.members_allowed else
            _say("Members may not use it when it is closed.", "ليس للأعضاء استخدامها وهي مغلقة."))
    if old is None or old.per_person_per_day != new.per_person_per_day:
        most = new.per_person_per_day
        lines.append(
            _say("No daily limit for a person.", "لا حد يومي للشخص.") if most is None
            else _say(f"A person a day: {most}.", f"لكل شخص في اليوم: {most}."))
    if old is None or old.closed_response is not new.closed_response:
        lines.append(
            _say("Others get no answer.", "لا يُجاب غيرهم.")
            if new.closed_response is ClosedResponse.SILENCE
            else _say("Others get a polite refusal.", "يُعتذر لغيرهم بلطف."))
    return tuple(lines) or (_say("Nothing changes.", "لا يتغيّر شيء."),)


def _cap_set(caps) -> bool:
    if caps is None:
        return False
    limits = (
        caps.posts_per_hour, caps.posts_per_day, caps.replies_per_hour,
        caps.replies_per_day, caps.dms_per_day,
    )
    return any(item is not None for item in limits) or caps.min_gap_minutes > 0


def _quiet(rows, account_id, now: datetime) -> str:
    """``allow``, ``hold``, ``deny`` or ``unread`` when a clock cannot be read.

    Every rule that applies is asked: one that refuses wins over one that holds,
    whichever comes first.
    """
    found = "allow"
    for quiet in rows:
        if getattr(quiet, "archived", False):
            continue
        if quiet.account_id is not None and quiet.account_id != account_id:
            continue
        inside = _inside(quiet, now)
        if inside is None:
            return "unread"
        if not inside:
            continue
        if quiet.action is not QuietAction.HOLD:
            found = "deny"
        elif found == "allow":
            found = "hold"
    return found


def _quiet_ends(rows, account_id, now: datetime) -> datetime:
    """When the last of the holding quiet hours that cover *now* ends."""
    return max(
        _ends(quiet, now) for quiet in rows
        if not (
            getattr(quiet, "archived", False) or quiet.action is not QuietAction.HOLD
            or (quiet.account_id is not None and quiet.account_id != account_id)
            or _inside(quiet, now) is not True
        )
    )


def _ends(quiet, now: datetime) -> datetime:
    """The first moment after *now* at which ``_inside`` says the rule is over.

    That is at its end by the wall clock, on either pass of a repeated hour, or
    at a change of the clock that jumps over the end.
    """
    zone = ZoneInfo(quiet.time_zone)
    today = now.astimezone(zone).date()
    wall = quiet.end.replace(tzinfo=None)
    moments = [
        datetime.combine(today + timedelta(days=day), wall.replace(fold=fold), tzinfo=zone)
        .astimezone(timezone.utc)
        for day in (0, 1, 2) for fold in (0, 1)
    ]
    moments += _clock_changes(zone, now, now + timedelta(days=2))
    return min(item for item in moments if item > now and _inside(quiet, item) is False)


def _clock_changes(zone: ZoneInfo, start: datetime, end: datetime) -> list[datetime]:
    """The moments between *start* and *end* at which *zone* moves its clock."""
    def offset(moment: datetime):
        return moment.astimezone(zone).utcoffset()

    found = []
    low = start.astimezone(timezone.utc).replace(microsecond=0)
    while low < end:
        high = low + timedelta(hours=1)
        if offset(low) != offset(high):
            before, after = low, high
            while after - before > timedelta(seconds=1):
                middle = before + timedelta(seconds=(after - before) // timedelta(seconds=2))
                before, after = (
                    (middle, after) if offset(middle) == offset(low) else (before, middle)
                )
            found.append(after)
        low = high
    return found


def _inside(quiet, now: datetime) -> bool | None:
    """Whether *now* is in the rule. A night belongs to the weekday it began on."""
    try:
        local = now.astimezone(ZoneInfo(quiet.time_zone))
    except Exception:
        return None
    day = local.weekday()
    current = local.timetz().replace(tzinfo=None, fold=0)
    start, end = quiet.start, quiet.end
    if start <= end:
        return day in quiet.weekdays and start <= current < end
    if current >= start:
        return day in quiet.weekdays
    return current < end and (day - 1) % 7 in quiet.weekdays
