"""Storage: the database, vectors, objects and the cache.

This module's contracts, merged from four legacy port files (docs/08-modules.md):

* Storage: the database every area keeps its rows in, and its migrations.

  Postgres (with pgvector) is the store for production. Every tenant table has
  row-level security, and every transaction binds its tenant first
  (:data:`TENANT_BIND_SQL`), so a query that forgets the tenant reads nothing
  instead of another organisation's rows. The setting is local to the
  transaction, so a pooled connection never carries a tenant into the next one.

  SQLite is a development mode only: it has no row security and must never hold
  an organisation's real data.

* Vectors: meaning search over memory and knowledge.

  pgvector, inside the one Postgres database, is the default: a forget or a
  retention rule then acts in one place (docs/04-decisions.md, decision 4).
  Every other store is an option for organisations that already run one. An
  adapter keeps each tenant apart, by a collection per tenant or a tenant
  filter on every call, and never answers across tenants.

* Objects: files and media (uploads, X media, documents, exports, backups).

  Every key an adapter writes starts with the tenant's id, so one
  organisation's objects are never listed or read by another. An upload is not
  usable until the malware scanner calls it clean (:class:`ScanPolicy`).

* Cache: short-lived values shared between requests and processes.

  A cache is never the only copy of anything. Every key is namespaced by its
  tenant (:func:`tenant_key`), so one organisation never reads another's entry,
  and clearing a tenant removes all of its entries.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, Protocol, TypeVar

from kazsocial.kernel.base import Port, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, KazSocialError
from kazsocial.kernel.ids import TenantId


# ============================================================================
# storage
# ============================================================================

#: The source of the migrations in ``kazsocial/db/migrations``, until they move into modules.
LEGACY_SOURCE: Final = "legacy"

T = TypeVar("T")

#: One row, as column name to value.
Row = Mapping[str, Any]
#: Statement parameters, positional or named.
Params = Sequence[Any] | Mapping[str, Any]

#: The first statement of every transaction. Row security reads this setting,
#: and ``true`` makes it local to the transaction.
TENANT_BIND_SQL = "select set_config('kazsocial.tenant_id', $1, true)"


# -- "could not tell" is not "no" --------------------------------------------------
#
# A read that failed answers nothing. It never ends work for good, never
# releases a person's text, never counts as an answer and never permits a send.


class StorageUnavailable(ConfigError):
    """The database could not be asked: no connection, or no free place in the pool."""

    code = "storage_unavailable"


class CouldNotTell(KazSocialError):
    """A step could not read what it needs, so it has no answer yet.

    It is not a refusal. The caller keeps the work, gives its claim back and
    tries again later. It is never a permission either.
    """

    code = "could_not_tell"

    def __init__(self, what: str) -> None:
        super().__init__(
            f"Could not read {what}. It will be tried again. "
            "تعذّرت القراءة. ستُعاد المحاولة."
        )


class NotYet(CouldNotTell):
    """Nothing left, and it may be tried again from ``not_before``.

    Every caller that keeps work it could not read keeps this one too, and
    waits until that time.
    """

    def __init__(self, not_before: datetime) -> None:
        KazSocialError.__init__(
            self,
            "The platform asks to wait. It will be tried again. "
            "طلبت المنصة الانتظار. ستُعاد المحاولة.",
        )
        self.not_before = not_before


async def tenant_active(database: object, ctx: object) -> bool:
    """Whether the organisation of *ctx* is active, read now.

    False means it is suspended, or no longer there. A failed read raises
    ``CouldNotTell``: it is never an answer either way.
    """

    async def work(session):
        return await session.fetch_value(  # type: ignore[attr-defined]
            "select kazsocial_tenant_active(%s)", (ctx.tenant_id,),
        )

    try:
        found = await database.transaction(ctx, work)  # type: ignore[attr-defined]
    except Exception as exc:
        raise CouldNotTell("the organisation's status") from exc
    return found is True


#: Driver errors that mean the database did not answer. Named, so this file
#: imports no driver.
_DRIVER_SILENCE = frozenset({"OperationalError", "InterfaceError"})


def could_not_tell(exc: BaseException) -> bool:
    """True when *exc* says a read did not happen, not that the answer is no."""
    if isinstance(exc, (CouldNotTell, StorageUnavailable, ConnectionError)):
        return True
    if getattr(exc, "reason", None) in ("setting_unreadable", "could_not_tell"):
        return True
    # The stop switch that could not be read is raised as engaged, scope unknown.
    if getattr(exc, "code", None) == "kill_switch_engaged" and getattr(exc, "scope", None) == "unknown":
        return True
    return any(
        base.__name__ in _DRIVER_SILENCE and base.__module__.startswith("psycopg")
        for base in type(exc).__mro__
    )


def is_answer(exc: BaseException) -> bool:
    """True when *exc* is a deliberate answer of KazSocial: a real no."""
    return isinstance(exc, KazSocialError) and not could_not_tell(exc)


class Isolation(StrEnum):
    """Transaction isolation levels."""

    READ_COMMITTED = "read committed"
    REPEATABLE_READ = "repeatable read"
    SERIALIZABLE = "serializable"


class PoolMode(StrEnum):
    """How connections are pooled."""

    #: The driver's own pool inside each process.
    BUILTIN = "builtin"
    #: PgBouncer in transaction mode. Safe because the tenant is bound per transaction.
    PGBOUNCER_TRANSACTION = "pgbouncer_transaction"
    #: Amazon RDS Proxy.
    RDS_PROXY = "rds_proxy"


class DatabaseAuth(StrEnum):
    """How KazSocial signs in to the database."""

    #: A password held in the vault; settings hold only its reference.
    PASSWORD = "password"
    CLIENT_CERTIFICATE = "client_certificate"
    AWS_IAM = "aws_iam"
    AZURE_ENTRA = "azure_entra"
    GCP_IAM = "gcp_iam"


@dataclass(frozen=True, slots=True)
class PoolSettings:
    """The connection pool of one process.

    ``min_size`` and ``max_size`` are bounded by the settings the storage
    module declares (``storage.pool.*``): 0 to 100 and 1 to 100. An idle
    connection above ``min_size`` is closed after ``idle_timeout_s``, and any
    connection is replaced after ``max_lifetime_s``.
    """

    mode: PoolMode = PoolMode.BUILTIN
    min_size: int = 1
    max_size: int = 10
    acquire_timeout_s: float = 10.0
    statement_timeout_ms: int = 30_000
    idle_in_transaction_timeout_ms: int = 60_000
    idle_timeout_s: float = 300.0
    max_lifetime_s: float = 1800.0


@dataclass(frozen=True, slots=True)
class PoolStats:
    size: int
    idle: int
    in_use: int
    waiting: int


@dataclass(frozen=True, slots=True)
class ReplicaStatus:
    name: str
    healthy: bool
    lag_s: float | None = None


@dataclass(frozen=True, slots=True)
class MigrationRecord:
    """``schema_migrations``: one migration file, applied or not.

    A version is unique within its source: a module's id, or :data:`LEGACY_SOURCE`.
    """

    version: str
    name: str
    checksum: str
    applied_at: datetime | None = None
    source: str = "legacy"


class Session(Protocol):
    """The statements of one transaction, already bound to its tenant."""

    async def execute(self, sql: str, params: Params = ()) -> int: ...

    async def execute_many(self, sql: str, rows: Sequence[Params]) -> int: ...

    async def fetch_all(self, sql: str, params: Params = ()) -> list[Row]: ...

    async def fetch_one(self, sql: str, params: Params = ()) -> Row | None: ...

    async def fetch_value(self, sql: str, params: Params = ()) -> Any: ...


#: What every transaction of this context takes before it takes a connection.
_GATE: ContextVar[AbstractAsyncContextManager | None] = ContextVar(
    "kazsocial_connection_gate", default=None,
)


@contextmanager
def connections_limited(gate: AbstractAsyncContextManager) -> Iterator[None]:
    """Every transaction this context starts, and its child tasks, enters *gate* first.

    A poll uses it so that its adapter's own database work counts in the
    poller's share of the pool. *gate* must let a context that is already
    inside it enter again, or a transaction opened there would wait for itself.
    """
    token = _GATE.set(gate)
    try:
        yield
    finally:
        _GATE.reset(token)


def connection_gate() -> AbstractAsyncContextManager:
    """What an adapter enters around each connection it takes from its pool."""
    return _GATE.get() or nullcontext()


class DatabasePort(Port):
    """The relational store of every area.

    An adapter enters :func:`connection_gate` around each connection it takes
    from its pool, and not again for a transaction nested in one it holds.
    """

    @abstractmethod
    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
        timeout_s: float | None = None,
    ) -> T:
        """Run *work* in one transaction bound to ``ctx.tenant_id``; roll back if it raises."""

    @abstractmethod
    async def read(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        max_lag_s: float | None = None,
    ) -> T:
        """Run read-only *work*, on a replica when one is fresher than *max_lag_s*."""

    @abstractmethod
    async def copy_out(
        self, ctx: Context, table: str, columns: Sequence[str], *, where: str = "", params: Params = ()
    ) -> AsyncIterator[bytes]:
        """Stream the tenant's rows of *table* as CSV (exports and subject access)."""

    @abstractmethod
    async def copy_in(
        self, ctx: Context, table: str, columns: Sequence[str], rows: AsyncIterator[bytes]
    ) -> int:
        """Load CSV rows into *table* for the tenant; return how many were loaded."""

    @abstractmethod
    async def notify(self, ctx: Context, channel: str, payload: str) -> None:
        """Wake listeners on *channel* (for example the outbox dispatcher) after commit."""

    @tenantless
    @abstractmethod
    async def listen(self, channel: str) -> AsyncIterator[str]:
        """Payloads sent to *channel*, for install-wide loops such as the dispatcher."""

    @tenantless
    @abstractmethod
    async def dispatcher_transaction(self, work: Callable[[Session], Awaitable[T]]) -> T:
        """Run *work* as the dispatcher role, which may only call the claim functions.

        Claiming jobs, events and due schedules spans tenants. The dispatcher
        role hands out ``(tenant_id, id)`` pairs and reads no tenant data;
        each claimed item then runs in its own tenant-bound transaction.
        """

    @tenantless
    @abstractmethod
    async def tenant_ids(self) -> list[TenantId]:
        """Every organisation's id, through ``kazsocial_tenant_ids()``.

        Another module that must walk every organisation (installing global
        rules, reconciling stored choices, serving stored work) calls this
        instead of reading the tenants table.
        """

    @tenantless
    @abstractmethod
    async def ping(self) -> float:
        """Round-trip time to the primary, in milliseconds."""

    @tenantless
    @abstractmethod
    async def pool_stats(self) -> PoolStats:
        """The pool of this process."""

    @tenantless
    @abstractmethod
    async def replicas(self) -> list[ReplicaStatus]:
        """Every read replica and its lag."""

    @tenantless
    @abstractmethod
    async def server_version(self) -> str:
        """The server's version string."""

    @tenantless
    @abstractmethod
    async def extensions(self) -> list[str]:
        """Installed extensions (``vector`` is required for pgvector)."""

    @tenantless
    @abstractmethod
    async def close(self) -> None:
        """Close every connection of this process."""


class RouteKind(StrEnum):
    """Outside keys that name an organisation before one is known (``tenant_routes.kind``)."""

    NETWORK_USER_ID = "network_user_id"  # a network user id, such as an activity webhook
    NETWORK_AUTH_STATE = "network_auth_state"  # the OAuth callback of a network sign-in
    CHAT_APP = "chat_app"  # a chat app's bot or app id
    CHANNEL_WEBHOOK = "channel_webhook"  # the hashed path segment of a chat app's webhook
    NETWORK_WEBHOOK = "network_webhook"  # the hashed path segment of a network's webhook
    WEBHOOK_ENDPOINT = "webhook_endpoint"  # an outgoing webhook endpoint id (delivery receipts)
    API_KEY_PREFIX = "api_key_prefix"
    SCIM_TOKEN_PREFIX = "scim_token_prefix"
    OAUTH_CLIENT = "oauth_client"
    SSO_CONNECTION = "sso_connection"
    EMAIL_DOMAIN = "email_domain"  # a verified domain, for sign-in discovery
    BILLING_CUSTOMER = "billing_customer"  # a billing provider's webhook
    INVITATION = "invitation"  # an invitation token's prefix


@dataclass(frozen=True, slots=True)
class TenantRoute:
    """``tenant_routes``: one route from an outside key to its organisation."""

    kind: RouteKind
    key: str
    tenant_id: TenantId


class TenantRoutesPort(Port):
    """``tenant_routes``: the routes from outside keys to organisations.

    Each row maps one outside key to its organisation, so work that arrives
    before any organisation is known (a webhook, an API key, a sign-in) finds
    its tenant, and then runs bound to it. A key routes to one tenant only.
    An organisation reads and changes only its own routes.
    """

    @tenantless
    @abstractmethod
    async def resolve(self, kind: RouteKind, key: str) -> TenantId | None:
        """The organisation *key* routes to, or ``None``: unknown keys are refused, never guessed."""

    @tenantless
    @abstractmethod
    async def resolve_state(self, kind: RouteKind, key: str) -> tuple[TenantId, bool] | None:
        """The organisation *key* routes to and whether it is active, in one read.

        Active or suspended, else ``None``. A suspended one is answered only for
        what people withdraw, which it still honours.
        """

    @abstractmethod
    async def add(self, ctx: Context, kind: RouteKind, key: str) -> TenantRoute:
        """Route *key* to ``ctx``'s tenant; refused when it already routes to another."""

    @abstractmethod
    async def remove(self, ctx: Context, kind: RouteKind, key: str) -> bool:
        """Stop routing *key* (only the tenant it routes to may remove it)."""

    @abstractmethod
    async def list_routes(self, ctx: Context, *, kind: RouteKind | None = None) -> list[TenantRoute]:
        """Every route to ``ctx``'s tenant."""

    @abstractmethod
    async def remove_all(self, ctx: Context) -> int:
        """Remove every route to ``ctx``'s tenant (offboarding)."""


class MigrationPort(Port):
    """Applies ``kazsocial/db/migrations/*.sql`` in order, forward only."""

    @tenantless
    @abstractmethod
    async def applied(self) -> list[MigrationRecord]:
        """Migrations recorded in ``schema_migrations``."""

    @tenantless
    @abstractmethod
    async def pending(self) -> list[MigrationRecord]:
        """Migration files not applied yet, in order."""

    @tenantless
    @abstractmethod
    async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        """Apply pending migrations up to *target*, each in its own transaction, under one lock."""

    @tenantless
    @abstractmethod
    async def verify(self) -> list[str]:
        """Problems: an applied file that changed, or an applied version with no file."""

    @tenantless
    @abstractmethod
    async def lock_holder(self) -> str | None:
        """Who holds the migration lock, if anyone."""


# ============================================================================
# vectors
# ============================================================================

class DistanceMetric(StrEnum):
    COSINE = "cosine"
    DOT = "dot"
    L2 = "l2"


@dataclass(frozen=True, slots=True)
class CollectionSpec:
    """A named set of vectors made by one embedding model."""

    name: str
    dimensions: int
    model: str
    metric: DistanceMetric = DistanceMetric.COSINE


@dataclass(frozen=True, slots=True)
class VectorItem:
    id: str
    vector: Sequence[float]
    metadata: Mapping[str, object] = field(default_factory=dict)
    #: Folded text, for stores that also rank by words (hybrid search).
    text: str | None = None


@dataclass(frozen=True, slots=True)
class VectorHit:
    id: str
    score: float
    metadata: Mapping[str, object] = field(default_factory=dict)


#: Equality filters on metadata, such as ``{"account_id": "...", "language": "ar"}``.
Filters = Mapping[str, object]


class VectorPort(Port):
    """One vector store."""

    @abstractmethod
    async def ensure_collection(self, ctx: Context, spec: CollectionSpec) -> None:
        """Create the tenant's collection if it does not exist; refuse a changed dimension."""

    @abstractmethod
    async def list_collections(self, ctx: Context) -> list[CollectionSpec]:
        """The tenant's collections."""

    @abstractmethod
    async def drop_collection(self, ctx: Context, collection: str) -> None:
        """Remove a collection and every vector in it."""

    @abstractmethod
    async def upsert(self, ctx: Context, collection: str, items: Sequence[VectorItem]) -> int:
        """Insert or replace *items*; return how many were written."""

    @abstractmethod
    async def get(self, ctx: Context, collection: str, ids: Sequence[str]) -> list[VectorItem]:
        """The stored items with these ids."""

    @abstractmethod
    async def query(
        self,
        ctx: Context,
        collection: str,
        vector: Sequence[float],
        *,
        k: int = 10,
        filters: Filters | None = None,
    ) -> list[VectorHit]:
        """The *k* nearest items to *vector*."""

    @abstractmethod
    async def hybrid_query(
        self,
        ctx: Context,
        collection: str,
        vector: Sequence[float],
        text: str,
        *,
        k: int = 10,
        filters: Filters | None = None,
        text_weight: float = 0.3,
    ) -> list[VectorHit]:
        """Rank by meaning and by words together (*text* already folded)."""

    @abstractmethod
    async def delete(self, ctx: Context, collection: str, ids: Sequence[str]) -> int:
        """Delete items by id; return how many were removed."""

    @abstractmethod
    async def delete_where(self, ctx: Context, collection: str, filters: Filters) -> int:
        """Delete every item matching *filters* (the forget and retention paths)."""

    @abstractmethod
    async def count(self, ctx: Context, collection: str, filters: Filters | None = None) -> int:
        """How many items match."""

    @tenantless
    @abstractmethod
    async def health(self) -> bool:
        """Whether the store answers."""


# ============================================================================
# objects
# ============================================================================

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


# ============================================================================
# cache
# ============================================================================

def tenant_key(ctx: Context, key: str) -> str:
    """*key* inside the namespace of ``ctx``'s tenant."""
    return f"t:{ctx.tenant_id}:{key}"


@dataclass(frozen=True, slots=True)
class CacheStats:
    entries: int | None
    hits: int
    misses: int
    memory_bytes: int | None = None


class CachePort(Port):
    """One cache."""

    @abstractmethod
    async def get(self, ctx: Context, key: str) -> bytes | None:
        """The value, or ``None`` when absent or expired."""

    @abstractmethod
    async def get_many(self, ctx: Context, keys: Sequence[str]) -> dict[str, bytes]:
        """The values present among *keys*."""

    @abstractmethod
    async def set(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> None:
        """Store *value*, for *ttl_s* seconds when given."""

    @abstractmethod
    async def set_many(self, ctx: Context, items: Mapping[str, bytes], *, ttl_s: float | None = None) -> None:
        """Store several values."""

    @abstractmethod
    async def add(self, ctx: Context, key: str, value: bytes, *, ttl_s: float | None = None) -> bool:
        """Store *value* only if *key* is absent; return whether it was stored."""

    @abstractmethod
    async def delete(self, ctx: Context, key: str) -> bool:
        """Remove one key."""

    @abstractmethod
    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        """Remove every key under *prefix*."""

    @abstractmethod
    async def incr(self, ctx: Context, key: str, by: int = 1, *, ttl_s: float | None = None) -> int:
        """Add *by* to a counter and return the new value."""

    @abstractmethod
    async def expire(self, ctx: Context, key: str, ttl_s: float) -> bool:
        """Set a new time to live."""

    @abstractmethod
    async def clear_tenant(self, ctx: Context) -> int:
        """Remove every entry of the tenant (forget and offboarding)."""

    @tenantless
    @abstractmethod
    async def ping(self) -> float:
        """Round-trip time in milliseconds."""

    @tenantless
    @abstractmethod
    async def stats(self) -> CacheStats:
        """Hits, misses and size."""
