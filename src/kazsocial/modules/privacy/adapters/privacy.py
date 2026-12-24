"""Privacy records and register-driven erasure, in Postgres."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.privacy.ports import (
    BreachRecord,
    ConsentRecord,
    DataClass,
    DataSubject,
    DeletionReceipt,
    DsrId,
    DsrKind,
    DsrRecord,
    DsrStatus,
    ErasurePort,
    ErasureReport,
    HoldId,
    LegalHoldRecord,
    PrivacyStorePort,
    ProcessingActivity,
    RetentionRule,
)


class PostgresPrivacyStore(Adapter, PrivacyStorePort):
    """Privacy records in Postgres. Stub: every method raises NotWired.

    retention_policies, legal_holds, data_subject_requests, consent_records, deletion_receipts,
    processing_records and breach_records.
    """

    option_id = "privacy.store.postgres"

    async def set_retention(self, ctx: Context, rule: RetentionRule) -> None:
        self._not_wired()

    async def retention_rules(self, ctx: Context) -> list[RetentionRule]:
        self._not_wired()

    async def place_hold(self, ctx: Context, hold: LegalHoldRecord) -> HoldId:
        self._not_wired()

    async def release_hold(self, ctx: Context, hold_id: HoldId, *, reason: str) -> None:
        self._not_wired()

    async def active_holds(
        self, ctx: Context, *, subject: DataSubject | None = None
    ) -> list[LegalHoldRecord]:
        self._not_wired()

    async def create_dsr(
        self, ctx: Context, kind: DsrKind, subject: DataSubject, *, due_at: datetime
    ) -> DsrId:
        self._not_wired()

    async def update_dsr(self, ctx: Context, dsr_id: DsrId, status: DsrStatus, *, outcome: str = "") -> None:
        self._not_wired()

    async def get_dsr(self, ctx: Context, dsr_id: DsrId) -> DsrRecord | None:
        self._not_wired()

    async def list_dsrs(self, ctx: Context, *, status: DsrStatus | None = None) -> list[DsrRecord]:
        self._not_wired()

    async def record_consent(self, ctx: Context, record: ConsentRecord) -> UUID:
        self._not_wired()

    async def consents(self, ctx: Context, subject: DataSubject) -> list[ConsentRecord]:
        self._not_wired()

    async def write_receipt(self, ctx: Context, receipt: DeletionReceipt) -> UUID:
        self._not_wired()

    async def receipts(self, ctx: Context, dsr_id: DsrId) -> list[DeletionReceipt]:
        self._not_wired()

    async def put_activity(self, ctx: Context, activity: ProcessingActivity) -> UUID:
        self._not_wired()

    async def activities(self, ctx: Context) -> list[ProcessingActivity]:
        self._not_wired()

    async def record_breach(self, ctx: Context, breach: BreachRecord) -> UUID:
        self._not_wired()

    async def breaches(self, ctx: Context) -> list[BreachRecord]:
        self._not_wired()


class PostgresTableEraser(Adapter, ErasurePort):
    """Register-driven erasure of Postgres tables. Stub: every method raises NotWired.

    Reaches every table kazsocial.db.registry marks as personal data, after the forget ledger records the
    request, and skips data classes under a legal hold.
    """

    option_id = "privacy.erasure.tables"

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        self._not_wired()

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        self._not_wired()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        self._not_wired()

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        self._not_wired()

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        self._not_wired()

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        self._not_wired()

    async def covered_tables(self, ctx: Context) -> list[str]:
        self._not_wired()
