"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort."""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.modules.conversations.ports import (
    FloorVerdict, NetworkCapabilities, NetworkId, NetworkPort,
)
from kazmax_place_network.checks import empty_secret_refused, outward_action
from kazmax_place_network.http_call import post_json
from kazmax_place_network.kinds import FLOORS, INTAKE
from kazmax_place_network.ports import PlacePort


class PlaceNetwork(Adapter, NetworkPort, PlacePort):
    """A stub network. Replace NotWired in one method when you wire that call."""

    option_id = "place.network"

    async def verify_webhook(self, headers, body):
        del body
        if not isinstance(headers, Mapping) or "x-place-secret" not in headers:
            self._not_wired()
        secret = headers["x-place-secret"]
        if not isinstance(secret, str) or empty_secret_refused(secret):
            return False
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        account = "" if account_id is None else str(account_id)
        if outward_action(permit, ctx, "place.publish", "place.network", account) == "refused":
            self._not_wired()
        if ctx is None or content is None:
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        text = getattr(content, "text", "")
        if not isinstance(text, str):
            text = ""
        await post_json(ctx, client, "https://127.0.0.1/place", text.encode())
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        del query
        self._not_wired()

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("place.network"),
            public_posts=True,
            public_replies=True,
            private_messages=True,
            deletes=True,
            reply_window=False,
            extras={"intake": INTAKE},
        )

    async def check(self, ctx, proposed):
        """One refusal per floor until the developer implements the rule."""
        del ctx, proposed
        return tuple(FloorVerdict(item.id, False) for item in FLOORS)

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
        """One refusal per declared floor until the developer implements it."""
        del ctx
        return tuple(FloorVerdict(item.id, False) for item in FLOORS)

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
