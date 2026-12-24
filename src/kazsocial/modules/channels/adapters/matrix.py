"""Matrix (Element and other clients), through the Client-Server API sync loop or an Application Service;
end-to-end encryption through a Matrix client library. There are no native buttons, so cards fall back to
text commands."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.ports import (
    ChannelConnection,
    ChannelPort,
    ChatInfo,
    ChatUser,
    CommandSpec,
    ConnectionCheck,
    DeliveryReceipt,
    FileRef,
    IncomingMessage,
    OutgoingCard,
    OutgoingFile,
    OutgoingMessage,
    SentMessage,
    WebhookReply,
)


class MatrixChannel(Adapter, ChannelPort):
    """Matrix (Element and other clients), through the Client-Server API sync loop or an Application Service;
    end-to-end encryption through a Matrix client library. There are no native buttons, so cards fall back
    to text commands.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "channel.matrix"

    async def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        del headers, body, secret
        return False

    async def handshake(
        self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply | None:
        del headers, query, body
        return None

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]:
        del headers, body
        return ()

    async def connect(self, ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck:
        self._not_wired()

    async def disconnect(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def health(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        self._not_wired()

    async def start_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def stop_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        self._not_wired()

    async def register_commands(
        self, ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]
    ) -> None:
        self._not_wired()

    async def send_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage
    ) -> SentMessage:
        self._not_wired()

    async def send_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard
    ) -> SentMessage:
        self._not_wired()

    async def update_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard
    ) -> None:
        self._not_wired()

    async def edit_message(
        self,
        ctx: Context,
        connection: ChannelConnection,
        chat_id: str,
        external_id: str,
        message: OutgoingMessage,
    ) -> None:
        self._not_wired()

    async def delete_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> None:
        self._not_wired()

    async def acknowledge(
        self, ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None
    ) -> None:
        self._not_wired()

    async def send_file(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile
    ) -> SentMessage:
        self._not_wired()

    async def download_file(
        self, ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int
    ) -> bytes:
        self._not_wired()

    async def send_typing(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        self._not_wired()

    async def react(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str
    ) -> None:
        self._not_wired()

    async def start_thread(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str
    ) -> str:
        self._not_wired()

    async def open_direct_chat(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str:
        self._not_wired()

    async def chat_info(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo:
        self._not_wired()

    async def user_info(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser:
        self._not_wired()

    async def delivery_status(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> DeliveryReceipt:
        self._not_wired()

    async def leave_chat(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        self._not_wired()
