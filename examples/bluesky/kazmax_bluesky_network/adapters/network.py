"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.modules.conversations.ports import NetworkPort
from kazmax_bluesky_network.checks import empty_secret_refused, vault_reference
from kazmax_bluesky_network.http_call import post_json
from kazmax_bluesky_network.ports import BlueskyPort


class BlueskyNetwork(Adapter, NetworkPort, BlueskyPort):
    """A stub network. No Bluesky call is wired.

    The public docs describe Jetstream as a websocket the client opens, and a
    page about forwarding that stream out. They do not describe an inbound
    webhook. fetch_new is the polling stub. verify_webhook still refuses an
    empty secret.
    """

    option_id = "bluesky.network"

    async def verify_webhook(self, headers, body):
        del body
        if not isinstance(headers, Mapping):
            self._not_wired()
        secret = headers.get("x-bluesky-secret", "")
        if not isinstance(secret, str) or empty_secret_refused(secret):
            return False
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        del permit, account_id
        if ctx is None or content is None:
            self._not_wired()
        secret = self.config.get("secret")
        if secret is not None and not vault_reference(secret):
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        text = getattr(content, "text", "")
        if not isinstance(text, str):
            text = ""
        url = "https://127.0.0.1/bluesky"
        if isinstance(secret, str) and secret in url:
            self._not_wired()
        await post_json(ctx, client, url, text.encode())
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        del query
        self._not_wired()

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def check(self, ctx, proposed):
        del ctx, proposed
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def floors(self, ctx):
        del ctx
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def receive(self, headers, body):
        del headers, body
        self._not_wired()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del ctx, permit, account_id, in_reply_to_external_id, content
        self._not_wired()

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        del ctx, permit, account_id, conversation_external_id, content
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()
