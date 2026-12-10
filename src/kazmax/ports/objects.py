"""Objects: files and media (uploads, X media, documents, exports, backups).

Every key an adapter writes starts with the tenant's id, so one
organisation's objects are never listed or read by another. An upload is not
usable until the malware scanner calls it clean (:class:`ScanPolicy`).
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from kazmax.kernel.context import Context
from kazmax.kernel.base import Port, tenantless


class ServerSideEncryption(StrEnum):
    """How the object store encrypts at rest."""

    NONE = "none"
    PROVIDER_MANAGED = "provider_managed"
    KMS = "kms"
    CUSTOMER_KEY = "customer_key"


class StorageClass(StrEnum):
    STANDARD = "standard"
    INFREQUENT = "infrequent"
    ARCHIVE = "archive"


class ScanStatus(StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"
    ERROR = "error"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class ObjectInfo:
    key: str
    size_bytes: int
    content_type: str
    sha256: str | None = None
    etag: str | None = None
    modified_at: datetime | None = None
    retain_until: datetime | None = None
    legal_hold: bool = False
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PutOptions:
    content_type: str = "application/octet-stream"
    metadata: Mapping[str, str] = field(default_factory=dict)
    encryption: ServerSideEncryption = ServerSideEncryption.PROVIDER_MANAGED
    storage_class: StorageClass = StorageClass.STANDARD
    retain_until: datetime | None = None


@dataclass(frozen=True, slots=True)
class ScanVerdict:
    status: ScanStatus
    engine: str
    engine_version: str = ""
    #: The signature that matched, when the file is infected.
    signature: str | None = None


@dataclass(frozen=True, slots=True)
class ScanPolicy:
    """What happens to an upload before it may be used."""

    #: An upload stays unusable until it is scanned clean.
    required: bool = True
    #: The largest upload scanned; a bigger one is refused, never passed unscanned.
    max_bytes: int = 100 * 1024 * 1024
    #: What an ``error`` verdict means: refuse (the default) or allow.
    refuse_on_error: bool = True


class ObjectStorePort(Port):
    """One object store."""

    @abstractmethod
    async def put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None) -> ObjectInfo:
        """Write *data* under the tenant's prefix."""

    @abstractmethod
    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes], options: PutOptions | None = None
    ) -> ObjectInfo:
        """Write a large object from *chunks* (multipart where the store has it)."""

    @abstractmethod
    async def get(self, ctx: Context, key: str) -> bytes:
        """The whole object."""

    @abstractmethod
    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        """The object, or a byte range of it, in chunks."""

    @abstractmethod
    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        """The object's details, or ``None`` when it does not exist."""

    @abstractmethod
    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        """Objects under *prefix*, in key order, after the key *after*."""

    @abstractmethod
    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        """Copy within the tenant's prefix."""

    @abstractmethod
    async def delete(self, ctx: Context, key: str) -> bool:
        """Delete one object; refused while it is under retention or a legal hold."""

    @abstractmethod
    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        """Delete every object under *prefix* (forget, retention and offboarding)."""

    @abstractmethod
    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        """A short-lived download address."""

    @abstractmethod
    async def presign_put(self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300) -> str:
        """A short-lived upload address."""

    @abstractmethod
    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        """Lock the object against deletion (object lock or immutability policy)."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the store answers."""


class MalwareScannerPort(Port):
    """Scans uploads before they are used."""

    @abstractmethod
    async def scan(self, ctx: Context, data: bytes, *, filename: str = "") -> ScanVerdict:
        """Scan one file held in memory."""

    @abstractmethod
    async def scan_stream(
        self, ctx: Context, chunks: AsyncIterator[bytes], *, filename: str = ""
    ) -> ScanVerdict:
        """Scan one file read in chunks."""

    @tenantless
    @abstractmethod
    async def signatures_version(self) -> str:
        """The version and date of the scanner's signatures."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the scanner answers."""
