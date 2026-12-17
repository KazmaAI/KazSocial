"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort.

Bluesky does not call this process. Intake is polling (``fetch_new``), which
stays unwired so this package does not call Bluesky. There is no documented
inbound webhook header and no subscription handshake.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.modules.conversations.ports import (
    FloorVerdict, NetworkCapabilities, NetworkId, NetworkPort, ProposedAction,
)
from kazmax_bluesky_network.checks import empty_secret_refused, outward_action
from kazmax_bluesky_network.kinds import FLOORS, INTAKE
from kazmax_bluesky_network.http_call import post_json
from kazmax_bluesky_network.ports import BlueskyPort


class BlueskyNetwork(Adapter, NetworkPort, BlueskyPort):
    """A stub network. Replace NotWired in one method when you wire that call."""

    option_id = "bluesky.network"

    async def verify_webhook(self, headers, body):
        """Refuse an empty secret. Do not invent a Bluesky header name.

        No header at all is absence, not an empty secret, so it raises NotWired.
        An empty or blank value is an empty secret and returns false.
        A non-empty value is not a documented signature, so it stays unwired.
        """
        del body
        if not isinstance(headers, Mapping) or len(headers) == 0:
            self._not_wired()
        for value in headers.values():
            if not isinstance(value, str) or empty_secret_refused(value):
                return False
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        del account_id
        if outward_action(permit) == "refused":
            self._not_wired()
        if ctx is None or content is None:
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        text = getattr(content, "text", "")
        if not isinstance(text, str):
            text = ""
        await post_json(ctx, client, "https://127.0.0.1/bluesky", text.encode())
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        """No subscription handshake is documented. This stays unwired."""
        del query
        self._not_wired()

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call. reply_window is false."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("bluesky.network"),
            public_posts=True,
            public_replies=True,
            private_messages=True,
            deletes=True,
            reply_window=False,
            extras={"intake": INTAKE},
        )

    async def check(self, ctx, proposed):
        """One FloorVerdict per declared floor. A missing proposal is not a pass."""
        del ctx
        allowed = isinstance(proposed, ProposedAction)
        return tuple(FloorVerdict(item.id, allowed) for item in FLOORS)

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
        """Polling is the intake. The call stays unwired and does not leave the process."""
        del ctx, account_id, cursor
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def floors(self, ctx):
        """One FloorVerdict per declared floor. No outside call."""
        del ctx
        return tuple(FloorVerdict(item.id, True) for item in FLOORS)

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
