"""Privacy records and register-driven erasure, in Postgres.

``config`` holds ``database`` (a DatabasePort), ``digest`` (``async (ctx, subject) -> bytes``,
the keyed digest a subject is stored under) and ``audit`` (an AuditPort, when there is one).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Mapping
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, KazSocialError, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.modules.audit.ports import AuditEntry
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
    HoldPrecedence,
    LegalHoldRecord,
    PrivacyStorePort,
    ProcessingActivity,
    RetentionAction,
    RetentionRule,
    SubjectKind,
)


logger = logging.getLogger(__name__)


def _may(ctx: Context, permission: str) -> None:
    """A member needs the right. The system reads and acts on the person's own words."""
    if ctx.actor.kind is not ActorKind.SYSTEM:
        ctx.require(permission)


def _member(ctx: Context):
    return ctx.actor.id if ctx.actor.kind is ActorKind.MEMBER else None


def _missing() -> RefusedBeforeEffect:
    return RefusedBeforeEffect("There is no such record. لا يوجد سجل بهذا المعرّف.", reason="not_found")


class PostgresPrivacyStore(Adapter, PrivacyStorePort):
    """Privacy records in Postgres.

    retention_policies, legal_holds, data_subject_requests, consent_records and
    deletion_receipts. processing_records and breach_records are still stubs.
    """

    option_id = "privacy.store.postgres"

    async def _run(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
        return await database.transaction(ctx, work)

    async def _digest(self, ctx: Context, subject: DataSubject) -> bytes:
        digest = self.config.get("digest")
        if digest is None:
            raise ConfigError(
                "The key that identifies a person is not configured. مفتاح تعريف الشخص غير مهيأ.")
        return await digest(ctx, subject)

    async def _audit(self, ctx: Context, action: str, kind: str, target: object, **details) -> None:
        """After the write, and never in its way: a withdrawal stands also when this fails."""
        audit = self.config.get("audit")
        if audit is None:
            return
        try:
            await audit.append(ctx, AuditEntry(
                action, kind, str(target), ctx.actor, datetime.now(timezone.utc),
                trace_id=ctx.trace_id, details=details))
        except KazSocialError as exc:
            logger.warning("An audit entry was not written: %s (%s).", action, type(exc).__name__)

    # -- retention -------------------------------------------------------------

    async def set_retention(self, ctx: Context, rule: RetentionRule) -> None:
        ctx.require("retention.manage")

        async def work(session):
            await session.execute(
                "insert into retention_policies (id, tenant_id, data_class, keep_days, action, "
                "precedence, legal_basis, set_by) values (%s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, data_class) do update set keep_days = excluded.keep_days, "
                "action = excluded.action, precedence = excluded.precedence, "
                "legal_basis = excluded.legal_basis, set_by = excluded.set_by",
                (new_id(), ctx.tenant_id, rule.data_class.value, rule.keep_days, rule.action.value,
                 rule.precedence.value, rule.legal_basis, _member(ctx)),
            )

        await self._run(ctx, work)
        await self._audit(ctx, "retention.set", "data_class", rule.data_class.value,
                          keep_days=rule.keep_days, precedence=rule.precedence.value)

    # The rules, holds and consents are read by every decision that must obey them, so these
    # three reads ask no right. What a member may see is decided where it is shown.

    async def retention_rules(self, ctx: Context) -> list[RetentionRule]:

        async def work(session):
            rows = await session.fetch_all(
                "select * from retention_policies where tenant_id = %s order by data_class",
                (ctx.tenant_id,))
            return [
                RetentionRule(DataClass(r["data_class"]), r["keep_days"],
                              RetentionAction(r["action"]), HoldPrecedence(r["precedence"]),
                              r["legal_basis"] or "")
                for r in rows
            ]

        return await self._run(ctx, work)

    # -- holds -----------------------------------------------------------------

    async def place_hold(self, ctx: Context, hold: LegalHoldRecord) -> HoldId:
        ctx.require("legal_hold.place")
        kind = digest = None
        if hold.subject is not None:
            kind, digest = hold.subject.kind.value, await self._digest(ctx, hold.subject)

        async def work(session):
            await session.execute(
                "insert into legal_holds (id, tenant_id, name, reason, case_ref, data_classes, "
                "subject_kind, subject_key_hash, placed_by) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (hold.id, ctx.tenant_id, hold.case_ref or hold.reason[:80], hold.reason,
                 hold.case_ref, [item.value for item in hold.data_classes], kind, digest,
                 _member(ctx)),
            )
            return hold.id

        found = await self._run(ctx, work)
        await self._audit(ctx, "legal_hold.placed", "legal_hold", found)
        return found

    async def release_hold(self, ctx: Context, hold_id: HoldId, *, reason: str) -> None:
        ctx.require("legal_hold.release")
        if ctx.actor.kind is not ActorKind.MEMBER or not reason.strip():
            raise RefusedBeforeEffect(
                "A release says who and why. يجب أن يذكر الرفع من رفعه ولماذا.", reason="who_and_why")

        async def work(session):
            return await session.execute(
                "update legal_holds set released_at = now(), released_by = %s, release_reason = %s "
                "where tenant_id = %s and id = %s and released_at is null",
                (ctx.actor.id, reason, ctx.tenant_id, hold_id))

        if not await self._run(ctx, work):
            raise _missing()
        await self._audit(ctx, "legal_hold.released", "legal_hold", hold_id)

    async def active_holds(
        self, ctx: Context, *, subject: DataSubject | None = None
    ) -> list[LegalHoldRecord]:
        where, params = "", [ctx.tenant_id]
        if subject is not None:
            where = " and (subject_key_hash is null or (subject_kind = %s and subject_key_hash = %s))"
            params += [subject.kind.value, await self._digest(ctx, subject)]

        async def work(session):
            rows = await session.fetch_all(
                "select * from legal_holds where tenant_id = %s and released_at is null"
                f"{where} order by placed_at", tuple(params))
            return [
                LegalHoldRecord(
                    r["id"], r["reason"], r["placed_at"],
                    tuple(DataClass(item) for item in r["data_classes"] or ()),
                    # Only the digest is kept: the subject is named only when the caller named it.
                    subject if r["subject_key_hash"] is not None else None, r["case_ref"])
                for r in rows
            ]

        return await self._run(ctx, work)

    # -- requests --------------------------------------------------------------

    async def create_dsr(
        self, ctx: Context, kind: DsrKind, subject: DataSubject, *, due_at: datetime,
        channel: str = "web", source_ref=None,
    ) -> DsrId:
        _may(ctx, "dsr.manage")
        digest = await self._digest(ctx, subject)
        made = DsrId(new_id())

        async def work(session):
            stored = await session.fetch_value(
                "insert into data_subject_requests (id, tenant_id, kind, subject_kind, "
                "subject_key, subject_key_hash, channel, due_at, source_ref) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, source_ref) where source_ref is not null do nothing "
                "returning id",
                (made, ctx.tenant_id, kind.value, subject.kind.value, subject.key, digest,
                 channel, due_at, source_ref))
            if stored is not None:
                return None
            return await session.fetch_value(
                "select id from data_subject_requests where source_ref = %s", (source_ref,))

        earlier = await self._run(ctx, work)
        if earlier is not None:
            return DsrId(earlier)
        await self._audit(ctx, "dsr.received", "dsr", made, request=kind.value)
        return made

    async def update_dsr(self, ctx: Context, dsr_id: DsrId, status: DsrStatus, *, outcome: str = "") -> None:
        _may(ctx, "dsr.manage")
        closed = status in (DsrStatus.COMPLETED, DsrStatus.PARTIALLY_COMPLETED, DsrStatus.REJECTED)

        async def work(session):
            return await session.execute(
                "update data_subject_requests set status = %s, outcome = %s, "
                "handled_by = coalesce(%s, handled_by), "
                "completed_at = case when %s then now() else completed_at end "
                "where tenant_id = %s and id = %s",
                (status.value, outcome, _member(ctx), closed, ctx.tenant_id, dsr_id))

        if not await self._run(ctx, work):
            raise _missing()
        await self._audit(ctx, "dsr.updated", "dsr", dsr_id, status=status.value)

    async def get_dsr(self, ctx: Context, dsr_id: DsrId) -> DsrRecord | None:
        found = await self._requests(ctx, " and id = %s", (dsr_id,))
        return found[0] if found else None

    async def list_dsrs(self, ctx: Context, *, status: DsrStatus | None = None) -> list[DsrRecord]:
        if status is None:
            return await self._requests(ctx, "", ())
        return await self._requests(ctx, " and status = %s", (status.value,))

    async def _requests(self, ctx: Context, where: str, params: tuple) -> list[DsrRecord]:
        _may(ctx, "dsr.manage")

        async def work(session):
            rows = await session.fetch_all(
                f"select * from data_subject_requests where tenant_id = %s{where} "
                "order by due_at limit 500", (ctx.tenant_id, *params))
            return [
                DsrRecord(
                    DsrId(r["id"]), DsrKind(r["kind"]),
                    DataSubject(SubjectKind(r["subject_kind"]), r["subject_key"]),
                    DsrStatus(r["status"]), r["received_at"], r["due_at"], r["completed_at"],
                    r["outcome"] or "")
                for r in rows
            ]

        return await self._run(ctx, work)

    # -- consent ---------------------------------------------------------------

    async def record_consent(self, ctx: Context, record: ConsentRecord) -> UUID:
        if record.granted:
            _may(ctx, "consent.manage")  # a withdrawal asks no right: it is always possible
        digest = await self._digest(ctx, record.subject)
        made = new_id()

        async def work(session):
            # The database's clock: words are compared with the time of a withdrawal.
            # A message handled again stores nothing: the database keeps one for each.
            return await session.fetch_value(
                "insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, "
                "purpose, granted, method, evidence_ref, policy_version, recorded_at, "
                "withdrawn_at, recorded_by) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), "
                "case when %s then null else now() end, %s) "
                "on conflict do nothing returning id",
                (made, ctx.tenant_id, record.subject.kind.value, digest, record.purpose,
                 record.granted, record.method, record.evidence_ref, record.policy_version,
                 record.granted, _member(ctx)))

        if await self._run(ctx, work) is None:
            return made  # recorded by an earlier handling of the same message
        await self._audit(
            ctx, "consent.recorded" if record.granted else "consent.withdrawn", "consent", made,
            purpose=record.purpose, method=record.method)
        return made

    async def consents(self, ctx: Context, subject: DataSubject) -> list[ConsentRecord]:
        digest = await self._digest(ctx, subject)

        async def work(session):
            rows = await session.fetch_all(
                "select * from consent_records where tenant_id = %s and subject_kind = %s "
                "and subject_key_hash = %s order by recorded_at desc, "
                "(granted and withdrawn_at is null) asc limit 500",
                (ctx.tenant_id, subject.kind.value, digest))
            return [
                ConsentRecord(
                    subject, r["purpose"], r["granted"] and r["withdrawn_at"] is None,
                    r["recorded_at"], r["method"], r["evidence_ref"], r["policy_version"] or "")
                for r in rows
            ]

        return await self._run(ctx, work)

    # -- receipts --------------------------------------------------------------

    async def write_receipt(self, ctx: Context, receipt: DeletionReceipt) -> UUID:
        # No right of its own: whoever was allowed the deletion leaves its proof.
        made = new_id()
        reason = "dsr" if receipt.dsr_id else (
            "member_request" if ctx.actor.kind is ActorKind.MEMBER else "retention")
        reports = [
            {"data_class": r.data_class.value, "table": r.table, "affected": r.affected,
             "held": r.held}
            for r in receipt.reports
        ]

        async def work(session):
            await session.execute(
                "insert into deletion_receipts (id, tenant_id, dsr_id, reason, data_classes, "
                "reports, held_count, completed_at, digest) "
                "values (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)",
                (made, ctx.tenant_id, receipt.dsr_id, reason,
                 sorted({r.data_class.value for r in receipt.reports}), json.dumps(reports),
                 sum(r.held for r in receipt.reports), receipt.completed_at, receipt.digest))

        await self._run(ctx, work)
        return made

    async def receipts(self, ctx: Context, dsr_id: DsrId) -> list[DeletionReceipt]:
        _may(ctx, "dsr.manage")

        async def work(session):
            rows = await session.fetch_all(
                "select * from deletion_receipts where tenant_id = %s and dsr_id = %s "
                "order by completed_at", (ctx.tenant_id, dsr_id))
            return [
                DeletionReceipt(
                    dsr_id,
                    tuple(ErasureReport(DataClass(i["data_class"]), i["table"], i["affected"],
                                        i["held"]) for i in r["reports"]),
                    r["completed_at"], r["digest"])
                for r in rows
            ]

        return await self._run(ctx, work)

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
