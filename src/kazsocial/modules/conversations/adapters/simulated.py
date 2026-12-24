"""A made-up network for tests and demos.

Its content is made up: X's terms forbid real X content in the repository, even in tests.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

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
from kazsocial.kernel.base import Adapter
from kazsocial.modules.effects.ports import EffectId


class SimulatedNetwork(Adapter, NetworkPort):
    """A made-up network for tests and demos. Stub: every method raises NotWired."""

    option_id = "conversations.network.simulated"

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        del ctx, account_id
        return NetworkCapabilities(network=NetworkId(self.option_id))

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

    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        del headers, body
        return False

    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        del query
        return None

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
