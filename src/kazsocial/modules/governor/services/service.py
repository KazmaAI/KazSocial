"""Asking for approval, taking decisions and keeping requests moving.

One rule says who may decide a request (:meth:`ApprovalService.approvers`),
and every surface (a chat card, the web app, an email link, the API, an
outside system) asks it. The person who asked never decides their own
request, a decision is taken once, and a draft that changed after it was
submitted supersedes the request instead of being published as approved.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import (
    ConfigError, NotPermitted, NotWired, PolicyRefused, not_wired,
)
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId, WorkspaceId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId, ConversationStorePort, DraftId, DraftVersion, Visibility, content_digest,
    utf16_units,
)
from kazsocial.modules.governor.ports import (
    ApprovalBridgePort,
    ApprovalPolicy,
    ApprovalRequest,
    ApprovalRequestId,
    ApprovalStore,
    BridgeTicket,
    CommentId,
    DecisionKind,
    DecisionSurface,
    Delegation,
    DraftComment,
    RequestQuery,
    RequestStatus,
    RiskLevel,
)
from kazsocial.modules.governor.services.decide import _policy_scope_refused
from kazsocial.modules.tenancy.ports import PolicyEnginePort, RoleStore


@dataclass(frozen=True, slots=True)
class ApprovalRoute:
    """What a policy says about an action: go ahead, ask, or refuse."""

    needs_approval: bool
    policy: ApprovalPolicy | None = None
    auto_approved_by_rule: bool = False
    refused_reason: str = ""


_NOT_FOUND = "No such request. لا يوجد هذا الطلب."
_MAY_NOT = "You may not decide this request. لا يمكنك البتّ في هذا الطلب."
_ALREADY = "You have already decided this request. سبق أن بتَّت في هذا الطلب."
_CLOSED = "This request is closed. أُغلق هذا الطلب."
_CHANGED = (
    "These words changed since you saw them. Read the request again. "
    "تغيّر هذا النص منذ قرأته. اقرأ الطلب من جديد."
)
_CONFIRM = (
    "You wrote these words. Confirm them once more to approve them yourself. "
    "أنت كتبت هذا النص. أكِّده مرة أخرى لتعتمده بنفسك."
)
_OWN = "the member may not approve their own request"
_GONE = "The words of this draft were erased. مُحيت كلمات هذه المسودة."
_TOO_LONG = "The text is longer than the network takes. النص أطول مما تقبله الشبكة."
_REQUEST = (
    "r.id, r.action, r.subject_type, r.subject_id, r.summary, r.status, r.created_at, "
    "r.policy_id, r.workspace_id, r.requested_by, r.expires_at, r.subject_digest, "
    "r.draft_id, r.draft_version, kazsocial_draft_account(r.tenant_id, r.draft_id) as account"
)


@dataclass(frozen=True, slots=True)
class ApprovalView:
    """One request with what a person needs to answer it."""

    request: ApprovalRequest
    draft_id: DraftId
    #: The version the request asks about, and the one the draft is on now.
    asked_version: int
    current_version: int
    versions: tuple[DraftVersion, ...]
    can_decide: bool
    can_edit: bool
    #: Why a person is asked, as the governor recorded it. None: it recorded nothing.
    why: Bilingual | None = None
    #: They wrote it and nobody else may decide: a yes repeats the exact words.
    own_words: bool = False


async def _why(session, ctx: Context, draft_id, version: int) -> Bilingual | None:
    """The check's own reason for these words; the approval step's general one last."""
    row = await session.fetch_one(
        "select reason_en, reason_ar from governor_decisions where tenant_id = %s "
        "and draft_id = %s and draft_version = %s and outcome = 'ask' "
        "and reason_en <> '' and reason_ar <> '' "
        "order by (step = 'approval'), decided_at desc limit 1",
        (ctx.tenant_id, draft_id, version),
    )
    return None if row is None else Bilingual(row["reason_en"], row["reason_ar"])


def _request(row) -> ApprovalRequest:
    """The table keeps no risk, so it is never reported as low."""
    return ApprovalRequest(
        id=row["id"], action=row["action"], subject_kind=row["subject_type"],
        subject_id=row["subject_id"], summary=row["summary"] or "", risk=RiskLevel.HIGH,
        status=RequestStatus(row["status"]), created_at=row["created_at"],
        policy_id=row["policy_id"], workspace_id=row["workspace_id"],
        account_id=row["account"], requested_by=row["requested_by"],
        expires_at=row["expires_at"], subject_digest=row["subject_digest"],
    )


def _member(ctx: Context) -> MemberId:
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise PolicyRefused(
            "Only a signed-in member decides. لا يبتّ إلا عضو مسجَّل الدخول.",
            policy_id="approval.member",
        )
    return MemberId(ctx.actor.id)


class ApprovalService:
    """Routes actions to the people who must agree, and records what they decide."""

    def __init__(
        self,
        store: ApprovalStore,
        roles: RoleStore,
        engine: PolicyEnginePort,
        bridges: dict[str, ApprovalBridgePort],
        database=None,
        drafts: ConversationStorePort | None = None,
        revise: Callable[..., Awaitable[int | None]] | None = None,
        limit: Callable[..., Awaitable[int | None]] | None = None,
        length: Callable[..., Awaitable[int]] | None = None,
    ) -> None:
        self.store = store
        self.roles = roles
        self.engine = engine
        self.bridges = bridges
        self.database = database
        self.drafts = drafts
        #: ``(ctx, draft_id, expected_version, text, member_id)``, as the chat's edit uses.
        self.revise_words = revise
        #: ``(ctx, draft_id)``: the longest text the draft's network takes, or None.
        self.limit = limit
        #: ``(ctx, draft_id, text)``: that length in the network's units. None: UTF-16.
        self.length = length

    async def route(
        self,
        ctx: Context,
        action: str,
        account_id: ConnectedAccountId | None,
        risk: RiskLevel,
        template_id: UUID | None = None,
    ) -> ApprovalRoute:
        """Which policy applies to an action, and whether it may go ahead without a person."""
        not_wired("approvals.policy.match")

    async def assess_risk(self, ctx: Context, moderation_score: float, flags: frozenset[str]) -> RiskLevel:
        """Turn the moderation area's score and flags into a risk level, by the organisation's thresholds."""
        not_wired("approvals.risk")

    async def check_auto_approve(
        self, ctx: Context, policy: ApprovalPolicy, template_id: UUID | None
    ) -> bool:
        """Whether an auto-approve rule (an approved template, a low risk, a daily cap) covers the action."""
        not_wired("approvals.auto_approve")

    async def request(
        self,
        ctx: Context,
        action: str,
        subject_kind: str,
        subject_id: UUID,
        summary: str,
        risk: RiskLevel,
        account_id: ConnectedAccountId | None = None,
    ) -> ApprovalRequest:
        """A member asks for approval of a draft; the flow's own kind of request.

        The policy, the closing time, the one-pending rule and who may decide
        are the ones a flow's request has, and the member who asked never
        decides it. At least one person must agree, whatever the policy says.
        It waits in the approvers' web queue: no chat card is sent from here,
        and *summary* and *risk* are not stored, so no words are copied.
        A second ask for the same words returns the request already waiting.
        """
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise PolicyRefused(
                "Only a signed-in member asks here. لا يطلب هنا إلا عضو مسجَّل الدخول.",
                policy_id="approval.member",
            )
        member = MemberId(ctx.actor.id)
        database = self._store_of("approvals.request")
        if subject_kind != "draft":
            raise PolicyRefused(
                "Only a draft is asked about here. لا يُطلب هنا الاعتماد إلا لمسودة.",
                policy_id="approval.subject",
            )
        draft = await self.drafts.get_draft(ctx, DraftId(subject_id))
        account = await self.drafts.get_account(ctx, draft.account_id)
        workspace = account.workspace_id
        if (
            (account_id is not None and account_id != draft.account_id)
            or action != draft.action
            or (ctx.workspace_id is not None and ctx.workspace_id != workspace)
        ):
            raise PolicyRefused(_NOT_FOUND, policy_id="approval.not_found")
        interaction = None
        if draft.in_reply_to is not None:
            interaction = await self.drafts.get_interaction(ctx, draft.in_reply_to)

        async def rights(session):
            private = getattr(interaction, "visibility", None) is Visibility.PRIVATE or (
                await session.fetch_value("select kazsocial_action_visibility(%s)", (action,))
                != "public"
            )
            for permission in ("draft.edit", "dm.view") if private else ("draft.edit",):
                if await session.fetch_value(
                    "select kazsocial_member_may(%s, %s, %s, %s, %s, "
                    "kazsocial_workspace_org_unit(%s, %s))",
                    (ctx.tenant_id, member, permission, workspace, draft.account_id,
                     ctx.tenant_id, workspace),
                ) is not True:
                    raise NotPermitted(permission)
            return private

        private = await database.transaction(ctx, rights)
        versions = await self.drafts.versions(ctx, draft.id)
        text = next((v.text for v in versions if v.number == draft.current_version), "")
        if not text.strip() or getattr(interaction, "deleted_on_network_at", None) is not None:
            raise PolicyRefused(_GONE, policy_id="approval.source_erased")
        # A reply is about its message, as the flow's request is: the two never both wait.
        kind, about = (
            ("draft", draft.id) if draft.in_reply_to is None else ("thread", draft.in_reply_to)
        )
        binding = (draft.id, draft.current_version, about, draft.account_id, action)

        async def work(session):
            try:
                policy = await session.fetch_one(
                    "select policy_id as id, required_approvals, expires_after_s "
                    "from kazsocial_resolve_approval_policy(%s, %s, %s, %s, %s)",
                    (ctx.tenant_id, action, draft.account_id, workspace, None),
                )
            except Exception as exc:
                if not _policy_scope_refused(exc):
                    raise
                raise PolicyRefused(
                    "The approval policy does not apply to this account. "
                    "سياسة الاعتماد لا تنطبق على هذا الحساب.",
                    policy_id="governor.approval",
                ) from exc
            found = await session.fetch_one(
                "insert into approval_requests (id, tenant_id, policy_id, workspace_id, "
                "subject_type, subject_id, draft_id, draft_version, requested_by_kind, "
                "requested_by, required_approvals, expires_at, summary, action, "
                "subject_digest, account_id) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, draft_id, draft_version, subject_id, account_id, action) "
                "where status = 'pending' and executed_at is null "
                "do nothing returning id",
                (
                    new_id(), ctx.tenant_id, None if policy is None else policy["id"],
                    workspace, kind, about, draft.id, draft.current_version, "member", member,
                    1 if policy is None else max(1, int(policy["required_approvals"])),
                    datetime.now(timezone.utc) + timedelta(
                        seconds=86400 if policy is None else int(policy["expires_after_s"])),
                    "A private reply is waiting." if private else "A public reply is waiting.",
                    action, content_digest(text), draft.account_id,
                ),
            )
            if found is None:
                found = await session.fetch_one(
                    "select id from approval_requests where draft_id = %s and draft_version = %s "
                    "and subject_id = %s and account_id = %s and action = %s "
                    "and status = 'pending' and executed_at is null "
                    "order by created_at, id limit 1",
                    binding,
                )
                if found is None:
                    raise ConfigError("The approval request was not stored. لم يُحفظ طلب الاعتماد.")
            else:
                await session.execute(
                    "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
                    (ctx.tenant_id, "member", member, workspace, "approval.request",
                     "approval_request", str(found["id"]), "{}", ctx.trace_id),
                )
            return _request(await self._locked(session, ctx, found["id"], lock=False))

        return await database.transaction(ctx, work)

    async def approvers(self, ctx: Context, request_id: ApprovalRequestId) -> tuple[MemberId, ...]:
        """Who may decide a request now: the one answer every surface asks."""
        not_wired("approvals.approvers")

    async def decide(
        self,
        ctx: Context,
        request_id: ApprovalRequestId,
        kind: DecisionKind,
        surface: DecisionSurface,
        comment: str = "",
        *,
        seen_version: int | None = None,
        own_words: str = "",
    ) -> ApprovalRequest:
        """Approve or reject, once, the exact version that was seen.

        The database holds the rules and writes the audit line
        (``kazsocial_guard_approval_decision``, 0034). A chat card decides
        through its own row, not through here.

        Where the member who wrote the words is the only one who may decide,
        their yes counts once ``own_words`` repeats them exactly, on the web.
        """
        member = _member(ctx)
        if kind not in (DecisionKind.APPROVE, DecisionKind.REJECT):
            raise PolicyRefused(
                "Only approve or reject here. الاعتماد أو الرفض فقط هنا.",
                policy_id="approval.kind",
            )
        if surface is DecisionSurface.CHAT_CARD:
            raise PolicyRefused(_MAY_NOT, policy_id="approval.surface")

        async def work(session):
            row = await self._locked(session, ctx, request_id)
            if seen_version is None or seen_version != row["draft_version"]:
                raise PolicyRefused(_CHANGED, policy_id="approval.version")
            blocked = await session.fetch_value(
                "select kazsocial_approval_refusal(%s, %s, %s)",
                (ctx.tenant_id, member, request_id),
            )
            confirmed = (
                str(blocked) == _OWN and kind is DecisionKind.APPROVE
                and surface is DecisionSurface.WEB
                and await session.fetch_value(
                    "select kazsocial_own_words_block(%s, %s, %s)",
                    (ctx.tenant_id, member, request_id),
                ) is None
            )
            if confirmed:
                if not own_words:
                    raise PolicyRefused(_CONFIRM, policy_id="approval.own_words")
                shown = next((
                    item.text for item in await self.drafts.versions(ctx, DraftId(row["draft_id"]))
                    if item.number == seen_version), None)
                if own_words != shown:
                    raise PolicyRefused(_CHANGED, policy_id="approval.version")
            elif blocked is not None:
                raise PolicyRefused(
                    {"already decided": _ALREADY, "the request is closed": _CLOSED,
                     "the request has expired": _CLOSED}.get(str(blocked), _MAY_NOT),
                    policy_id="approval.member",
                )
            if row["draft_version"] != await session.fetch_value(
                "select kazsocial_draft_version(%s, %s)", (ctx.tenant_id, row["draft_id"]),
            ):
                raise PolicyRefused(_CHANGED, policy_id="approval.version")
            await session.execute(
                "insert into approval_decisions (id, tenant_id, request_id, decided_by, "
                "decision, channel, comment, draft_version, own_words) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, request_id, member, kind.value, surface.value,
                 comment or None, seen_version, confirmed),
            )
            return _request(await self._locked(session, ctx, request_id))

        return await self._store_of("approvals.decide").transaction(ctx, work)

    async def read(self, ctx: Context, request_id: ApprovalRequestId) -> ApprovalView:
        """One request with its draft's versions, for who may see or decide it."""
        member = _member(ctx)
        database = self._store_of("approvals.read")

        async def work(session):
            row = await self._locked(session, ctx, request_id, lock=False)
            seen = await session.fetch_one(
                "select kazsocial_approval_refusal(%s, %s, %s) as refusal, "
                "kazsocial_may_edit_request(%s, %s, %s, %s) as edit, "
                "kazsocial_own_words_block(%s, %s, %s) is null as own, "
                "kazsocial_member_may(%s, %s, 'approval.view', %s, %s, "
                "kazsocial_workspace_org_unit(%s, %s)) as view",
                (ctx.tenant_id, member, request_id,
                 ctx.tenant_id, member, request_id, row["draft_id"],
                 ctx.tenant_id, member, request_id,
                 ctx.tenant_id, member, row["workspace_id"], row["account"],
                 ctx.tenant_id, row["workspace_id"]),
            )
            return row, seen, await _why(session, ctx, row["draft_id"], row["draft_version"])

        row, seen, why = await database.transaction(ctx, work)
        own = seen["refusal"] == _OWN and seen["own"] is True
        can_decide = seen["refusal"] is None or own
        if not (can_decide or seen["view"]):
            raise PolicyRefused(_NOT_FOUND, policy_id="approval.not_found")
        draft_id = DraftId(row["draft_id"])
        draft = await self.drafts.get_draft(ctx, draft_id)
        return ApprovalView(
            request=_request(row), draft_id=draft_id, asked_version=row["draft_version"],
            current_version=draft.current_version,
            versions=tuple(await self.drafts.versions(ctx, draft_id)),
            can_decide=can_decide, can_edit=bool(seen["edit"]), why=why, own_words=own,
        )

    async def revise(
        self, ctx: Context, draft_id: DraftId, text: str, *, expected_version: int,
    ) -> int:
        """New words for a draft that waits for approval; the new version's number.

        The old request and its cards close, and the new words are asked about
        again. Nothing is approved here.
        """
        member = _member(ctx)
        database = self._store_of("approvals.edit")
        if self.revise_words is None:
            raise NotWired("approvals.edit")

        async def work(session):
            request = await session.fetch_value(
                "select id from approval_requests where tenant_id = %s and draft_id = %s "
                "and status = 'pending' order by created_at limit 1",
                (ctx.tenant_id, draft_id),
            )
            return request is not None and await session.fetch_value(
                "select kazsocial_may_edit_request(%s, %s, %s, %s)",
                (ctx.tenant_id, member, request, draft_id),
            ) is True

        if await database.transaction(ctx, work) is not True:
            raise PolicyRefused(
                "You may not edit these words. لا يمكنك تعديل هذا النص.", policy_id="approval.edit",
            )
        longest = None if self.limit is None else await self.limit(ctx, draft_id)
        if self.length is None:
            units = utf16_units(text)
        else:
            units = await self.length(ctx, draft_id, text)
        if longest is not None and units > longest:
            raise PolicyRefused(_TOO_LONG, policy_id="approval.edit.length")
        number = await self.revise_words(ctx, draft_id, expected_version, text, member)
        if number is None:
            raise PolicyRefused(_CHANGED, policy_id="approval.version")
        return number

    def _store_of(self, option_id: str):
        if self.database is None or self.drafts is None:
            raise NotWired(option_id)
        return self.database

    async def _locked(self, session, ctx: Context, request_id, *, lock: bool = True):
        """The request about a draft, held until the transaction ends when *lock*."""
        row = await session.fetch_one(
            f"select {_REQUEST} from approval_requests r where r.tenant_id = %s and r.id = %s "
            + ("for update of r" if lock else ""),
            (ctx.tenant_id, request_id),
        )
        if row is None or row["draft_id"] is None:
            raise PolicyRefused(_NOT_FOUND, policy_id="approval.not_found")
        return row

    async def edit_and_approve(
        self, ctx: Context, request_id: ApprovalRequestId, edited_text: str, surface: DecisionSurface
    ) -> ApprovalRequest:
        """Correct the draft and approve it in one step; the edit is kept as a new draft version."""
        not_wired("approvals.edit_before_approve")

    async def request_changes(
        self, ctx: Context, request_id: ApprovalRequestId, comment: str
    ) -> ApprovalRequest:
        """Send the draft back to its author with a comment."""
        not_wired("approvals.request_changes")

    async def decide_by_email_link(self, ctx: Context, token: str, kind: DecisionKind) -> ApprovalRequest:
        """A decision from a signed, single-use link in an approval email (it asks to confirm first).

        The API checks the token and builds the organisation's context from it before this is called.
        """
        not_wired("approvals.surface.email_link")

    async def cancel(self, ctx: Context, request_id: ApprovalRequestId, reason: str) -> ApprovalRequest:
        """Withdraw a request; its cards are updated everywhere."""
        not_wired("approvals.cancel")

    async def supersede_on_change(self, ctx: Context, subject_kind: str, subject_id: UUID) -> int:
        """Supersede pending requests whose subject changed after they were asked."""
        not_wired("approvals.supersede")

    async def comment(
        self, ctx: Context, request_id: ApprovalRequestId, text: str, span: tuple[int, int] | None = None
    ) -> DraftComment:
        """Comment on a draft under review, optionally on one part of it."""
        not_wired("approvals.comments")

    async def resolve_comment(self, ctx: Context, comment_id: CommentId) -> None:
        """Mark a comment resolved."""
        not_wired("approvals.comments")

    async def queue(self, ctx: Context, page: PageRequest, query: RequestQuery) -> PageOf[ApprovalRequest]:
        """What waits for the member who asks: pending requests they may decide now."""
        member = _member(ctx)
        if query.status not in (None, RequestStatus.PENDING) or query.awaiting_member not in (None, member):
            raise PolicyRefused(
                "Only what waits for you is listed here. لا يُعرض هنا إلا ما ينتظرك.",
                policy_id="approval.queue",
            )
        database = self._store_of("approvals.queue")
        where = [
            "r.tenant_id = %s", "r.status = 'pending'", "r.draft_id is not null",
            "(kazsocial_approval_refusal(r.tenant_id, %s, r.id) is null "
            "or kazsocial_own_words_block(r.tenant_id, %s, r.id) is null)",
        ]
        values: list[object] = [ctx.tenant_id, member, member]
        for column, value in (
            ("r.workspace_id", query.workspace_id),
            ("kazsocial_draft_account(r.tenant_id, r.draft_id)", query.account_id),
            ("r.action", query.action),
        ):
            if value is not None:
                where.append(f"{column} = %s")
                values.append(value)
        if page.cursor is not None:
            try:
                at, found = page.cursor.split("|")
                position = (datetime.fromisoformat(at), UUID(found))
            except ValueError:
                raise ConfigError("That page cursor is not one. مؤشر الصفحة غير صالح.") from None
            where.append("(r.created_at, r.id) > (%s, %s)")
            values.extend(position)
        limit = max(1, min(page.limit, 200))

        async def work(session):
            return await session.fetch_all(
                f"select {_REQUEST} from approval_requests r where {' and '.join(where)} "
                "order by r.created_at, r.id limit %s",
                (*values, limit + 1),
            )

        rows = await database.transaction(ctx, work)
        kept = rows[:limit]
        cursor = f"{kept[-1]['created_at'].isoformat()}|{kept[-1]['id']}" if len(rows) > limit else None
        return PageOf(tuple(_request(row) for row in kept), cursor)

    async def expire_due(self, ctx: Context, now: datetime) -> int:
        """Expire, reject or escalate requests past their time, as each policy says."""
        not_wired("approvals.expiry")

    async def escalate(self, ctx: Context, request_id: ApprovalRequestId, reason: str) -> ApprovalRequest:
        """Send a request to the policy's escalation approvers."""
        not_wired("approvals.escalation")

    async def sla_alerts(self, ctx: Context, now: datetime) -> int:
        """Remind approvers, then their managers, when a step is past its SLA."""
        not_wired("approvals.sla_alerts")

    async def delegate(
        self, ctx: Context, to_member: MemberId, starts_at: datetime, ends_at: datetime, reason: str = ""
    ) -> Delegation:
        """Let someone decide in one's place for a time (out of office)."""
        not_wired("approvals.delegation")

    async def submit_to_bridge(
        self, ctx: Context, request_id: ApprovalRequestId, bridge: str
    ) -> BridgeTicket:
        """Mirror a request into an outside approval system and follow its decision."""
        not_wired("approvals.bridge")

    async def override(
        self, ctx: Context, request_id: ApprovalRequestId, kind: DecisionKind, reason: str
    ) -> ApprovalRequest:
        """An owner decides outside the chain in an emergency; recorded and announced to the approvers."""
        not_wired("approvals.override")
