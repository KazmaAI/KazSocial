"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.modules.conversations.ports import (
    ConnectForm, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
)
from kazsocial_place_network.checks import empty_secret_refused, outward_action
from kazsocial_place_network.kinds import FLOORS, INTAKE
from kazsocial_place_network.ports import PlacePort


class PlaceNetwork(Adapter, NetworkPort, PlacePort):
    """A stub network. Replace NotWired in one method when you wire that call."""

    option_id = "place.network"
    #: What the staff screen asks for. Name each value ``connect_with_keys`` reads, or set
    #: ``sign_in=True`` once ``start_connect`` works. Empty: nothing is offered.
    CONNECT = ConnectForm()

    async def verify_webhook(self, headers, body):
        """An empty or unproved signature is false. This does not call the network."""
        del body
        if not isinstance(headers, Mapping):
            return False
        secret = headers.get("x-place-secret", "")
        if not isinstance(secret, str) or empty_secret_refused(secret):
            return False
        return False

    async def publish(self, ctx, permit, account_id, content):
        account = "" if account_id is None else str(account_id)
        if outward_action(permit, ctx, "place.publish", "place.network", account) == "refused":
            self._not_wired()
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        del query
        return None

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("place.network"),
            public_posts=True,
            public_replies=True,
            # Advertise a capability only once its action id is declared and
            # bound. The guide says how to add a private send or a delete.
            private_messages=False,
            deletes=False,
            # No page states this sample's reply window, so it is left not
            # stated (None). Put False only when the platform's page says
            # there is none.
            reply_window=None,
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
        """The declared floors. check() is what says allowed or refused."""
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, ("place.publish", "place.reply"), item.notes)
            for item in FLOORS
        )

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def receive(self, headers, body):
        del headers, body
        return ()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del permit, account_id, in_reply_to_external_id
        await self.within_reply_limit(ctx, content)
        self._not_wired()

    async def within_reply_limit(self, ctx, content) -> None:
        """Refuse a reply longer than this organisation allows, before anything is sent.

        ``config["settings"]`` answers for the organisation in ``ctx``. Without
        it nothing is sent: an unknown limit is not no limit.
        """
        settings = self.config.get("settings")
        if settings is None:
            self._not_wired()
        limit = await settings.value(ctx, "place.reply.max_chars")
        if len(getattr(content, "text", "")) > limit:
            raise RefusedBeforeEffect(
                "The reply is longer than your organisation allows. الرد أطول مما تسمح به جهتك.",
                reason="reply_too_long",
            )

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        del ctx, permit, account_id, conversation_external_id, content
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()
