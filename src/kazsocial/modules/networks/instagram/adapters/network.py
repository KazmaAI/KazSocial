"""Instagram as a network. Official HTTP API only. Nothing is wired.

No unofficial client and no browser automation. There is no official Python
SDK in this module, so nothing is imported from one.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    FetchResult,
    FloorVerdict,
    NetworkCapabilities,
    NetworkDeletion,
    NetworkFloor,
    NetworkId,
    NetworkPort,
    OutgoingContent,
    PersonProfile,
    ProposedAction,
    ReceivedInteraction,
)
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.instagram.ports import (
    Insight,
    InstagramCommentId,
    InstagramMediaId,
    InstagramPort,
    PublishingLimit,
)


def hub_signature_matches(secret: bytes, body: bytes, header: str) -> bool:
    """True when *header* is ``sha256=`` plus the hex HMAC-SHA256 of *body*."""
    if not secret or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    presented = header.removeprefix("sha256=")
    if len(presented) != len(digest):
        return False
    return hmac.compare_digest(digest, presented)


# The network has a public feed. capabilities() is unwired and does not return this.
CAPABILITIES = NetworkCapabilities(
    network=NetworkId("instagram.network"),
    public_posts=True,
    public_replies=True,
    private_messages=True,
    reply_window=True,
)


class InstagramNetwork(Adapter, NetworkPort):
    """Instagram, behind NetworkPort. Stub: every method raises NotWired."""

    option_id = "instagram.network"

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        del ctx, account_id
        return CAPABILITIES

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        from ..kinds import FLOORS
        return tuple(NetworkFloor(id=item.id, title=item.title, actions=()) for item in FLOORS)

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        del ctx, proposed
        from ..kinds import FLOORS
        return tuple(FloorVerdict(item.id, False) for item in FLOORS)

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        self._not_wired()

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        self._not_wired()

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        self._not_wired()

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        del headers, body
        return False

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        del query
        return None

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        del headers, body
        return ()

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        self._not_wired()

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        self._not_wired()

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        self._not_wired()

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        self._not_wired()

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        self._not_wired()

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        self._not_wired()


class InstagramActions(Adapter, InstagramPort):
    """Hide, the publishing limit and insights. Publish, reply and delete are NetworkPort."""

    option_id = "instagram.actions"

    async def hide_comment(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId,
        comment_id: InstagramCommentId, hidden: bool,
    ) -> EffectResult:
        self._not_wired()

    async def publishing_limit(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> PublishingLimit:
        self._not_wired()

    async def read_media_insights(
        self, ctx: Context, account_id: ConnectedAccountId, media_id: InstagramMediaId,
    ) -> tuple[Insight, ...]:
        self._not_wired()

    async def read_account_insights(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[Insight, ...]:
        self._not_wired()
