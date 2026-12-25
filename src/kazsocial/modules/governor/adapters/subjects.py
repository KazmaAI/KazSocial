"""What the governor keeps about one person: escalations and decisions.

``config`` holds ``database`` (a DatabasePort). A person is found by their network and id through
conversations' own functions, and what a legal hold keeps is left, class by class.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Mapping
from datetime import datetime

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.privacy.ports import (
    DataClass,
    DataSubject,
    ErasurePort,
    ErasureReport,
    network_key,
)

_ITEMS = "(select i.id from kazsocial_subject_items(%s, %s, %s) i where i.kind = 'interaction')"
_PEOPLE = "(select kazsocial_subject_people(%s, %s, %s))"
#: A row about the person, by their row or by one of their messages.
_MINE = f"tenant_id = %s and (person_id in {_PEOPLE} or interaction_id in {_ITEMS})"
_FREE = (
    " and not exists (select 1 from kazsocial_subject_people(%s, %s, %s) p "
    "where kazsocial_legal_hold_keeps(%s, 'approvals', kazsocial_person_digest(%s, p)))")


def _mine(ctx: Context, key: tuple[str, str]) -> tuple:
    return (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id, *key)


class GovernorSubjects(Adapter, ErasurePort):
    """Escalations and decisions about a person. The rows stay as proof; their words go."""

    option_id = "governor.erasure.subjects"

    async def _run(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
        return await database.transaction(ctx, work)

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        key = network_key(subject)
        if key is None:
            return []

        async def work(session):
            return [
                ErasureReport(DataClass.APPROVALS, table, await session.fetch_value(
                    f"select count(*) from {table} where {_MINE}", _mine(ctx, key)) or 0)
                for table in ("escalations", "governor_decisions")
            ]

        return await self._run(ctx, work)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        key = network_key(subject)

        async def work(session):
            if key is None:
                return []
            rows = [("escalation", row) for row in await session.fetch_all(
                "select trigger, state, reason, resolution, raised_at from escalations "
                f"where {_MINE}", _mine(ctx, key))]
            rows += [("decision", row) for row in await session.fetch_all(
                "select action, outcome, reason_en, reason_ar, decided_at "
                f"from governor_decisions where {_MINE}", _mine(ctx, key))]
            return rows

        found = await self._run(ctx, work)

        async def stream() -> AsyncIterator[bytes]:
            for what, row in found:
                line = {"record": what, **dict(row)}
                yield json.dumps(line, ensure_ascii=False, default=str).encode() + b"\n"

        return stream()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        """Blank the wording. The person's row id, the outcome and the time stay, so that
        limits, blocks and stops still hold. The database is asked about holds."""
        key = network_key(subject)
        if key is None:
            return []

        async def work(session):
            params = (*_mine(ctx, key), ctx.tenant_id, *key, ctx.tenant_id, ctx.tenant_id)
            escalations = await session.execute(
                f"update escalations set reason = '', resolution = '' where {_MINE}{_FREE}", params)
            decisions = await session.execute(
                f"update governor_decisions set reason_en = '', reason_ar = '' "
                f"where {_MINE}{_FREE}", params)
            return [
                ErasureReport(DataClass.APPROVALS, "escalations", escalations),
                ErasureReport(DataClass.APPROVALS, "governor_decisions", decisions),
            ]

        return await self._run(ctx, work)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return 0  # nothing here states a fact about the person

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return 0  # conversations holds the restriction

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        return ErasureReport(data_class, "escalations", 0)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["escalations", "governor_decisions"]
