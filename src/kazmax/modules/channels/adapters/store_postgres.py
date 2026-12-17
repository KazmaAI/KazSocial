"""Postgres stores of the channels area: connections, the message log, members' links and the outbox."""

from __future__ import annotations

from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.ids import MemberId, TenantId
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.kernel.base import Adapter
from kazmax.modules.channels.ports import (
    ChannelConnection,
    ChannelConnectionId,
    ChannelKind,
    ChannelLink,
    ChannelLinkId,
    ChannelLinkStore,
    ChannelMessageId,
    ChannelOutbox,
    ChannelStore,
    ChatType,
    DeliveryReceipt,
    DeliveryState,
    IncomingMessage,
    LinkCode,
    OutboxId,
    OutboxItem,
)


class PostgresChannelStore(Adapter, ChannelStore):
    """Chat-app connections and the message log, in channel_connections and channel_messages.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "channel.store.postgres"

    async def create_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        self._not_wired()

    async def update_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        self._not_wired()

    async def delete_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        self._not_wired()

    async def get_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> ChannelConnection:
        self._not_wired()

    async def list_connections(
        self, ctx: Context, kind: ChannelKind | None = None
    ) -> tuple[ChannelConnection, ...]:
        self._not_wired()

    async def route(self, webhook_key: str) -> tuple[TenantId, ChannelConnection] | None:
        self._not_wired()

    async def record_message(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> ChannelMessageId | None:
        self._not_wired()

    async def history(
        self, ctx: Context, connection_id: ChannelConnectionId, chat_id: str, page: PageRequest
    ) -> PageOf[IncomingMessage]:
        self._not_wired()


class PostgresChannelLinks(Adapter, ChannelLinkStore):
    """Members' chat identities and link codes (as digests), in channel_links.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "channel.links.postgres"

    async def issue_code(self, ctx: Context, member_id: MemberId, kind: ChannelKind) -> LinkCode:
        self._not_wired()

    async def redeem_code(
        self,
        ctx: Context,
        connection_id: ChannelConnectionId,
        code: str,
        chat_user_id: str,
        chat_type: ChatType,
    ) -> ChannelLink | None:
        self._not_wired()

    async def take_attempt(self, ctx: Context, kind: ChannelKind, chat_user_id: str) -> bool:
        self._not_wired()

    async def member_for(self, ctx: Context, kind: ChannelKind, chat_user_id: str) -> MemberId | None:
        self._not_wired()

    async def links_of(self, ctx: Context, member_id: MemberId) -> tuple[ChannelLink, ...]:
        self._not_wired()

    async def list_links(
        self, ctx: Context, page: PageRequest, kind: ChannelKind | None = None
    ) -> PageOf[ChannelLink]:
        self._not_wired()

    async def unlink(self, ctx: Context, link_id: ChannelLinkId) -> None:
        self._not_wired()

    async def set_direct_chat(self, ctx: Context, link_id: ChannelLinkId, direct_chat_id: str) -> None:
        self._not_wired()


class PostgresChannelOutbox(Adapter, ChannelOutbox):
    """The outbox in channel_outbox, leased with SELECT ... FOR UPDATE SKIP LOCKED.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "channel.outbox.postgres"

    async def enqueue(self, ctx: Context, item: OutboxItem) -> OutboxId:
        self._not_wired()

    async def claim_due(self, ctx: Context, limit: int) -> tuple[OutboxItem, ...]:
        self._not_wired()

    async def mark_sent(self, ctx: Context, item_id: OutboxId, external_id: str) -> None:
        self._not_wired()

    async def mark_failed(
        self, ctx: Context, item_id: OutboxId, detail: str, retry_at: datetime | None
    ) -> None:
        self._not_wired()

    async def mark_unknown(self, ctx: Context, item_id: OutboxId, detail: str) -> None:
        self._not_wired()

    async def record_receipt(self, ctx: Context, receipt: DeliveryReceipt) -> None:
        self._not_wired()

    async def get_item(self, ctx: Context, item_id: OutboxId) -> OutboxItem:
        self._not_wired()

    async def list_items(
        self, ctx: Context, page: PageRequest, state: DeliveryState | None = None
    ) -> PageOf[OutboxItem]:
        self._not_wired()
