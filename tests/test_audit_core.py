"""The audit service and its Postgres log. No database: made-up rows only."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.audit.adapters.audit import PostgresAuditLog
from kazsocial.modules.audit.ports import AuditEntry, AuditQuery
from kazsocial.modules.audit.services.service import AuditService


def run(work):
    return asyncio.run(work)


def context(kind: ActorKind = ActorKind.MEMBER) -> Context:
    return Context(TenantId(uuid4()), Actor(kind, uuid4()), "trace")


def row(**changes) -> dict:
    held = {
        "id": uuid4(), "seq": 1, "occurred_at": datetime(2026, 1, 1, tzinfo=UTC), "actor_kind": "member",
        "actor_id": uuid4(), "workspace_id": None, "action": "thing.done", "target_type": "=cmd",
        "target_id": "+1", "ip": None, "user_agent": None, "trace_id": "-t", "via": None, "details": {},
        "prev_hash": bytes(32), "row_hash": b"\x01" * 32,
    }
    return {**held, **changes}


class Session:
    def __init__(self, may: bool = True, rows=()) -> None:
        self.may, self.rows, self.sql, self.params = may, list(rows), [], []

    async def fetch_value(self, sql, params=()):
        self.sql.append(sql)
        self.params.append(params)
        return uuid4() if "audit_append" in sql else self.may

    async def fetch_one(self, sql, params=()):
        self.sql.append(sql)
        return self.rows[0] if self.rows else None

    async def fetch_all(self, sql, params=()):
        self.sql.append(sql)
        found, self.rows = self.rows, []
        return found


class Database:
    def __init__(self, session) -> None:
        self.session = session

    async def transaction(self, ctx, work):
        return await work(self.session)


def service(session) -> AuditService:
    return AuditService(PostgresAuditLog({"database": Database(session)}))


def read(stream_of) -> str:
    async def work():
        return b"".join([piece async for piece in await stream_of])

    return run(work()).decode("utf-8-sig")


def test_reading_needs_the_right() -> None:
    for session, ctx in ((Session(may=False), context()), (Session(), context(ActorKind.API_KEY))):
        with pytest.raises(NotPermitted):
            run(service(session).search(ctx, AuditQuery()))
    with pytest.raises(NotPermitted):
        read(service(Session(may=False)).export_csv(context(), AuditQuery()))


def test_an_entry_names_its_own_actor_and_holds_no_words() -> None:
    session = Session(rows=[row()])
    ctx = context()
    entry = AuditEntry(
        "draft.sent", "draft", "d1", ctx.actor, datetime.now(UTC),
        details={"count": 2, "text": "made-up", "note": "made up words", "state": "sent"})
    run(service(session).record(ctx, entry))
    sent = json.loads(next(p for p, s in zip(session.params, session.sql) if "audit_append" in s)[7])
    assert sent == {"count": 2, "text": "[removed]", "note": "[removed]", "state": "sent"}
    with pytest.raises(RefusedBeforeEffect):
        run(service(Session()).record(context(), entry))


def test_an_exported_cell_is_never_a_formula() -> None:
    session = Session(rows=[row()])
    text = read(service(session).export_csv(context(), AuditQuery()))
    assert "'=cmd" in text and "'+1" in text and "'-t" in text
    assert any("audit_append" in sql for sql in session.sql)


def test_json_lines_carry_the_hashes() -> None:
    text = read(service(Session(rows=[row()])).export_json(context(), AuditQuery()))
    found = json.loads(text.splitlines()[0])
    assert found["row_hash"] == "01" * 32 and found["seq"] == 1


def test_the_chain_is_recomputed_the_way_it_was_written() -> None:
    session = Session(rows=[{"checked": 2, "first_seq": 1, "last_seq": 2, "broken_at": 2}])
    report = run(service(session).verify_chain(context(ActorKind.SYSTEM)))
    assert report.broken_at == 2
    assert "jsonb_build_object" in session.sql[-1] and "lag(row_hash)" in session.sql[-1]
