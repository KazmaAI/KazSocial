"""Storage: the database every area keeps its rows in, and its migrations.

Postgres (with pgvector) is the store for production. Every tenant table has
row-level security, and every transaction binds its tenant first
(:data:`TENANT_BIND_SQL`), so a query that forgets the tenant reads nothing
instead of another organisation's rows. The setting is local to the
transaction, so a pooled connection never carries a tenant into the next one.

SQLite is a development mode only: it has no row security and must never hold
an organisation's real data.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol, TypeVar

from kazmax.kernel.context import Context
from kazmax.kernel.ids import TenantId
from kazmax.kernel.base import Port, tenantless

T = TypeVar("T")

#: One row, as column name to value.
Row = Mapping[str, Any]
#: Statement parameters, positional or named.
Params = Sequence[Any] | Mapping[str, Any]

#: The first statement of every transaction. Row security reads this setting,
#: and ``true`` makes it local to the transaction.
TENANT_BIND_SQL = "select set_config('kazmax.tenant_id', $1, true)"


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
    """How KazmaX signs in to the database."""

    #: A password held in the vault; settings hold only its reference.
    PASSWORD = "password"
    CLIENT_CERTIFICATE = "client_certificate"
    AWS_IAM = "aws_iam"
    AZURE_ENTRA = "azure_entra"
    GCP_IAM = "gcp_iam"


@dataclass(frozen=True, slots=True)
class PoolSettings:
    """The connection pool of one process."""

    mode: PoolMode = PoolMode.BUILTIN
    min_size: int = 1
    max_size: int = 10
    acquire_timeout_s: float = 10.0
    statement_timeout_ms: int = 30_000
    idle_in_transaction_timeout_ms: int = 60_000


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
    """One migration file, applied or not."""

    version: str
    name: str
    checksum: str
    applied_at: datetime | None = None


class Session(Protocol):
    """The statements of one transaction, already bound to its tenant."""

    async def execute(self, sql: str, params: Params = ()) -> int: ...

    async def execute_many(self, sql: str, rows: Sequence[Params]) -> int: ...

    async def fetch_all(self, sql: str, params: Params = ()) -> list[Row]: ...

    async def fetch_one(self, sql: str, params: Params = ()) -> Row | None: ...

    async def fetch_value(self, sql: str, params: Params = ()) -> Any: ...


class DatabasePort(Port):
    """The relational store of every area."""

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

    X_USER_ID = "x_user_id"  # account-activity webhooks
    X_AUTH_STATE = "x_auth_state"  # the OAuth callback of an X sign-in attempt
    CHAT_APP = "chat_app"  # a chat app's bot or app id
    CHANNEL_WEBHOOK = "channel_webhook"  # the hashed path segment of a chat app's webhook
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
    kind: RouteKind
    key: str
    tenant_id: TenantId


class TenantRoutesPort(Port):
    """``tenant_routes``: the only global table that names a tenant.

    Each row maps one outside key to its organisation, so work that arrives
    before any organisation is known (a webhook, an API key, a sign-in) finds
    its tenant, and then runs bound to it. A key routes to one tenant only.
    """

    @tenantless
    @abstractmethod
    async def resolve(self, kind: RouteKind, key: str) -> TenantId | None:
        """The organisation *key* routes to, or ``None``: unknown keys are refused, never guessed."""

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
    """Applies ``kazmax/db/migrations/*.sql`` in order, forward only."""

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
