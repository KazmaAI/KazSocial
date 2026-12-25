"""The hash-chained audit log in Postgres.

An entry says who did what to which record. It never holds the words of a
message: details keep numbers, flags and single identifiers only. Entries are
written by ``kazsocial_audit_append`` (0002), and the chain is checked by the
same expression.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import AsyncIterator, Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, RefusedBeforeEffect
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.audit.ports import (
    GENESIS_HASH,
    AuditEntry,
    AuditLogPort,
    AuditQuery,
    AuditRecord,
    AuditSeal,
    ChainReport,
    ExportFormat,
)

#: A key that names words or a secret: its value is never kept.
_WORDS = re.compile(
    r"text|body|content|message|words|quote|title|note|reason|token|secret|password|authori[sz]ation|cookie",
    re.IGNORECASE)
_IDENTIFIER = re.compile(r"[^\s]{0,100}")
_REMOVED = "[removed]"
_PAGE = 500
_FORMULA = ("=", "+", "-", "@")
_COLUMNS = (
    "seq", "id", "occurred_at", "actor_kind", "actor_id", "workspace_id", "action", "target_type",
    "target_id", "ip", "user_agent", "trace_id", "via", "details", "prev_hash", "row_hash",
)
#: What 0002_append hashes, written again over the stored columns.
_HASH = (
    "sha256(convert_to(jsonb_build_object("
    "'tenant_id', tenant_id, 'seq', seq, "
    "'occurred_at', to_char(occurred_at at time zone 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"'), "
    "'actor_kind', actor_kind, 'actor_id', actor_id, 'workspace_id', workspace_id, "
    "'action', action, 'target_type', target_type, 'target_id', target_id, "
    "'trace_id', trace_id, 'details', details, "
    "'prev_hash', encode(prev_hash, 'hex'))::text, 'UTF8'))"
)


def _masked(value: object, depth: int = 0) -> object:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Mapping) and depth < 3:
        return {str(key)[:100]: _REMOVED if _WORDS.search(str(key)) else _masked(item, depth + 1)
                for key, item in list(value.items())[:50]}
    if isinstance(value, (list, tuple)) and depth < 3:
        return [_masked(item, depth + 1) for item in value[:50]]
    text = str(value)
    return text if _IDENTIFIER.fullmatch(text) else _REMOVED


def _record(row: Mapping) -> AuditRecord:
    workspace = row["workspace_id"]
    entry = AuditEntry(
        action=row["action"], target_type=row["target_type"], target_id=row["target_id"],
        actor=Actor(ActorKind(row["actor_kind"]), row["actor_id"]), occurred_at=row["occurred_at"],
        workspace_id=None if workspace is None else WorkspaceId(workspace),
        ip=None if row["ip"] is None else str(row["ip"]), user_agent=row["user_agent"],
        trace_id=row["trace_id"], via=row["via"], details=row["details"])
    return AuditRecord(row["id"], row["seq"], entry, bytes(row["prev_hash"]), bytes(row["row_hash"]))


def _flat(record: AuditRecord) -> dict[str, object]:
    entry = record.entry
    return {
        "seq": record.seq, "id": str(record.id), "occurred_at": entry.occurred_at.isoformat(),
        "actor_kind": entry.actor.kind.value,
        "actor_id": None if entry.actor.id is None else str(entry.actor.id),
        "workspace_id": None if entry.workspace_id is None else str(entry.workspace_id),
        "action": entry.action, "target_type": entry.target_type, "target_id": entry.target_id,
        "ip": entry.ip, "user_agent": entry.user_agent, "trace_id": entry.trace_id, "via": entry.via,
        "details": dict(entry.details), "prev_hash": record.prev_hash.hex(),
        "row_hash": record.row_hash.hex(),
    }


def _cell(value: object) -> str:
    """A spreadsheet reads a cell that starts like a formula as one: it is made plain text."""
    if value is None:
        return ""
    text = json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else str(value)
    if text.lstrip().startswith(_FORMULA) or text.startswith(("\t", "\r")):
        return "'" + text
    return text


def _csv(rows: list[list[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue().encode("utf-8")


class PostgresAuditLog(Adapter, AuditLogPort):
    """Hash-chained audit log in Postgres. Sealing is not wired.

    audit_log rows appended under a per-tenant advisory lock; row_hash is SHA-256 over the canonical JSON
    of the entry and prev_hash. A trigger refuses update, delete and truncate.
    """

    option_id = "audit.log.postgres"

    async def _run(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The audit log needs a database. سجل التدقيق يحتاج قاعدة بيانات.")
        return await database.transaction(ctx, work)

    async def _may(self, session, ctx: Context, permission: str, workspace, *, system: bool = False) -> None:
        if system and ctx.actor.kind is ActorKind.SYSTEM:
            return
        if ctx.actor.kind is not ActorKind.MEMBER or not await session.fetch_value(
            "select kazsocial_member_may(%s, %s, %s, %s)",
            (ctx.tenant_id, ctx.actor.id, permission, workspace),
        ):
            raise NotPermitted(permission)

    async def _write(self, session, ctx: Context, workspace, action: str, target_type: str,
                     target_id: str | None, details: Mapping[str, object]):
        return await session.fetch_value(
            "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
            (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, workspace, action, target_type, target_id,
             json.dumps(details, ensure_ascii=False), ctx.trace_id))

    async def append(self, ctx: Context, entry: AuditEntry) -> AuditRecord:
        # The log names the actor of the request, never one the caller writes down.
        workspace = entry.workspace_id or ctx.workspace_id
        if entry.actor != ctx.actor or (ctx.workspace_id is not None and workspace != ctx.workspace_id):
            raise RefusedBeforeEffect(
                "An entry is written by its own actor, in its own workspace. "
                "يكتب القيد صاحبه في مساحة عمله.", reason="not_the_actor")
        names = (entry.action, entry.target_type, entry.target_id or "")
        if not (entry.action and entry.target_type and all(map(_IDENTIFIER.fullmatch, names))):
            raise RefusedBeforeEffect(
                "An entry names things by identifiers, not by words. يسمي القيد الأشياء بمعرفاتها.",
                reason="not_an_identifier")
        details = _masked(dict(entry.details))
        if entry.via:
            details["via"] = _masked(entry.via)
        if entry.ip:
            details["ip"] = _masked(entry.ip)

        async def work(session):
            written = await self._write(
                session, ctx, workspace, entry.action, entry.target_type, entry.target_id, details)
            return await session.fetch_one(
                "select * from audit_log where tenant_id = %s and id = %s", (ctx.tenant_id, written))

        return _record(await self._run(ctx, work))

    async def _page(self, session, ctx: Context, query: AuditQuery, after: int, top: int | None,
                    limit: int) -> list:
        wanted = ["tenant_id = %s", "seq > %s"]
        values: list[object] = [ctx.tenant_id, after]
        for clause, value in (
            ("seq <= %s", top), ("occurred_at >= %s", query.since), ("occurred_at < %s", query.until),
            ("action = any(%s)", list(query.actions) or None), ("actor_id = %s", query.actor_id),
            ("target_type = %s", query.target_type), ("target_id = %s", query.target_id),
            ("workspace_id = %s", ctx.workspace_id or query.workspace_id),
        ):
            if value is not None:
                wanted.append(clause)
                values.append(value)
        return await session.fetch_all(
            "select * from audit_log where " + " and ".join(wanted) + " order by seq limit %s",
            (*values, limit))

    def _own_workspace(self, ctx: Context, query: AuditQuery) -> None:
        if ctx.workspace_id is not None and query.workspace_id not in (None, ctx.workspace_id):
            raise NotPermitted("audit.view")

    async def query(self, ctx: Context, query: AuditQuery) -> list[AuditRecord]:
        self._own_workspace(ctx, query)

        async def work(session):
            await self._may(session, ctx, "audit.view", ctx.workspace_id)
            return await self._page(
                session, ctx, query, query.after_seq or 0, None, max(1, min(query.limit, 1000)))

        return [_record(row) for row in await self._run(ctx, work)]

    async def head(self, ctx: Context) -> AuditRecord | None:
        async def work(session):
            await self._may(session, ctx, "audit.view", None, system=True)
            return await session.fetch_one(
                "select * from audit_log where tenant_id = %s order by seq desc limit 1", (ctx.tenant_id,))

        row = await self._run(ctx, work)
        return None if row is None else _record(row)

    async def verify_chain(
        self, ctx: Context, *, from_seq: int | None = None, to_seq: int | None = None
    ) -> ChainReport:
        first = max(1, from_seq or 1)

        async def work(session):
            # The answer is sequence numbers only; the platform's scheduled check is let in.
            await self._may(session, ctx, "audit.view", None, system=True)
            return await session.fetch_one(
                "select count(*) as checked, min(seq) as first_seq, max(seq) as last_seq, "
                "min(seq) filter (where again is distinct from row_hash "
                "or prev_hash is distinct from coalesce(before_hash, %s) "
                "or seq <> coalesce(before_seq, 0) + 1) as broken_at from ("
                "select seq, prev_hash, row_hash, " + _HASH + " as again, "
                "lag(row_hash) over (order by seq) as before_hash, "
                "lag(seq) over (order by seq) as before_seq from audit_log "
                "where tenant_id = %s and seq >= %s and (%s::bigint is null or seq <= %s)"
                ") chain where seq >= %s",
                (GENESIS_HASH, ctx.tenant_id, first - 1, to_seq, to_seq, first))

        row = await self._run(ctx, work)
        return ChainReport(row["checked"], row["first_seq"], row["last_seq"], row["broken_at"])

    async def export(self, ctx: Context, query: AuditQuery, fmt: ExportFormat) -> AsyncIterator[bytes]:
        if fmt not in (ExportFormat.CSV, ExportFormat.JSON, ExportFormat.JSON_LINES):
            raise RefusedBeforeEffect(
                "That export format is not available. صيغة التصدير غير متاحة.", reason="unknown_format")
        self._own_workspace(ctx, query)

        async def begin(session):
            await self._may(session, ctx, "audit.export", ctx.workspace_id)
            written = await self._write(
                session, ctx, ctx.workspace_id, "audit.exported", "audit_log", None, {"format": fmt.value})
            # The file ends at the entry that records it.
            return await session.fetch_value(
                "select seq from audit_log where tenant_id = %s and id = %s", (ctx.tenant_id, written))

        top = await self._run(ctx, begin)

        async def records() -> AsyncIterator[AuditRecord]:
            after = query.after_seq or 0
            while True:
                async def work(session, after=after):
                    return await self._page(session, ctx, query, after, top, _PAGE)

                rows = await self._run(ctx, work)
                for row in rows:
                    yield _record(row)
                if len(rows) < _PAGE:
                    return
                after = rows[-1]["seq"]

        async def file() -> AsyncIterator[bytes]:
            if fmt is ExportFormat.CSV:
                yield b"\xef\xbb\xbf" + _csv([list(_COLUMNS)])  # The mark lets a spreadsheet read Arabic.
                async for record in records():
                    flat = _flat(record)
                    yield _csv([[_cell(flat[name]) for name in _COLUMNS]])
                return
            array = fmt is ExportFormat.JSON
            between = b""
            if array:
                yield b"["
            async for record in records():
                line = json.dumps(_flat(record), ensure_ascii=False).encode("utf-8")
                yield between + line if array else line + b"\n"
                between = b",\n"
            if array:
                yield b"]\n"

        return file()

    async def seal(self, ctx: Context) -> AuditSeal:
        self._not_wired()
