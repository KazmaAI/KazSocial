"""What the chat apps' cards keep about one person: the text of cards on drafts made from their words.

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

#: The card messages of drafts made from the person's words.
_MINE = (
    "tenant_id = %s and body is not null and approval_request_id in ("
    "select c.approval_request_id from channel_approval_cards c "
    "join kazsocial_subject_items(%s, %s, %s) i on i.kind = 'draft' and i.id = c.draft_id "
    "where c.tenant_id = %s")
_FREE = (
    " and not kazsocial_legal_hold_keeps(%s, 'chat_messages', "
    "kazsocial_person_digest(%s, i.person_id))")


class ChannelSubjects(Adapter, ErasurePort):
    """Cards that show a person's words or name. The card's row stays; its text goes."""

    option_id = "channel.erasure.subjects"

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
                f"select count(*) from channel_messages where {_MINE})",
                (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id))
            return [ErasureReport(DataClass.APPROVALS, "channel_messages", total or 0)]

        return await self._run(ctx, work)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        key = network_key(subject)

        async def work(session):
            if key is None:
                return []
            return [("card", row) for row in await session.fetch_all(
                f"select body, created_at from channel_messages where {_MINE})",
                (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id))]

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
                f"update channel_messages set body = null where {_MINE}{_FREE})",
                (ctx.tenant_id, ctx.tenant_id, *key, ctx.tenant_id, ctx.tenant_id, ctx.tenant_id))
            return [ErasureReport(DataClass.APPROVALS, "channel_messages", changed)]

        return await self._run(ctx, work)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        return 0  # nothing here states a fact about the person

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        return 0  # conversations holds the restriction

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        return ErasureReport(data_class, "channel_messages", 0)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["channel_messages"]
