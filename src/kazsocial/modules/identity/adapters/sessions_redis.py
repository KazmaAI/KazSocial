"""Sessions in Redis for large installs (expiry by key TTL); sign-in events still go to Postgres."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId, UserId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import (
    Device,
    DeviceId,
    DeviceInfo,
    Session,
    SessionGrant,
    SessionId,
    SessionStore,
    SignInEvent,
    SignInMethod,
)


class RedisSessionStore(Adapter, SessionStore):
    """Sessions in Redis for large installs (expiry by key TTL); sign-in events still go to Postgres.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.sessions.redis"

    async def create(
        self,
        user_id: UserId,
        method: SignInMethod,
        device: DeviceInfo,
        tenant_id: TenantId | None,
        second_factor: bool,
    ) -> SessionGrant:
        self._not_wired()

    async def resolve(self, token: str) -> Session | None:
        self._not_wired()

    async def bind_tenant(self, session_id: SessionId, tenant_id: TenantId) -> SessionGrant:
        self._not_wired()

    async def end(self, token: str) -> None:
        self._not_wired()

    async def record_sign_in(self, event: SignInEvent) -> None:
        self._not_wired()

    async def failed_attempts(self, email: str, since: datetime) -> int:
        self._not_wired()

    async def list_sessions(self, ctx: Context, user_id: UserId) -> tuple[Session, ...]:
        self._not_wired()

    async def revoke(self, ctx: Context, session_id: SessionId) -> None:
        self._not_wired()

    async def revoke_all(self, ctx: Context, user_id: UserId, keep: SessionId | None = None) -> int:
        self._not_wired()

    async def mark_second_factor(self, ctx: Context, session_id: SessionId) -> None:
        self._not_wired()

    async def rotate(self, ctx: Context, session_id: SessionId) -> SessionGrant:
        self._not_wired()

    async def list_devices(self, ctx: Context, user_id: UserId) -> tuple[Device, ...]:
        self._not_wired()

    async def trust_device(self, ctx: Context, device_id: DeviceId, until: datetime) -> None:
        self._not_wired()

    async def forget_device(self, ctx: Context, device_id: DeviceId) -> None:
        self._not_wired()

    async def sign_in_events(
        self, ctx: Context, page: PageRequest, user_id: UserId | None = None
    ) -> PageOf[SignInEvent]:
        self._not_wired()
