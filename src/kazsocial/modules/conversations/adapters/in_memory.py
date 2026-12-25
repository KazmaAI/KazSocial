"""Conversations kept in the process.

For tests, the simulator and a quick look; nothing survives a restart.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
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
)
from kazsocial.kernel.base import Adapter
from kazsocial.modules.conversations.kinds import require_stored_action


class InMemoryConversationStore(Adapter, ConversationStorePort):
    """Conversations kept in the process. Stub: every method raises NotWired."""

    option_id = "conversations.store.in_memory"

    async def network_open(self, ctx: Context, module_id: str) -> bool:
        """In memory there is no profile: every installed module is on."""
        return True

    async def save_account(self, ctx: Context, account: ConnectedAccount) -> ConnectedAccountId:
        self._not_wired()

    async def get_account(self, ctx: Context, account_id: ConnectedAccountId) -> ConnectedAccount:
        self._not_wired()

    async def require_sign_in(
        self, ctx: Context, account_id: ConnectedAccountId, connected_at: datetime,
        *, withdrawn: bool = False,
    ) -> bool:
        self._not_wired()

    async def note_platform_said(
        self, ctx: Context, account_id: ConnectedAccountId,
        interaction_id: InteractionId | None = None,
    ) -> None:
        self._not_wired()

    async def apply_platform_notes(
        self, ctx: Context, account_id: ConnectedAccountId | None = None,
    ) -> int:
        self._not_wired()

    async def erase_account(self, ctx: Context, account_id: ConnectedAccountId) -> int:
        self._not_wired()

    async def erase_due(self, ctx: Context) -> int:
        self._not_wired()

    async def clear_content_older_than(
        self, ctx: Context, network: str, age: timedelta,
    ) -> int:
        self._not_wired()

    async def set_webhook_address(
        self, ctx: Context, account_id: ConnectedAccountId, digest: bytes | None,
    ) -> bytes | None:
        self._not_wired()

    async def accounts_at_webhook(
        self, ctx: Context, digest: bytes,
    ) -> tuple[ConnectedAccount, ...]:
        self._not_wired()

    async def accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None, network: NetworkId | None,
        viewer: MemberId | None = None,
    ) -> tuple[ConnectedAccount, ...]:
        self._not_wired()

    async def set_account_status(
        self, ctx: Context, account_id: ConnectedAccountId, status: AccountStatus,
    ) -> None:
        self._not_wired()

    async def record_template(
        self, ctx: Context, record: MessageTemplateRecord,
    ) -> MessageTemplateId:
        self._not_wired()

    async def get_template(
        self, ctx: Context, template_id: MessageTemplateId,
    ) -> MessageTemplateRecord:
        self._not_wired()

    async def template_name(
        self, ctx: Context, account_id: ConnectedAccountId, template_id: MessageTemplateId,
    ) -> TemplateName | None:
        self._not_wired()

    async def find_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> NetworkPerson | None:
        self._not_wired()

    async def upsert_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        self._not_wired()

    async def observe_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        self._not_wired()

    async def get_person(self, ctx: Context, person_id: NetworkPersonId) -> NetworkPerson:
        self._not_wired()

    async def stop_pending(self, ctx: Context, person_id: NetworkPersonId) -> bool:
        self._not_wired()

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
        self._not_wired()

    async def interactions(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest, kinds: frozenset[str],
    ) -> PageOf[Interaction]:
        self._not_wired()

    async def interaction_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Interaction | None:
        self._not_wired()

    async def person_interactions(
        self, ctx: Context, person_id: NetworkPersonId, kinds: frozenset[str],
    ) -> int:
        self._not_wired()

    async def mark_consent_asked(self, ctx: Context, interaction_id: InteractionId) -> None:
        self._not_wired()

    async def consent_question_sent(self, ctx: Context, person_id: NetworkPersonId):
        self._not_wired()

    async def take_reply_token(
        self, ctx: Context, account_id: ConnectedAccountId, interaction_id: InteractionId,
        opener,
    ):
        self._not_wired()

    async def apply_events(
        self, ctx: Context, account_id: ConnectedAccountId, events: tuple[PlatformEvent, ...],
    ) -> None:
        self._not_wired()

    async def honour_reports(
        self, ctx: Context, account_id: ConnectedAccountId, reports: tuple,
    ) -> int:
        self._not_wired()

    async def opt_out_words(self, ctx: Context) -> tuple[str, ...]:
        self._not_wired()

    async def add_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        self._not_wired()

    async def remove_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        self._not_wired()

    async def mark_content_deleted(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str, at: datetime,
    ) -> int:
        self._not_wired()

    async def upsert_conversation(self, ctx: Context, conversation: Conversation) -> ConversationId:
        self._not_wired()

    async def get_conversation(self, ctx: Context, conversation_id: ConversationId) -> Conversation:
        self._not_wired()

    async def create_draft(self, ctx: Context, draft: Draft, first: DraftVersion) -> DraftId:
        require_stored_action(self.registries, draft)
        self._not_wired()

    async def add_version(self, ctx: Context, version: DraftVersion) -> int:
        self._not_wired()

    async def get_draft(self, ctx: Context, draft_id: DraftId) -> Draft:
        self._not_wired()

    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[DraftVersion, ...]:
        self._not_wired()

    async def set_draft_state(self, ctx: Context, draft_id: DraftId, state: DraftState) -> None:
        self._not_wired()

    async def record_publication(self, ctx: Context, publication: Publication) -> PublicationId:
        require_stored_action(self.registries, publication)
        self._not_wired()

    async def set_publication_state(
        self, ctx: Context, publication_id: PublicationId, state: PublicationState, external_id: str | None,
        detail: str,
    ) -> None:
        self._not_wired()

    async def get_publication(self, ctx: Context, publication_id: PublicationId) -> Publication:
        self._not_wired()

    async def publication_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Publication | None:
        self._not_wired()

    async def settle_publications(self, ctx: Context, journal, limit: int = 100) -> int:
        self._not_wired()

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
        self._not_wired()

    async def clear_expired_private_text(self, ctx: Context) -> int:
        self._not_wired()

    async def release_interaction_text(self, ctx: Context, interaction_id: InteractionId) -> None:
        self._not_wired()

    async def advance_intake(
        self, ctx: Context, cursor: IntakeCursor, interactions: tuple[Interaction, ...],
        *, events: tuple[PlatformEvent, ...] = (), reply_tokens: tuple = (),
        edit_ids: dict | None = None,
    ) -> IntakeBatch:
        self._not_wired()

    async def claim_intake_work(
        self, ctx: Context, account_id: ConnectedAccountId, skip: tuple[InteractionId, ...],
        *, lease_s: float = 60.0,
    ) -> IntakeClaim | None:
        self._not_wired()

    async def renew_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, lease_s: float = 60.0,
    ) -> bool:
        self._not_wired()

    async def finish_intake_work(self, ctx: Context, claim: IntakeClaim) -> bool:
        self._not_wired()

    async def release_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, retry: bool = True, error: str = "",
        keep: bool = False, not_before: datetime | None = None,
    ) -> IntakeWorkStatus | None:
        self._not_wired()

    async def due_intake_accounts(self, ctx: Context) -> tuple[ConnectedAccountId, ...]:
        self._not_wired()

    async def next_intake_work_at(self, ctx: Context) -> datetime | None:
        self._not_wired()
