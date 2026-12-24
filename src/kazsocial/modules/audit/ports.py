"""Audit: the append-only, hash-chained record of who did what, and its forwarding.

Each tenant's log is one chain: every record carries the hash of the one
before it, so a changed or removed record breaks the chain where it happened.
The database refuses ``update`` and ``delete`` on ``audit_log``. The log can
be exported (CSV and JSON) and forwarded to a SIEM.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from kazsocial.kernel.context import Actor, Context
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.kernel.base import Port, tenantless

#: The hash of the record before a tenant's first record.
GENESIS_HASH = bytes(32)


class ExportFormat(StrEnum):
    CSV = "csv"
    JSON = "json"
    JSON_LINES = "jsonl"
    CEF = "cef"  # ArcSight Common Event Format, for SIEMs that want it
    LEEF = "leef"  # IBM QRadar Log Event Extended Format


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """What happened. ``details`` is masked by key and by value before it is written."""

    action: str
    target_type: str
    target_id: str | None
    actor: Actor
    occurred_at: datetime
    workspace_id: WorkspaceId | None = None
    ip: str | None = None
    user_agent: str | None = None
    trace_id: str | None = None
    #: The approval, chat app or API key the action came through.
    via: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AuditRecord:
    id: UUID
    seq: int
    entry: AuditEntry
    prev_hash: bytes
    row_hash: bytes


@dataclass(frozen=True, slots=True)
class AuditQuery:
    since: datetime | None = None
    until: datetime | None = None
    actions: Sequence[str] = ()
    actor_id: UUID | None = None
    target_type: str | None = None
    target_id: str | None = None
    workspace_id: WorkspaceId | None = None
    after_seq: int | None = None
    limit: int = 1000


@dataclass(frozen=True, slots=True)
class ChainReport:
    checked: int
    first_seq: int | None
    last_seq: int | None
    #: The first record whose hash does not follow, or ``None`` when the chain holds.
    broken_at: int | None = None


@dataclass(frozen=True, slots=True)
class AuditSeal:
    """A signed checkpoint of the chain's head, to keep outside the database."""

    seq: int
    head_hash: bytes
    sealed_at: datetime
    signature: bytes
    key_version: int


class AuditLogPort(Port):
    """The tenant's audit log."""

    @abstractmethod
    async def append(self, ctx: Context, entry: AuditEntry) -> AuditRecord:
        """Add one record at the head of the chain (serialised per tenant)."""

    @abstractmethod
    async def query(self, ctx: Context, query: AuditQuery) -> list[AuditRecord]:
        """Records in sequence order."""

    @abstractmethod
    async def head(self, ctx: Context) -> AuditRecord | None:
        """The newest record."""

    @abstractmethod
    async def verify_chain(
        self, ctx: Context, *, from_seq: int | None = None, to_seq: int | None = None
    ) -> ChainReport:
        """Recompute every hash in the range and report the first break."""

    @abstractmethod
    async def export(self, ctx: Context, query: AuditQuery, fmt: ExportFormat) -> AsyncIterator[bytes]:
        """The records as a file, with the chain's hashes so the export can be checked."""

    @abstractmethod
    async def seal(self, ctx: Context) -> AuditSeal:
        """Sign the head of the chain."""


class SiemForwarderPort(Port):
    """Sends audit records (and security events) to a SIEM."""

    @abstractmethod
    async def forward(self, ctx: Context, records: Sequence[AuditRecord]) -> int:
        """Send *records*; return how many the SIEM accepted."""

    @abstractmethod
    async def test_connection(self, ctx: Context) -> bool:
        """Send a test event to the tenant's destination."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the destination answers."""
