"""What moderation keeps about one person's words: verdicts, their explanations and notes.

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

#: Verdicts on the person's messages or on drafts made from them.
_MINE = (
    "tenant_id = %s and subject_id in (select i.id from kazsocial_subject_items(%s, %s, %s) i "
    "where case when i.kind = 'interaction' "
    "then moderation_results.subject_type in ('network_post', 'private_message') "
    "else i.kind = 'draft_version' and moderation_results.subject_type = 'draft_version' end")
_FREE = " and not kazsocial_legal_hold_keeps(%s, i.hold_class, kazsocial_person_digest(%s, i.person_id))"


class ModerationSubjects(Adapter, ErasurePort):
    """Verdicts about a person's words. The verdict and scores stay; anything that quotes goes."""

    option_id = "moderation.erasure.subjects"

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
            total = await session.fetch_value(
                f"select count(*) from moderation_results where {_MINE})",
                (ctx.tenant_id, ctx.tenant_id, *key))
            return [ErasureReport(DataClass.NETWORK_CONTENT, "moderation_results", total or 0)]

        return await self._run(ctx, work)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        key = network_key(subject)

        async def work(session):
            if key is None:
                return []
            return [("verdict", row) for row in await session.fetch_all(
                "select stage, verdict, categories, override_note, created_at "
                f"from moderation_results where {_MINE})", (ctx.tenant_id, ctx.tenant_id, *key))]

        found = await self._run(ctx, work)

        async def stream() -> AsyncIterator[bytes]:
            for what, row in found:
                line = {"record": what, **dict(row)}
                yield json.dumps(line, ensure_ascii=False, default=str).encode() + b"\n"

        return stream()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        key = network_key(subject)
        if key is None:
            return []

        async def work(session):
            changed = await session.execute(
                "update moderation_results set override_note = '', categories = categories "
                "|| jsonb_build_object('reasons', '[]'::jsonb, 'results', coalesce(("
                "select jsonb_agg(item || '{\"explanation\": \"\", \"spans\": []}'::jsonb) "
                "from jsonb_array_elements(categories -> 'results') item), '[]'::jsonb)) "
                f"where {_MINE}{_FREE})",
                (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id, ctx.tenant_id))
            return [ErasureReport(DataClass.NETWORK_CONTENT, "moderation_results", changed)]

        return await self._run(ctx, work)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return 0  # nothing here states a fact about the person

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return 0  # conversations holds the restriction

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        return ErasureReport(data_class, "moderation_results", 0)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["moderation_results"]
