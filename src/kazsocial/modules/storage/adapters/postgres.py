"""Postgres: the database of every area, its read replicas and its migrations.

The connection string is a vault reference (``secret://``). The adapter asks
the vault in ``config["secrets"]`` and passes the value only to the driver.
It never reads the process environment, never puts the secret on a command
line, and never starts a child process.
"""

from __future__ import annotations

import asyncio
import contextvars
import re
import threading
import time
import weakref
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.storage.ports import (
    StorageUnavailable,
    T,
    TENANT_BIND_SQL,
    DatabasePort,
    Isolation,
    MigrationPort,
    MigrationRecord,
    Params,
    PoolSettings,
    PoolStats,
    ReplicaStatus,
    Session,
    connection_gate,
)

#: Session advisory lock for one apply. A small key: classid 0, objid this value.
_MIGRATION_LOCK = 874201
_REFUSED = (
    "The database connection is a vault reference. "
    "اتصال قاعدة البيانات مرجع في الخزنة."
)
_FAILED = "The database connection failed. تعذر الاتصال بقاعدة البيانات. "
_POOL_FULL = (
    "The database connection pool is full and no connection came free within the wait. "
    "مجمّع اتصالات قاعدة البيانات ممتلئ ولم يتحرر اتصال خلال مدة الانتظار."
)
_POOL_CLOSED = (
    "The database connection pool is closed. مجمّع اتصالات قاعدة البيانات مغلق."
)
_POOL_SETTING = (
    "The connection pool setting '{name}' is outside its declared bounds. "
    "إعداد مجمّع الاتصالات '{name}' خارج حدوده المعلنة."
)
_POOL_ORDER = (
    "The connection pool's minimum size cannot exceed its maximum size. "
    "لا يجوز أن يتجاوز الحد الأدنى لحجم مجمّع الاتصالات حده الأقصى."
)
_RESET_FAILED = (
    "The connection could not be reset, so it was closed instead of reused. "
    "تعذرت إعادة ضبط الاتصال، فأُغلق بدل إعادة استخدامه."
)
_TENANT_LEFT = (
    "The connection still carries a tenant after its reset, so it is refused. "
    "الاتصال ما زال يحمل جهة بعد إعادة ضبطه، فتم رفضه."
)
_NESTED_TENANT = (
    "A transaction cannot change the tenant inside another transaction. "
    "لا يمكن لمعاملة أن تغيّر الجهة داخل معاملة أخرى."
)
_NESTED_DIFFERS = (
    "A transaction nested in the same task keeps the outer tenant, isolation and mode. "
    "المعاملة المتداخلة في المهمة نفسها تبقى على جهة وعزل ومعاملة المعاملة الخارجية."
)
_RESET_SQL = "discard all"
_TENANT_LEFT_SQL = "select coalesce(current_setting('kazsocial.tenant_id', true), '') as tenant"


class ConnectionVault(Protocol):
    """Resolves the one vault reference that holds the database connection."""

    async def reveal_connection(self, ref: str) -> str:
        """The connection string for *ref*. The caller must not log or store it."""


def sql_statements(sql: str) -> list[str]:
    """Split a migration script on semicolons that are not inside quotes or comments."""
    out: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        if sql.startswith("--", i):
            end = sql.find("\n", i)
            buf.append(sql[i:] if end < 0 else sql[i:end + 1])
            i = n if end < 0 else end + 1
            continue
        if sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            stop = n if end < 0 else end + 2
            buf.append(sql[i:stop])
            i = stop
            continue
        if sql[i] == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            buf.append(sql[i:j])
            i = j
            continue
        tag = _dollar_tag(sql, i)
        if tag is not None:
            closer = "$" + tag + "$"
            end = sql.find(closer, i + len(closer))
            stop = n if end < 0 else end + len(closer)
            buf.append(sql[i:stop])
            i = stop
            continue
        if sql[i] == ";":
            text = "".join(buf).strip()
            buf = []
            i += 1
            if _has_sql(text):
                out.append(text)
            continue
        buf.append(sql[i])
        i += 1
    text = "".join(buf).strip()
    if _has_sql(text):
        out.append(text)
    return out


def _dollar_tag(sql: str, i: int) -> str | None:
    """The tag of a dollar quote starting at *i*, or None when *i* is not one."""
    if i >= len(sql) or sql[i] != "$":
        return None
    j = i + 1
    while j < len(sql) and (sql[j].isalnum() or sql[j] == "_"):
        j += 1
    if j < len(sql) and sql[j] == "$":
        return sql[i + 1:j]
    return None


def _has_sql(text: str) -> bool:
    i = 0
    n = len(text)
    while i < n:
        if text.startswith("--", i):
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if not text[i].isspace():
            return True
        i += 1
    return False


#: What the driver's text may say, and our own words for it. The text itself is
#: never passed on: the driver quotes pieces of the connection string, and a
#: password with a space, an "@" or a "%" in it is split into such pieces.
_CAUSES = (
    ("password authentication failed", "The database refused the role or its password. "
     "رفضت قاعدة البيانات الدور أو كلمة مروره."),
    ("no pg_hba.conf entry", "The database does not admit this address or role. "
     "قاعدة البيانات لا تقبل هذا العنوان أو الدور."),
    ("could not translate host name", "The host name was not found. اسم المضيف غير موجود."),
    ("failed to resolve host", "The host name was not found. اسم المضيف غير موجود."),
    ("connection refused", "Nothing is listening at the host and port. "
     "لا شيء يستمع على المضيف والمنفذ."),
    ("timeout", "The host did not answer in time. لم يجب المضيف في الوقت."),
    ("does not exist", "The database or role does not exist. قاعدة البيانات أو الدور غير موجود."),
    ("too many clients", "The database has no free connection. لا اتصال شاغر في قاعدة البيانات."),
    ("remaining connection slots", "The database has no free connection. "
     "لا اتصال شاغر في قاعدة البيانات."),
    ("closed the connection", "The database closed the connection at once. "
     "أغلقت قاعدة البيانات الاتصال فورا."),
    ("ssl", "The encrypted connection failed. فشل الاتصال المشفر."),
)
_UNREADABLE = (
    "The connection string cannot be read. Check how its values are quoted and encoded. "
    "تعذرت قراءة نص الاتصال. تحقق من اقتباس قيمه وترميزها."
)


def _cause(exc: BaseException) -> str:
    """Why a connection failed, without a byte of the connection string."""
    said = str(exc).lower()
    known = next((ours for mark, ours in _CAUSES if mark in said), "")
    state = getattr(exc, "sqlstate", None)
    return f"{known} [{type(exc).__name__}{f' {state}' if state else ''}]".strip()


async def _reveal(config: Mapping[str, object]) -> str:
    """The connection string behind ``config["dsn_ref"]``. Never a literal in the config."""
    ref = config.get("dsn_ref")
    if not isinstance(ref, str) or not ref.startswith("secret://"):
        raise ConfigError(_REFUSED)
    secrets = config.get("secrets")
    method = getattr(secrets, "reveal_connection", None)
    if method is None:
        raise ConfigError(_REFUSED)
    value = method(ref)
    if hasattr(value, "__await__"):
        value = await value
    if hasattr(value, "reveal") and not isinstance(value, str):
        value = value.reveal()
    if not isinstance(value, str) or not value or value.startswith("secret://"):
        raise ConfigError(
            "The vault did not hold a database connection. الخزنة لا تحمل اتصال قاعدة البيانات."
        )
    return value


def connection_string(**parts: object) -> str:
    """A connection string from its parts, each quoted as the driver reads it."""
    from psycopg.conninfo import make_conninfo

    return make_conninfo(**{name: str(value) for name, value in parts.items()})


async def _open(config: Mapping[str, object]):
    """One connection. The secret reaches the driver in memory and nowhere else."""
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    from psycopg.rows import dict_row

    dsn = await _reveal(config)
    try:
        conninfo_to_dict(dsn)
    except Exception:  # noqa: BLE001 - the driver's text quotes the string
        raise StorageUnavailable(_FAILED + _UNREADABLE) from None
    try:
        return await psycopg.AsyncConnection.connect(dsn, row_factory=dict_row, connect_timeout=10)
    except Exception as exc:
        raise StorageUnavailable(_FAILED + _cause(exc)) from None


def _read_pool_settings(config: Mapping[str, object]) -> PoolSettings:
    """The pool's settings, read from ``config["pool"]`` and held to the declared bounds.

    ``pool`` is a :class:`PoolSettings` or a mapping keyed by the short name
    (``max_size``) or the full setting id (``storage.pool.max_size``).
    """
    from kazsocial.modules.storage.settings import SETTINGS

    bounds = {entry.id: (entry.minimum, entry.maximum) for entry in SETTINGS}
    raw = config.get("pool")
    given: dict[str, object] = {}
    if isinstance(raw, PoolSettings):
        given = {
            "min_size": raw.min_size,
            "max_size": raw.max_size,
            "acquire_timeout_s": raw.acquire_timeout_s,
            "idle_timeout_s": raw.idle_timeout_s,
            "max_lifetime_s": raw.max_lifetime_s,
            "statement_timeout_ms": raw.statement_timeout_ms,
        }
    elif isinstance(raw, Mapping):
        given = dict(raw)
    elif raw is not None:
        raise ConfigError(_POOL_SETTING.format(name="storage.pool"))

    def value(name: str, default: object) -> object:
        for key in (name, "storage.pool." + name):
            if given.get(key) is not None:
                return given[key]
        return default

    def integer(name: str, default: int) -> int:
        try:
            number = int(value(name, default))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ConfigError(_POOL_SETTING.format(name="storage.pool." + name)) from None
        low, high = bounds["storage.pool." + name]
        if (low is not None and number < low) or (high is not None and number > high):
            raise ConfigError(_POOL_SETTING.format(name="storage.pool." + name))
        return number

    min_size = integer("min_size", 1)
    max_size = integer("max_size", 10)
    if min_size > max_size:
        raise ConfigError(_POOL_ORDER)
    try:
        statement_timeout_ms = int(value(  # type: ignore[call-overload]
            "statement_timeout_ms", PoolSettings().statement_timeout_ms))
    except (TypeError, ValueError):
        statement_timeout_ms = -1
    if statement_timeout_ms < 0:
        raise ConfigError(_POOL_SETTING.format(name="storage.pool.statement_timeout_ms"))
    return PoolSettings(
        statement_timeout_ms=statement_timeout_ms,
        min_size=min_size,
        max_size=max_size,
        acquire_timeout_s=float(integer("acquire_timeout_s", 10)),
        idle_timeout_s=float(integer("idle_timeout_s", 300)),
        max_lifetime_s=float(integer("max_lifetime_s", 1800)),
    )


@dataclass(eq=False)
class _Pooled:
    """One open connection and when it was opened and last left idle."""

    conn: object
    opened_at: float
    idle_since: float = 0.0


@dataclass(eq=False)
class _Held:
    """The connection the current task holds while a transaction runs.

    *owner* is the adapter that opened it. Another database in the same task
    takes its own connection: its role and its rows are not the first one's.
    """

    owner: object
    task: object
    pooled: _Pooled
    tenant: str
    read_only: bool
    isolation: Isolation


_HELD: contextvars.ContextVar[_Held | None] = contextvars.ContextVar("kazsocial_pg_held", default=None)


def _finish_conn(conn: object) -> None:
    """Close a raw connection now, without an await. Used where a close cannot be awaited."""
    try:
        conn.pgconn.finish()  # type: ignore[attr-defined]
    except Exception:
        pass


def _finish(item: _Pooled) -> None:
    """Close the connection now, without an await. Used where a close cannot be awaited."""
    _finish_conn(item.conn)


def _close_at_loop_end(live: set[_Pooled]) -> None:
    """The finalizer of a loop: nothing of its pool stays open when the loop is gone."""
    for item in list(live):
        _finish(item)
    live.clear()


class _LoopPool:
    """The connections of one running event loop. A connection never leaves its loop.

    A connection is handed out only after ``DISCARD ALL`` and a tenant check,
    and the same reset runs before it goes back to the pool. A connection that
    had an error, a cancellation or a failed reset is closed, never reused.
    """

    def __init__(self, loop: object, settings: PoolSettings, config: Mapping[str, object]) -> None:
        self.settings = settings
        self._config = config
        self._idle: list[_Pooled] = []
        self._borrowed: set[_Pooled] = set()
        self._opening = 0
        self._waiters: list[asyncio.Future[None]] = []
        self._closed = False
        self._live: set[_Pooled] = set()
        self._finalizer = weakref.finalize(loop, _close_at_loop_end, self._live)

    @property
    def closed(self) -> bool:
        return self._closed

    def stats(self) -> PoolStats:
        in_use = len(self._borrowed) + self._opening
        return PoolStats(
            size=len(self._idle) + in_use,
            idle=len(self._idle),
            in_use=in_use,
            waiting=len(self._waiters),
        )

    def _wake(self) -> None:
        waiters, self._waiters = self._waiters, []
        for waiter in waiters:
            if not waiter.done():
                waiter.set_result(None)

    async def _wait(self) -> None:
        waiter = asyncio.get_running_loop().create_future()
        self._waiters.append(waiter)
        try:
            await waiter
        finally:
            if waiter in self._waiters:
                self._waiters.remove(waiter)

    def _due(self, now: float) -> list[_Pooled]:
        """Every idle connection that is due to close.

        A connection past its maximum lifetime always goes. An idle one goes
        when it has waited longer than the idle timeout and more than the
        pool's minimum would remain. Every connection is examined, not only
        the last one handed back: the list is used last in, first out, so the
        coldest connections sit at the bottom.
        """
        expired = [
            item for item in self._idle
            if now - item.opened_at >= self.settings.max_lifetime_s
        ]
        kept = [item for item in self._idle if item not in expired]
        excess = len(kept) - self.settings.min_size
        for item in kept:  # oldest idle first
            if excess > 0 and now - item.idle_since >= self.settings.idle_timeout_s:
                expired.append(item)
                excess -= 1
        return expired

    async def _expire(self) -> None:
        """Close every due idle connection. One left by a cancellation is found again."""
        for item in self._due(time.monotonic()):
            if item in self._idle:
                self._idle.remove(item)
            await self._close(item)

    async def acquire(self) -> _Pooled:
        try:
            return await asyncio.wait_for(self._take(), timeout=self.settings.acquire_timeout_s)
        except TimeoutError:
            raise StorageUnavailable(_POOL_FULL) from None

    async def _take(self) -> _Pooled:
        while True:
            if self._closed:
                raise StorageUnavailable(_POOL_CLOSED)
            await self._expire()
            if self._idle:
                item = self._idle.pop()
                self._borrowed.add(item)
                return await self._prepared(item)
            if len(self._borrowed) + self._opening < self.settings.max_size:
                self._opening += 1
                conn = None
                try:
                    conn = await _open(self._config)
                    conn.prepare_threshold = None
                    await conn.set_autocommit(True)
                except BaseException:
                    self._opening -= 1
                    if conn is not None:
                        _finish_conn(conn)
                    self._wake()
                    raise
                item = _Pooled(conn, time.monotonic())
                self._opening -= 1
                self._borrowed.add(item)
                self._live.add(item)
                self._wake()
                return await self._prepared(item)
            await self._wait()

    async def _prepared(self, item: _Pooled) -> _Pooled:
        """*item*, reset and tenant-free, or a fresh replacement when it is broken."""
        try:
            await self._reset(item)
        except asyncio.CancelledError:
            await self._close(item)
            raise
        except Exception:
            self._borrowed.discard(item)
            self._live.discard(item)
            _finish(item)
            self._opening += 1
            conn = None
            try:
                conn = await _open(self._config)
                conn.prepare_threshold = None
                await conn.set_autocommit(True)
            except BaseException:
                self._opening -= 1
                if conn is not None:
                    _finish_conn(conn)
                self._wake()
                raise
            self._opening -= 1
            fresh = _Pooled(conn, time.monotonic())
            self._borrowed.add(fresh)
            self._live.add(fresh)
            self._wake()
            return fresh
        return item

    async def _reset(self, item: _Pooled) -> None:
        from psycopg import pq

        conn = item.conn
        if conn.info.transaction_status != pq.TransactionStatus.IDLE:  # type: ignore[attr-defined]
            await conn.rollback()  # type: ignore[attr-defined]
        if conn.info.transaction_status != pq.TransactionStatus.IDLE:  # type: ignore[attr-defined]
            raise StorageUnavailable(_RESET_FAILED)
        await conn.execute(_RESET_SQL)  # type: ignore[attr-defined]
        cur = await conn.execute(_TENANT_LEFT_SQL)  # type: ignore[attr-defined]
        row = await cur.fetchone()
        if row and next(iter(row.values())):
            raise ConfigError(_TENANT_LEFT)
        if conn.info.transaction_status != pq.TransactionStatus.IDLE:  # type: ignore[attr-defined]
            raise StorageUnavailable(_RESET_FAILED)

    async def release(self, item: _Pooled, *, broken: bool = False) -> None:
        if broken:
            self._discard(item)
            return
        try:
            await self._reset(item)
        except asyncio.CancelledError:
            self._discard(item)
            raise
        except Exception:
            self._discard(item)
            return
        self._borrowed.discard(item)
        if self._closed:
            self._live.discard(item)
            _finish(item)
            self._wake()
            return
        item.idle_since = time.monotonic()
        self._idle.append(item)
        self._wake()
        try:
            await self._expire()
        except asyncio.CancelledError:
            raise
        except Exception:
            return

    def _discard(self, item: _Pooled) -> None:
        self._borrowed.discard(item)
        self._live.discard(item)
        _finish(item)
        self._wake()

    async def _close(self, item: _Pooled) -> None:
        self._borrowed.discard(item)
        self._live.discard(item)
        try:
            await item.conn.close()  # type: ignore[attr-defined]
        except BaseException:
            _finish(item)
            self._wake()
            raise
        self._wake()

    def finish_now(self) -> None:
        """Close every connection without an await. For a loop that is already closed."""
        self._closed = True
        self._wake()
        for item in list(self._live):
            _finish(item)
        self._live.clear()
        self._idle.clear()
        self._borrowed.clear()

    async def close(self) -> None:
        self._closed = True
        self._wake()
        idle, self._idle = self._idle, []
        try:
            for item in idle:
                self._live.discard(item)
                await item.conn.close()  # type: ignore[attr-defined]
        except BaseException:
            for item in idle:
                if item in self._live:
                    _finish(item)
                    self._live.discard(item)
            raise


def _adapt(sql: str, params: Params) -> tuple[str, Params]:
    """psycopg placeholders. A ``$1`` style statement becomes ``%s`` in appearance order."""
    if not params:
        return sql, params
    if isinstance(params, Mapping) or "$" not in sql:
        return sql, params
    return _NUMBERED.sub("%s", sql), tuple(params)


_NUMBERED = re.compile(r"\$\d+")


class _PgSession:
    """One transaction's statements. The tenant is already bound."""

    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def execute(self, sql: str, params: Params = ()) -> int:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return cur.rowcount

    async def execute_many(self, sql: str, rows: Sequence[Params]) -> int:
        query, _ = _adapt(sql, rows[0] if rows else ())
        adapted = [_adapt(sql, row)[1] for row in rows]
        async with self._conn.cursor() as cur:  # type: ignore[attr-defined]
            await cur.executemany(query, adapted)
            return cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else len(rows)

    async def fetch_all(self, sql: str, params: Params = ()) -> list[dict[str, object]]:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return list(await cur.fetchall())

    async def fetch_one(self, sql: str, params: Params = ()) -> dict[str, object] | None:
        cur = await self._conn.execute(*_adapt(sql, params))  # type: ignore[attr-defined]
        return await cur.fetchone()

    async def fetch_value(self, sql: str, params: Params = ()) -> object:
        row = await self.fetch_one(sql, params)
        if not row:
            return None
        return next(iter(row.values()))


class PostgresDatabase(Adapter, DatabasePort):
    """PostgreSQL with row-level security, through psycopg's async connection.

    Every transaction sets ``kazsocial.tenant_id`` before the caller's statements.
    The connection's role is the one in the vault: it must not be a superuser
    and it must not bypass row security. Connections come from one pool per
    running event loop (``storage.pool.builtin``), bounded by the settings the
    module declares. A connection is ``DISCARD ALL``-reset and checked to be
    tenant-free before each use and before it is pooled again. It is closed,
    never reused, after an error, a cancellation or a failed reset.

    A transaction nested in the same task runs in a savepoint on the same
    connection and must keep the outer tenant, isolation and mode. A
    transaction started in a child task takes its own connection and waits,
    for at most ``acquire_timeout_s``, for one to be free.
    """

    option_id = "storage.postgres"

    #: Shared by every adapter, so two threads never build the pool map twice.
    _pools_lock = threading.Lock()

    def _settings(self) -> PoolSettings:
        settings = getattr(self, "_pool_settings", None)
        if settings is None:
            settings = _read_pool_settings(self.config)
            self._pool_settings = settings
        return settings

    def _pool_map(self) -> weakref.WeakKeyDictionary:
        pools = getattr(self, "_pools", None)
        if pools is None:
            pools = weakref.WeakKeyDictionary()
            self._pools = pools
        return pools

    @property
    def pool_limit(self) -> int:
        """The most connections this adapter's pool opens; a worker's unit bound."""
        return self._settings().max_size

    def _pool(self) -> _LoopPool:
        loop = asyncio.get_running_loop()
        with self._pools_lock:
            pools = self._pool_map()
            pool = pools.get(loop)
            if pool is None or pool.closed:
                pool = _LoopPool(loop, self._settings(), self.config)
                pools[loop] = pool
            return pool

    def in_transaction(self) -> bool:
        """True when the current task already holds a transaction on this adapter.

        A caller uses it before an outward action: a record kept in a savepoint
        of the caller's transaction could be rolled back after the message left.
        """
        try:
            task = asyncio.current_task()
        except RuntimeError:
            return False
        held = _HELD.get()
        return held is not None and held.task is task and held.owner is self

    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
        timeout_s: float | None = None,
    ) -> T:
        task = asyncio.current_task()
        held = _HELD.get()
        if held is not None and held.task is task and held.owner is self:
            return await self._nested(
                ctx, work, held, read_only=read_only, isolation=isolation, timeout_s=timeout_s
            )
        async with connection_gate():
            pool = self._pool()
            pooled = await pool.acquire()
            token = _HELD.set(
                _Held(
                    owner=self,
                    task=task,
                    pooled=pooled,
                    tenant=str(ctx.tenant_id),
                    read_only=read_only,
                    isolation=isolation,
                )
            )
            broken = False
            mode = "read only" if read_only else "read write"
            try:
                async with pooled.conn.transaction():  # type: ignore[attr-defined]
                    await pooled.conn.execute(  # type: ignore[attr-defined]
                        f"set transaction isolation level {isolation.value} {mode}"
                    )
                    await pooled.conn.execute(  # type: ignore[attr-defined]
                        TENANT_BIND_SQL.replace("$1", "%s"), (str(ctx.tenant_id),)
                    )
                    if timeout_s is not None:
                        await pooled.conn.execute(  # type: ignore[attr-defined]
                            "select set_config('statement_timeout', %s, true)",
                            (str(int(timeout_s * 1000)),),
                        )
                    else:
                        await self._bound_statements(pooled.conn)
                    return await work(_PgSession(pooled.conn))
            except BaseException:
                broken = True
                raise
            finally:
                _HELD.reset(token)
                await pool.release(pooled, broken=broken)

    async def _nested(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        held: _Held,
        *,
        read_only: bool,
        isolation: Isolation,
        timeout_s: float | None,
    ) -> T:
        if str(ctx.tenant_id) != held.tenant:
            raise ConfigError(_NESTED_TENANT)
        if read_only != held.read_only or isolation != held.isolation:
            raise ConfigError(_NESTED_DIFFERS)
        conn = held.pooled.conn
        async with conn.transaction():  # type: ignore[attr-defined]  # a savepoint
            if timeout_s is None:
                return await work(_PgSession(conn))
            cur = await conn.execute(  # type: ignore[attr-defined]
                "select current_setting('statement_timeout') as ms"
            )
            row = await cur.fetchone()
            previous = str(next(iter(row.values()))) if row else "0"
            await conn.execute(  # type: ignore[attr-defined]
                "select set_config('statement_timeout', %s, true)", (str(int(timeout_s * 1000)),)
            )
            result = await work(_PgSession(conn))
            await conn.execute(  # type: ignore[attr-defined]
                "select set_config('statement_timeout', %s, true)", (previous,)
            )
            return result

    async def read(
        self, ctx: Context, work: Callable[[Session], Awaitable[T]], *, max_lag_s: float | None = None
    ) -> T:
        return await self.transaction(ctx, work, read_only=True)

    async def copy_out(
        self, ctx: Context, table: str, columns: Sequence[str], *, where: str = "", params: Params = ()
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def copy_in(
        self, ctx: Context, table: str, columns: Sequence[str], rows: AsyncIterator[bytes]
    ) -> int:
        self._not_wired()

    async def notify(self, ctx: Context, channel: str, payload: str) -> None:
        self._not_wired()

    async def listen(self, channel: str) -> AsyncIterator[str]:
        self._not_wired()

    async def dispatcher_transaction(self, work: Callable[[Session], Awaitable[T]]) -> T:
        async with connection_gate():
            pool = self._pool()
            pooled = await pool.acquire()
            broken = False
            try:
                async with pooled.conn.transaction():  # type: ignore[attr-defined]
                    await self._bound_statements(pooled.conn)
                    return await work(_PgSession(pooled.conn))
            except BaseException:
                broken = True
                raise
            finally:
                await pool.release(pooled, broken=broken)

    async def _bound_statements(self, conn: object) -> None:
        """Give this transaction's statements the pool's deadline.

        A statement that waits for ever keeps its task from ending, whatever
        cancels it. The shorter of the configured limit and one the role or the
        database sets is in force. A configured 0 adds none.
        """
        limit = self._settings().statement_timeout_ms
        if limit:
            # pg_settings gives this setting in milliseconds; 0 is no limit.
            await conn.execute(  # type: ignore[attr-defined]
                "select set_config('statement_timeout', %s, true) from pg_settings "
                "where name = 'statement_timeout' "
                "and (setting::bigint = 0 or setting::bigint > %s)",
                (str(limit), limit),
            )

    async def tenant_ids(self) -> list[TenantId]:
        async def work(session):
            rows = await session.fetch_all("select kazsocial_tenant_ids() as id")
            return [TenantId(row["id"]) for row in rows]

        return await self.dispatcher_transaction(work)

    async def ping(self) -> float:
        pool = self._pool()
        pooled = await pool.acquire()
        started = time.perf_counter()
        broken = False
        try:
            await pooled.conn.execute("select 1")  # type: ignore[attr-defined]
            return (time.perf_counter() - started) * 1000
        except BaseException:
            broken = True
            raise
        finally:
            await pool.release(pooled, broken=broken)

    async def pool_stats(self) -> PoolStats:
        loop = asyncio.get_running_loop()
        with self._pools_lock:
            pool = self._pool_map().get(loop)
        if pool is None:
            return PoolStats(size=0, idle=0, in_use=0, waiting=0)
        return pool.stats()

    async def replicas(self) -> list[ReplicaStatus]:
        self._not_wired()

    async def server_version(self) -> str:
        self._not_wired()

    async def extensions(self) -> list[str]:
        self._not_wired()

    async def close(self) -> None:
        """Close this loop's pool, and any pool of a loop that is already closed."""
        loop = asyncio.get_running_loop()
        with self._pools_lock:
            pools = self._pool_map()
            pool = pools.pop(loop, None)
            stale_loops = [item for item in pools if item.is_closed()]
            stale = [pools.pop(item) for item in stale_loops]
        for old in stale:
            old.finish_now()
        if pool is not None:
            await pool.close()


class PostgresReadReplicas(Adapter, DatabasePort):
    """Postgres read replicas. Stub: every method raises NotWired.

    Routes read-only work to streaming replicas whose lag (pg_last_xact_replay_timestamp) is within the
    caller's bound; writes and fresh reads go to the primary.
    """

    option_id = "storage.postgres.read_replicas"

    async def transaction(
        self,
        ctx: Context,
        work: Callable[[Session], Awaitable[T]],
        *,
        read_only: bool = False,
        isolation: Isolation = Isolation.READ_COMMITTED,
        timeout_s: float | None = None,
    ) -> T:
        self._not_wired()

    async def read(
        self, ctx: Context, work: Callable[[Session], Awaitable[T]], *, max_lag_s: float | None = None
    ) -> T:
        self._not_wired()

    async def copy_out(
        self, ctx: Context, table: str, columns: Sequence[str], *, where: str = "", params: Params = ()
    ) -> AsyncIterator[bytes]:
        self._not_wired()

    async def copy_in(
        self, ctx: Context, table: str, columns: Sequence[str], rows: AsyncIterator[bytes]
    ) -> int:
        self._not_wired()

    async def notify(self, ctx: Context, channel: str, payload: str) -> None:
        self._not_wired()

    async def listen(self, channel: str) -> AsyncIterator[str]:
        self._not_wired()

    async def dispatcher_transaction(self, work: Callable[[Session], Awaitable[T]]) -> T:
        self._not_wired()

    async def tenant_ids(self) -> list[TenantId]:
        self._not_wired()

    async def ping(self) -> float:
        self._not_wired()

    async def pool_stats(self) -> PoolStats:
        self._not_wired()

    async def replicas(self) -> list[ReplicaStatus]:
        self._not_wired()

    async def server_version(self) -> str:
        self._not_wired()

    async def extensions(self) -> list[str]:
        self._not_wired()

    async def close(self) -> None:
        self._not_wired()


async def _lift_forced(conn: object) -> list[object]:
    """Let an owner who is no superuser reach every row while one migration runs.

    Forced row security binds the owner too, so a statement that changes stored
    rows would change none, or fail on an unbound organisation. Inside the
    migration's transaction the owner's own tables stop being forced, and
    :func:`_force` forces them again before it commits. Every other role keeps
    row security, and waits on the table's lock. An owner who bypasses row
    security already needs none of this.
    """
    cursor = await conn.execute(  # type: ignore[attr-defined]
        "select c.oid from pg_class c join pg_roles me on me.rolname = current_user "
        "where c.relforcerowsecurity and c.relowner = me.oid "
        "and not (me.rolsuper or me.rolbypassrls) order by c.oid"
    )
    forced = [row["oid"] for row in await cursor.fetchall()]
    await _force(conn, forced, "no force")
    return forced


async def _force(conn: object, tables: list[object], word: str) -> None:
    """Set *word* row level security on each table. One now gone is skipped."""
    if not tables:
        return
    cursor = await conn.execute(  # type: ignore[attr-defined]
        "select format('%%I.%%I', n.nspname, c.relname) as name from pg_class c "
        "join pg_namespace n on n.oid = c.relnamespace where c.oid = any(%s::oid[])",
        (tables,),
    )
    for row in await cursor.fetchall():
        statement = f"alter table {row['name']} {word} row level security"
        await conn.execute(statement)  # type: ignore[attr-defined]


class PostgresMigrator(Adapter, MigrationPort):
    """Schema migrations for Postgres through psycopg.

    One connection holds the advisory lock for the whole run. Each file is one
    transaction. A failing file is rolled back and is not recorded. The lock
    is released and the run refuses to continue.
    """

    option_id = "storage.migrations.postgres"

    async def _rows(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        conn = await _open(self.config)
        try:
            await conn.set_autocommit(True)
            cur = await conn.execute(sql, params)
            if cur.description is None:
                return []
            return list(await cur.fetchall())
        finally:
            await conn.close()

    async def execute(self, sql: str) -> None:
        """Run each statement of *sql* and commit it. Used to install the rules."""
        conn = await _open(self.config)
        try:
            await conn.set_autocommit(True)
            for statement in sql_statements(sql):
                await conn.execute(statement)
        finally:
            await conn.close()

    async def fetch_text(self, sql: str) -> str:
        """The first value of *sql*, as text. A boolean is ``t`` or ``f``."""
        rows = await self._rows(sql)
        if not rows:
            return ""
        value = next(iter(rows[0].values()))
        if value is True:
            return "t"
        if value is False:
            return "f"
        if value is None:
            return ""
        return str(value)

    async def applied(self) -> list[MigrationRecord]:
        present = await self.fetch_text("select to_regclass('public.schema_migrations') is not null")
        if present != "t":
            return []
        rows = await self._rows(
            "select source, version, name, checksum from schema_migrations order by source, version"
        )
        return [
            MigrationRecord(
                str(row["version"]), str(row["name"]), str(row["checksum"]), source=str(row["source"]),
            )
            for row in rows
        ]

    async def _pending_files(self):
        from kazsocial.kernel import loader
        from kazsocial.modules.storage.services.migrations import discover

        files = discover(modules=loader.find_modules())
        done = {(rec.source, rec.version) for rec in await self.applied()}
        return files, [item for item in files if (item.source, item.version) not in done]

    async def pending(self) -> list[MigrationRecord]:
        _files, pending = await self._pending_files()
        return [item.record() for item in pending]

    async def verify(self) -> list[str]:
        from kazsocial.kernel import loader
        from kazsocial.modules.storage.services.migrations import checksum_problems, discover

        files = discover(modules=loader.find_modules())
        return checksum_problems(files, await self.applied())

    async def apply(self, *, target: str | None = None, dry_run: bool = False) -> list[MigrationRecord]:
        from kazsocial.modules.storage.services.migrations import checksum_problems

        files, pending = await self._pending_files()
        problems = checksum_problems(files, await self.applied())
        if problems:
            raise ConfigError(
                "A migration changed after it was applied, so KazSocial will not migrate. "
                "تغير ترحيل بعد تطبيقه، ولن يرحّل KazSocial. " + "; ".join(problems)
            )
        chosen = _up_to(files, pending, target)
        if dry_run or not chosen:
            return [item.record() for item in chosen]
        conn = await _open(self.config)
        applied: list[MigrationRecord] = []
        try:
            await conn.set_autocommit(True)
            await conn.execute("select pg_advisory_lock(%s)", (_MIGRATION_LOCK,))
            try:
                for item in chosen:
                    await self._apply_one(conn, item)
                    applied.append(item.record())
            finally:
                await conn.execute("select pg_advisory_unlock(%s)", (_MIGRATION_LOCK,))
        finally:
            await conn.close()
        return applied

    async def _apply_one(self, conn: object, item: object) -> None:
        body = item.path.read_text(encoding="utf-8")  # type: ignore[attr-defined]
        await conn.set_autocommit(False)  # type: ignore[attr-defined]
        try:
            forced = await _lift_forced(conn)
            for statement in sql_statements(body):
                await conn.execute(statement)  # type: ignore[attr-defined]
                # A table this statement forced would bind the next one.
                forced += await _lift_forced(conn)
            await _force(conn, forced, "force")
            await conn.execute(  # type: ignore[attr-defined]
                "insert into schema_migrations (id, source, version, name, checksum, applied_by) "
                "values (gen_random_uuid(), %s, %s, %s, %s, 'kazsocial')",
                (item.source, item.version, item.name, item.checksum),  # type: ignore[attr-defined]
            )
            await conn.commit()  # type: ignore[attr-defined]
        except Exception as exc:
            await conn.rollback()  # type: ignore[attr-defined]
            label = item.label  # type: ignore[attr-defined]
            raise ConfigError(
                f"Migration {label} failed, so KazSocial will not migrate. "
                f"فشل الترحيل {label}، ولن يرحّل KazSocial. " + str(exc)[:300]
            ) from None
        finally:
            await conn.set_autocommit(True)  # type: ignore[attr-defined]

    async def lock_holder(self) -> str | None:
        text = await self.fetch_text(
            "select coalesce((select a.usename || ':' || a.pid::text "
            "from pg_locks l join pg_stat_activity a on a.pid = l.pid "
            f"where l.locktype = 'advisory' and l.classid = 0 and l.objid = {_MIGRATION_LOCK} "
            "and l.granted limit 1), '')"
        )
        return text or None


def _up_to(files: list, pending: list, target: str | None) -> list:
    """Pending files up to and including *target* (a migration label).

    A target that is already applied selects nothing: later files stay pending.
    """
    if target is None:
        return list(pending)
    labels = [item.label for item in files]
    if target not in labels:
        raise ConfigError(f"There is no migration '{target}'. لا ترحيل باسم '{target}'.")
    allowed = set(labels[: labels.index(target) + 1])
    return [item for item in pending if item.label in allowed]
