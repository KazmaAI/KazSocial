"""The staff-channel adapter. Stub methods raise NotWired."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.modules.channels.ports import ChannelPort
from kazsocial_desk_channel.checks import empty_secret_refused


class DeskChannel(Adapter, ChannelPort):
    """A stub staff channel. Replace NotWired in one method when you wire it."""

    option_id = "desk.channel"

    async def verify_webhook(self, headers, body, secret):
        """An empty or unproved signature is false. This does not call the chat app.

        ``secret`` is the resolved value. A ``secret://`` reference is not the
        secret: resolve it with SecretStorePort.resolve before this call.
        """
        del headers, body
        if not isinstance(secret, str) or secret.startswith("secret://"):
            return False
        if empty_secret_refused(secret):
            return False
        return False

    async def send_message(self, ctx, connection, chat_id, message):
        del ctx, connection, chat_id, message
        self._not_wired()

    async def acknowledge(self, ctx, connection, callback_ref, text=None):
        del ctx, connection, callback_ref, text
        self._not_wired()

    async def chat_info(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def connect(self, ctx, connection, webhook_url):
        del ctx, connection, webhook_url
        self._not_wired()

    async def delete_message(self, ctx, connection, chat_id, external_id):
        del ctx, connection, chat_id, external_id
        self._not_wired()

    async def delivery_status(self, ctx, connection, chat_id, external_id):
        del ctx, connection, chat_id, external_id
        self._not_wired()

    async def disconnect(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def download_file(self, ctx, connection, file, max_bytes):
        del ctx, connection, file, max_bytes
        self._not_wired()

    async def edit_message(self, ctx, connection, chat_id, external_id, message):
        del ctx, connection, chat_id, external_id, message
        self._not_wired()

    async def handshake(self, headers, query, body):
        del headers, query, body
        return None

    async def health(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def leave_chat(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def open_direct_chat(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()

    async def parse_webhook(self, headers, body):
        del headers, body
        return ()

    async def react(self, ctx, connection, chat_id, external_id, emoji):
        del ctx, connection, chat_id, external_id, emoji
        self._not_wired()

    async def register_commands(self, ctx, connection, commands):
        del ctx, connection, commands
        self._not_wired()

    async def send_card(self, ctx, connection, chat_id, card):
        del ctx, connection, chat_id, card
        self._not_wired()

    async def send_file(self, ctx, connection, chat_id, file):
        del ctx, connection, chat_id, file
        self._not_wired()

    async def send_typing(self, ctx, connection, chat_id):
        del ctx, connection, chat_id
        self._not_wired()

    async def start_receiving(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def start_thread(self, ctx, connection, chat_id, external_id, title):
        del ctx, connection, chat_id, external_id, title
        self._not_wired()

    async def stop_receiving(self, ctx, connection):
        del ctx, connection
        self._not_wired()

    async def update_card(self, ctx, connection, chat_id, external_id, card):
        del ctx, connection, chat_id, external_id, card
        self._not_wired()

    async def user_info(self, ctx, connection, chat_user_id):
        del ctx, connection, chat_user_id
        self._not_wired()
