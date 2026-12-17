"""The staff-channel adapter. Stub methods raise NotWired."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.modules.channels.ports import ChannelPort
from kazmax_slack_channel.checks import (
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    empty_secret_refused,
    header_text,
    text_within_limit,
    version_shown,
)
from kazmax_slack_channel.http_call import post_json


class SlackChannel(Adapter, ChannelPort):
    """A stub staff channel. Replace NotWired in one method when you wire it."""

    option_id = "slack.channel"

    async def verify_webhook(self, headers, body, secret):
        del body
        if not isinstance(headers, Mapping):
            self._not_wired()
        if not isinstance(secret, str) or empty_secret_refused(secret):
            return False
        signature = header_text(headers, SIGNATURE_HEADER)
        timestamp = header_text(headers, TIMESTAMP_HEADER)
        if signature is None or timestamp is None:
            self._not_wired()
        if empty_secret_refused(signature) or empty_secret_refused(timestamp):
            return False
        self._not_wired()

    async def send_message(self, ctx, connection, chat_id, message):
        del connection, chat_id
        if ctx is None or message is None:
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        text = getattr(message, "text", "")
        if not isinstance(text, str):
            text = ""
        if not text_within_limit(text):
            self._not_wired()
        await post_json(ctx, client, "https://127.0.0.1/slack", text.encode())
        self._not_wired()

    async def acknowledge(self, ctx, connection, callback_ref, text):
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
        self._not_wired()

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
        self._not_wired()

    async def react(self, ctx, connection, chat_id, external_id, emoji):
        del ctx, connection, chat_id, external_id, emoji
        self._not_wired()

    async def register_commands(self, ctx, connection, commands):
        del ctx, connection, commands
        self._not_wired()

    async def send_card(self, ctx, connection, chat_id, card):
        del connection, chat_id
        if ctx is None or card is None:
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        draft_id = getattr(card, "draft_id", "")
        version = getattr(card, "version", "")
        text = getattr(card, "text", "")
        if not isinstance(draft_id, str) or not isinstance(version, str) or not isinstance(text, str):
            self._not_wired()
        if not draft_id.strip() or not version_shown(version, version):
            self._not_wired()
        if not text_within_limit(text):
            self._not_wired()
        body = f"{draft_id}\n{version}\n{text}".encode()
        await post_json(ctx, client, "https://127.0.0.1/slack", body)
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
