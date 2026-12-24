"""The post ledger in Postgres: quota counting and duplicate detection."""

from __future__ import annotations

from datetime import datetime, timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XDuplicateMatch, XPostRef, XPublicationId, XPublicationKind, XQuotaEntry, XQuotaEntryId,
    XQuotaPolicy, XQuotaPort, XQuotaReservation, XQuotaStatus,
)


class PostgresXQuotaLedger(Adapter, XQuotaPort):
    """The ``x_quota_ledger`` table. It never talks to X. Stub: every method raises NotWired.

    Port design from Kazma's ``x_api/ledger.py``: a deleted post still counts, and
    the duplicate check compares text folded by ``kazsocial.kernel.text.fold``.
    """

    option_id = "x.api.quota.ledger_postgres"

    # -- XQuotaPort --------------------------------------------------------

    async def reserve(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, text: str, *, at: datetime,
    ) -> XQuotaReservation:
        self._not_wired()

    async def confirm(
        self, ctx: Context, reservation_id: XQuotaEntryId, post: XPostRef,
        publication_id: XPublicationId | None = None,
    ) -> None:
        self._not_wired()

    async def release(self, ctx: Context, reservation_id: XQuotaEntryId, reason: str) -> None:
        self._not_wired()

    async def record_external(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, post: XPostRef, text: str,
        *, at: datetime,
    ) -> None:
        self._not_wired()

    async def mark_post_deleted(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> bool:
        self._not_wired()

    async def count_since(
        self, ctx: Context, account_id: XAccountId, since: datetime,
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> int:
        self._not_wired()

    async def find_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str, window: timedelta,
    ) -> XDuplicateMatch | None:
        self._not_wired()

    async def quota_status(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        self._not_wired()

    async def set_quota_policy(self, ctx: Context, account_id: XAccountId, policy: XQuotaPolicy) -> None:
        self._not_wired()

    async def quota_history(
        self, ctx: Context, account_id: XAccountId, page: PageRequest,
    ) -> PageOf[XQuotaEntry]:
        self._not_wired()

    async def record_read(
        self, ctx: Context, account_id: XAccountId, operation_id: str, units: int,
    ) -> None:
        self._not_wired()

    async def reads_since(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        self._not_wired()
