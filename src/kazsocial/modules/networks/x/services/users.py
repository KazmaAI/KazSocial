"""X users: looked up, searched and kept current. Keyed by id, never by handle."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XPage, XReadOptions, XUser, XUserRef,
)


class XUserService:
    """Looks up X users for the inbox, memory and monitors."""

    def __init__(self, api: XApiPort, records: XContentRecordsPort) -> None:
        self._api = api
        self._records = records

    async def lookup(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> XUser:
        """One user by id."""
        not_wired("x.workflow.users.lookup")

    async def lookup_username(self, ctx: Context, account_id: XAccountId, username: str) -> XUser:
        """One user by handle."""
        not_wired("x.workflow.users.by_username")

    async def search(self, ctx: Context, account_id: XAccountId, query: str) -> XPage[XUser]:
        """Search users."""
        not_wired("x.workflow.users.search")

    async def followers(
        self, ctx: Context, account_id: XAccountId, x_user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Followers of a user."""
        not_wired("x.workflow.users.followers")

    async def following(
        self, ctx: Context, account_id: XAccountId, x_user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Who a user follows."""
        not_wired("x.workflow.users.following")

    async def relationship(
        self, ctx: Context, account_id: XAccountId, x_user: XUserRef,
    ) -> Mapping[str, bool]:
        """Follows, followed by, muted, blocked."""
        not_wired("x.workflow.users.relationship")

    async def blocked(self, ctx: Context, account_id: XAccountId) -> XPage[XUser]:
        """Accounts the account blocks."""
        not_wired("x.workflow.users.blocked")

    async def muted(self, ctx: Context, account_id: XAccountId) -> XPage[XUser]:
        """Accounts the account mutes."""
        not_wired("x.workflow.users.muted")

    async def refresh_profile(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> XUser:
        """Read a profile again and note a changed handle."""
        not_wired("x.workflow.users.refresh")

    async def affiliates(self, ctx: Context, account_id: XAccountId) -> XPage[XUser]:
        """Accounts affiliated with the organisation's account."""
        not_wired("x.workflow.users.affiliates")
