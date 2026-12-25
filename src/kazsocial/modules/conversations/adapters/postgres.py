"""Conversations kept in Postgres.

The conv_* tables of this module, under row-level security; psycopg, imported inside methods.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.profiles.ports import operation_open
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    Conversation,
    ConversationId,
    ConversationStorePort,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    HandleRecord,
    IdentityLink,
    IdentityLinkId,
    InboxFilter,
    InboxItem,
    InboxItemId,
    InboxStatus,
    IntakeBatch,
    IntakeClaim,
    IntakeCursor,
    IntakeWorkStatus,
    Interaction,
    InteractionId,
    MessageTemplateId,
    MessageTemplateRecord,
    TemplateName,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    PlatformEvent,
    Publication,
    PublicationId,
    PublicationState,
    ReceivedInteraction,
    ReplyToken,
    SealedReplyToken,
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.conversations.adapters import store_accounts, store_sql, store_templates
from kazsocial.modules.effects.ports import EffectRecord


class PostgresConversationStore(Adapter, ConversationStorePort):
    """Conversations kept in Postgres. The Personal path's methods run; the rest raise NotWired."""

    option_id = "conversations.store.postgres"

    async def network_open(self, ctx: Context, module_id: str) -> bool:
        return await operation_open(self.config.get("database"), ctx, module_id)

    async def note_account_action(
        self, ctx: Context, permission: str, workspace_id: WorkspaceId, account_id: UUID | None,
        action: str,
    ) -> None:
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted(permission)

        async def work(session):
            await session.execute(
                "select kazsocial_note_action(%s, %s, %s, %s, %s, %s, %s, %s)",
                (ctx.tenant_id, ctx.actor.id, permission, workspace_id, action,
                 "network_account", None if account_id is None else str(account_id),
                 ctx.trace_id),
            )

        try:
            await self.config["database"].transaction(ctx, work)
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "42501":
                raise NotPermitted(permission) from None
            raise

    async def save_account(self, ctx: Context, account: ConnectedAccount) -> ConnectedAccountId:
        try:
            return await store_sql.save_account(self, ctx, account)
        except Exception as exc:
            # The database's trigger keeps one platform account to one organisation.
            constraint = getattr(getattr(exc, "diag", None), "constraint_name", None)
            if constraint == "conv_account_holders_one_idx":
                raise PolicyRefused(
                    "This platform account is already connected on this installation. "
                    "هذا الحساب على المنصة متصل بالفعل في هذا التثبيت.",
                    policy_id="conversations.account.held",
                ) from None
            if constraint == "conv_accounts_named":
                raise PolicyRefused(
                    "An account needs the platform's id. يحتاج الحساب إلى معرّفه على المنصة.",
                    policy_id="conversations.account.unnamed",
                ) from None
            raise

    async def get_account(self, ctx: Context, account_id: ConnectedAccountId) -> ConnectedAccount:
        return await store_sql.get_account(self, ctx, account_id)

    async def accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None, network: NetworkId | None,
        viewer: MemberId | None = None,
    ) -> tuple[ConnectedAccount, ...]:
        return await store_sql.accounts(self, ctx, workspace_id, network, viewer)

    async def set_account_status(
        self, ctx: Context, account_id: ConnectedAccountId, status: AccountStatus,
    ) -> None:
        self._not_wired()

    async def require_sign_in(
        self, ctx: Context, account_id: ConnectedAccountId, connected_at: datetime,
        *, withdrawn: bool = False,
    ) -> bool:
        return await store_sql.require_sign_in(
            self, ctx, account_id, connected_at, withdrawn=withdrawn)

    async def note_platform_said(
        self, ctx: Context, account_id: ConnectedAccountId,
        interaction_id: InteractionId | None = None,
    ) -> None:
        await store_sql.note_platform_said(self, ctx, account_id, interaction_id)

    async def apply_platform_notes(
        self, ctx: Context, account_id: ConnectedAccountId | None = None,
    ) -> int:
        return await store_sql.apply_platform_notes(self, ctx, account_id)

    async def erase_account(self, ctx: Context, account_id: ConnectedAccountId) -> int:
        return await store_sql.erase_account(self, ctx, account_id)

    async def erase_due(self, ctx: Context) -> int:
        return await store_sql.erase_due(self, ctx)

    async def clear_content_older_than(
        self, ctx: Context, network: str, age: timedelta,
    ) -> int:
        return await store_sql.clear_content_older_than(self, ctx, network, age)

    async def set_webhook_address(
        self, ctx: Context, account_id: ConnectedAccountId, digest: bytes | None,
    ) -> bytes | None:
        return await store_accounts.set_webhook_address(self, ctx, account_id, digest)

    async def accounts_at_webhook(
        self, ctx: Context, digest: bytes,
    ) -> tuple[ConnectedAccount, ...]:
        return await store_accounts.accounts_at_webhook(self, ctx, digest)

    async def record_template(
        self, ctx: Context, record: MessageTemplateRecord,
    ) -> MessageTemplateId:
        return await store_templates.record_template(self, ctx, record)

    async def get_template(
        self, ctx: Context, template_id: MessageTemplateId,
    ) -> MessageTemplateRecord:
        return await store_templates.get_template(self, ctx, template_id)

    async def template_name(
        self, ctx: Context, account_id: ConnectedAccountId, template_id: MessageTemplateId,
    ) -> TemplateName | None:
        return await store_templates.template_name(self, ctx, account_id, template_id)

    async def find_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> NetworkPerson | None:
        return await store_sql.find_person(self, ctx, account_id, external_user_id)

    async def upsert_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        return await store_sql.upsert_person(self, ctx, person)

    async def observe_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        return await store_sql.observe_person(self, ctx, person)

    async def get_person(self, ctx: Context, person_id: NetworkPersonId) -> NetworkPerson:
        return await store_sql.get_person(self, ctx, person_id)

    async def stop_pending(self, ctx: Context, person_id: NetworkPersonId) -> bool:
        return await store_sql.stop_pending(self, ctx, person_id)

    async def people(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[NetworkPerson]:
        self._not_wired()

    async def handles(self, ctx: Context, person_id: NetworkPersonId) -> tuple[HandleRecord, ...]:
        self._not_wired()

    async def mark_person_deleted(self, ctx: Context, person_id: NetworkPersonId, at: datetime) -> None:
        self._not_wired()

    async def propose_link(self, ctx: Context, link: IdentityLink) -> IdentityLinkId:
        self._not_wired()

    async def confirm_link(self, ctx: Context, link_id: IdentityLinkId, consent_record_id: UUID) -> None:
        self._not_wired()

    async def revoke_link(self, ctx: Context, link_id: IdentityLinkId) -> None:
        self._not_wired()

    async def links(self, ctx: Context, person_id: NetworkPersonId) -> tuple[IdentityLink, ...]:
        self._not_wired()

    async def add_interaction(self, ctx: Context, interaction: Interaction) -> InteractionId | None:
        self._not_wired()

    async def get_interaction(self, ctx: Context, interaction_id: InteractionId) -> Interaction:
        return await store_sql.get_interaction(self, ctx, interaction_id)

    async def interactions(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, kinds: frozenset[str],
    ) -> PageOf[Interaction]:
        return await store_sql.interactions(self, ctx, account_id, page, kinds)

    async def interaction_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Interaction | None:
        return await store_sql.interaction_by_external_id(self, ctx, account_id, external_id)

    async def person_interactions(
        self, ctx: Context, person_id: NetworkPersonId, kinds: frozenset[str],
    ) -> int:
        return await store_sql.person_interactions(self, ctx, person_id, kinds)

    async def mark_consent_asked(self, ctx: Context, interaction_id: InteractionId) -> None:
        await store_sql.mark_consent_asked(self, ctx, interaction_id)

    async def consent_question_sent(
        self, ctx: Context, person_id: NetworkPersonId,
    ) -> tuple[DraftId, str] | None:
        return await store_sql.consent_question_sent(self, ctx, person_id)

    async def take_reply_token(
        self, ctx: Context, account_id: ConnectedAccountId, interaction_id: InteractionId,
        opener: Callable[[UUID, bytes], Awaitable[str]],
    ) -> ReplyToken:
        return await store_sql.take_reply_token(self, ctx, account_id, interaction_id, opener)

    async def apply_events(
        self, ctx: Context, account_id: ConnectedAccountId, events: tuple[PlatformEvent, ...],
    ) -> None:
        await store_sql.apply_events(self, ctx, account_id, events)

    async def honour_reports(
        self, ctx: Context, account_id: ConnectedAccountId,
        reports: tuple[ReceivedInteraction, ...],
    ) -> int:
        return await store_sql.honour_reports(self, ctx, account_id, reports)

    async def opt_out_words(self, ctx: Context) -> tuple[str, ...]:
        return await store_sql.opt_out_words(self, ctx)

    async def add_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        await store_sql.add_opt_out_words(self, ctx, words)

    async def remove_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        await store_sql.remove_opt_out_words(self, ctx, words)

    async def mark_content_deleted(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str, at: datetime,
    ) -> int:
        return await store_sql.mark_content_deleted(self, ctx, account_id, external_id, at)

    async def upsert_conversation(self, ctx: Context, conversation: Conversation) -> ConversationId:
        return await store_sql.upsert_conversation(self, ctx, conversation)

    async def get_conversation(self, ctx: Context, conversation_id: ConversationId) -> Conversation:
        return await store_sql.get_conversation(self, ctx, conversation_id)

    async def create_draft(self, ctx: Context, draft: Draft, first: DraftVersion) -> DraftId:
        return await store_sql.create_draft(self, ctx, draft, first)

    async def add_version(self, ctx: Context, version: DraftVersion) -> int:
        return await store_sql.add_version(self, ctx, version)

    async def get_draft(self, ctx: Context, draft_id: DraftId) -> Draft:
        return await store_sql.get_draft(self, ctx, draft_id)

    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[DraftVersion, ...]:
        return await store_sql.versions(self, ctx, draft_id)

    async def set_draft_state(self, ctx: Context, draft_id: DraftId, state: DraftState) -> None:
        self._not_wired()

    async def record_publication(self, ctx: Context, publication: Publication) -> PublicationId:
        return await store_sql.record_publication(self, ctx, publication)

    async def set_publication_state(
        self, ctx: Context, publication_id: PublicationId, state: PublicationState, external_id: str | None,
        detail: str,
    ) -> None:
        await store_sql.set_publication_state(
            self, ctx, publication_id, state, external_id, detail)

    async def get_publication(self, ctx: Context, publication_id: PublicationId) -> Publication:
        return await store_sql.get_publication(self, ctx, publication_id)

    async def publication_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Publication | None:
        return await store_sql.publication_by_external_id(self, ctx, account_id, external_id)

    async def settle_publications(
        self, ctx: Context,
        journal: Callable[[Context, UUID], Awaitable[EffectRecord | None]], limit: int = 100,
    ) -> int:
        return await store_sql.settle_publications(self, ctx, journal, limit)

    async def add_inbox_item(self, ctx: Context, item: InboxItem) -> InboxItemId:
        self._not_wired()

    async def inbox(self, ctx: Context, query: InboxFilter, page: PageRequest) -> PageOf[InboxItem]:
        self._not_wired()

    async def update_inbox_item(
        self, ctx: Context, item_id: InboxItemId, status: InboxStatus, assignee: MemberId | None,
        snoozed_until: datetime | None, labels: tuple[str, ...],
    ) -> None:
        self._not_wired()

    async def inbox_counts(self, ctx: Context, query: InboxFilter) -> Mapping[InboxStatus, int]:
        self._not_wired()

    async def intake_cursor(
        self, ctx: Context, account_id: ConnectedAccountId, stream: str,
    ) -> IntakeCursor | None:
        return await store_sql.intake_cursor(self, ctx, account_id, stream)

    async def clear_expired_private_text(self, ctx: Context) -> int:
        return await store_sql.clear_expired_private_text(self, ctx)

    async def release_interaction_text(self, ctx: Context, interaction_id: InteractionId) -> None:
        await store_sql.release_interaction_text(self, ctx, interaction_id)

    async def advance_intake(
        self, ctx: Context, cursor: IntakeCursor, interactions: tuple[Interaction, ...],
        *, people: tuple[NetworkPerson, ...] = (), conversations: tuple[Conversation, ...] = (),
        events: tuple[PlatformEvent, ...] = (), reply_tokens: tuple[SealedReplyToken, ...] = (),
        edit_ids: Mapping[InteractionId, str] | None = None,
    ) -> IntakeBatch:
        return await store_sql.advance_intake(
            self, ctx, cursor, interactions, people=people, conversations=conversations,
            events=events, reply_tokens=reply_tokens,
            edit_ids=edit_ids,
        )

    async def claim_intake_work(
        self, ctx: Context, account_id: ConnectedAccountId, skip: tuple[InteractionId, ...],
        *, lease_s: float = 60.0,
    ) -> IntakeClaim | None:
        return await store_sql.claim_intake_work(
            self, ctx, account_id, skip, lease_s=lease_s,
        )

    async def renew_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, lease_s: float = 60.0,
    ) -> bool:
        return await store_sql.renew_intake_work(self, ctx, claim, lease_s=lease_s)

    async def finish_intake_work(self, ctx: Context, claim: IntakeClaim) -> bool:
        return await store_sql.finish_intake_work(self, ctx, claim)

    async def release_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, retry: bool = True, error: str = "",
        keep: bool = False, not_before: datetime | None = None,
    ) -> IntakeWorkStatus | None:
        return await store_sql.release_intake_work(
            self, ctx, claim, retry=retry, error=error, keep=keep,
            not_before=not_before,
        )

    async def due_intake_accounts(self, ctx: Context) -> tuple[ConnectedAccountId, ...]:
        return await store_sql.due_intake_accounts(self, ctx)

    async def claim_due_polls(
        self, ctx: Context, intervals: Mapping[str, float], lease_s: float, limit: int,
    ) -> tuple[tuple, float | None]:
        return await store_sql.claim_due_polls(self, ctx, intervals, lease_s, limit)

    async def renew_poll(self, ctx: Context, account_id, token, lease_s: float) -> bool:
        return await store_sql.renew_poll(self, ctx, account_id, token, lease_s)

    async def finish_poll(
        self, ctx: Context, account_id: ConnectedAccountId, token, delay_s: float, failed: bool,
    ) -> None:
        await store_sql.finish_poll(self, ctx, account_id, token, delay_s, failed)

    async def next_intake_work_at(self, ctx: Context) -> datetime | None:
        return await store_sql.next_intake_work_at(self, ctx)
