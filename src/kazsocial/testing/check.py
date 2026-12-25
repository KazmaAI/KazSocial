"""Check one outside module and print each problem in English and Arabic.

``python -m kazsocial.testing`` checks every module offered through the
``kazsocial.modules`` entry points. A module id argument checks that module only.
The database is a new Postgres on 127.0.0.1. The container is removed at the end.
No live network is called.
"""

from __future__ import annotations

import subprocess
import sys
import time
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.modules.security.adapters.isolate import OutsideSocket, guard

_IMAGE = "pgvector/pgvector:pg18"
#: The exit code when Docker is stopped: the module was not refused, and it was not checked.
DID_NOT_RUN = 3
_CONTAINER_PREFIX = "kazsocial-module-check-"
_state = {"container": "", "notice": "", "no_copy": set(), "proved": set()}
_DOCKER_STOPPED = (
    "Docker is stopped, so this check did not run. "
    "Docker متوقف، لذا لم يُنفَّذ هذا الفحص."
)


class ContainerExists(RuntimeError):
    """The named container is already there. This run did not create it."""

    def __init__(self, name: str) -> None:
        super().__init__(
            f"Refusing to start: container {name} already exists. "
            "The check does not remove a container it did not create."
        )
_DATABASE = "kazsocial_check_test"
_TENANT = "00000000-0000-7000-8000-0000000000c1"
_OTHER = "00000000-0000-7000-8000-0000000000c2"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c3"
_ACCOUNT = "00000000-0000-7000-8000-0000000000c4"
_SKIP = object()
_ROLE = "kazsocial_check_probe"


@dataclass(frozen=True, slots=True)
class Explained:
    """One problem, and what the developer does about it, in both languages."""

    en: str
    ar: str
    do_en: str
    do_ar: str
    code: str = ""
    fields: tuple[tuple[str, str], ...] = ()


def _item(
    en: str, ar: str, do_en: str, do_ar: str,
    code: str = "", fields: tuple[tuple[str, str], ...] = (),
) -> Explained:
    return Explained(en, ar, do_en, do_ar, code, fields)


def explain(raw: str) -> Explained:
    """The English problem, its code, and what to do, in both languages.

    A plain string has not named its code. It is unclassified. The Arabic is
    not chosen by searching the English.
    """
    from kazsocial.kernel.diagnostics import CODES, Diagnostic

    if isinstance(raw, Diagnostic):
        pairs = tuple(sorted(raw.fields.items()))
        return _item(str(raw), raw.ar, raw.do_en, raw.do_ar, raw.code, pairs)
    if str(raw).startswith("hand-written cryptography"):
        return _item(
            str(raw),
            "تشفير مكتوب باليد. الوحدة تستدعي أداة، ولا تكتبها.",
            "Call the security module. Do not implement a primitive.",
            "استدع وحدة الأمن. لا تكتب أداة تشفير.",
            "hand_written_cryptography",
        )
    spec = CODES["unclassified"]
    return _item(str(raw), spec.ar, spec.do_en, spec.do_ar, "unclassified")


def _print(item: Explained) -> None:
    if item.code:
        print(f"code: {item.code}")
    print(f"problem: {item.en}")
    print(f"المشكلة: {item.ar}")
    print(f"what to do: {item.do_en}")
    print(f"ماذا تفعل: {item.do_ar}")
    print()


def _kind(module: ModuleInfo) -> str:
    """A module that implements ChannelPort is checked as a staff channel.

    An adapter that also implements NetworkPort still takes this path, so the
    channel check can reject the network port.
    """
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.testing.support import adapter_subclasses

    if adapter_subclasses(module, ChannelPort) or module.id.endswith(".channel"):
        return "channel"
    return "network"


def _contract(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[Explained]:
    from kazsocial.testing.channel import problems as channel_problems
    from kazsocial.testing.network import problems as network_problems

    try:
        if _kind(module) == "channel":
            found = channel_problems(module, installed)
        else:
            found = network_problems(module, installed)
    except Exception as exc:  # shown to the developer, not hidden
        found = [f"{module.id}: {type(exc).__name__}: {exc}"]
    return [explain(item) for item in found]


def _unproved_polls(module: ModuleInfo) -> list[str]:
    """What the contract stage could not prove about this module's polling."""
    from kazsocial.kernel.registry import RegistryKind, declarations
    from kazsocial.testing.binding import first_poll_note, repeated_arrival_note, webhook_note

    if not getattr(module, "path", None):
        return []
    found, _problems = declarations(module)
    notes = (
        sentence
        for kind, value in found if kind is RegistryKind.NETWORKS
        for sentence in (
            first_poll_note(str(value.id)), repeated_arrival_note(str(value.id)),
            webhook_note(str(value.id)),
        )
    )
    return [item for item in notes if item]


def ordered_migrations(modules: Sequence[ModuleInfo]) -> list[tuple[str, object]]:
    """Migration files in discover() order. Labels match that order."""
    from pathlib import Path

    from kazsocial.kernel.loader import dependency_order
    from kazsocial.kernel.sql import migration_files

    legacy = Path(__file__).resolve().parents[1] / "db" / "migrations"
    ordered = dependency_order(tuple(modules))
    early = [item for item in ordered if item.manifest.layer <= 2]
    late = [item for item in ordered if item.manifest.layer > 2]
    found: list[tuple[str, Path]] = []
    for module in (*early,):
        for path in migration_files(module.path):
            found.append((f"{module.id}/{path.stem}", path))
    for path in sorted(legacy.glob("*.sql")):
        found.append((path.stem, path))
    for module in late:
        for path in migration_files(module.path):
            found.append((f"{module.id}/{path.stem}", path))
    return found


def _utf8_stdio() -> None:
    """Write UTF-8 even when the console encoding cannot hold Arabic."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *args], capture_output=True, check=False,
            text=True, encoding="utf-8", errors="replace",
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            ["docker", *args], 127, "", "Docker is not available.")


def _done(en: str, ar: str) -> None:
    """One step that finished. A skipped step is not printed."""
    print(f"{en} {ar}", flush=True)


def _doing(en: str, ar: str) -> None:
    """A step that is about to start. Some take minutes and print nothing until they end."""
    print(f"{en} {ar}", flush=True)


def _options_of(module: ModuleInfo) -> list[object]:
    from kazsocial.kernel.registry import RegistryKind, declarations

    if not getattr(module, "path", None):
        return []
    found, _problems = declarations(module)
    return [value for kind, value in found if kind is RegistryKind.OPTIONS]


def _nothing_wired(module_id: str, options: Sequence[object]) -> str:
    """A sentence for an adapter with no wired option, such as an untouched starter.

    Its stubs pass the check, so "No problems" alone would read as "it works".
    """
    from kazsocial.kernel.options import Status

    mine = [item for item in options if ".adapters." in getattr(item, "anchor", "")]
    if not mine or any(item.status is Status.WIRED for item in mine):  # type: ignore[attr-defined]
        return ""
    return (
        f"No option of the adapter of {module_id} is marked wired. While its methods "
        "raise NotWired, it can neither send nor receive. "
        f"لا خيار في محول {module_id} معلم بأنه موصول. وما دامت طرقه ترفع NotWired "
        "فلا يرسل ولا يستقبل."
    )


def _daemon_stopped(detail: str) -> bool:
    """True when the Docker daemon is not running. A missing image is not this."""
    text = detail.lower()
    marks = (
        "cannot connect to the docker daemon",
        "is the docker daemon running",
        "docker_engine",
        "dockerdesktoplinuxengine",
        "error during connect",
        "npipe://",
    )
    return any(mark in text for mark in marks)


def _docker_unavailable(detail: str) -> Explained:
    text = " ".join(detail.split())[-300:]
    return _item(
        f"Docker or the image {_IMAGE} is not available. {text}",
        f"Docker أو الصورة {_IMAGE} غير متاحة.",
        "Start Docker and make that image available, then run the check again.",
        "شغّل Docker ووفّر هذه الصورة، ثم أعد الفحص.",
    )


def ensure_new_container(name: str, present: object | None = None) -> None:
    """Refuse when *name* already exists. *present* is a test double for inspect."""
    if present is None:
        exists = _docker("inspect", "--type", "container", name).returncode == 0
    else:
        exists = bool(present(name))  # type: ignore[operator]
    if exists:
        raise ContainerExists(name)


def _start(name: str) -> None:
    """Start Postgres under *name* and require its port to be on 127.0.0.1.

    A container this run did not create is left in place. If the port is not
    on 127.0.0.1, the container this run just created is removed.
    """
    ensure_new_container(name)
    started = _docker(
        "run", "-d", "--name", name, "--rm",
        "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
        "-e", "POSTGRES_USER=postgres",
        "-e", "POSTGRES_DB=postgres",
        _IMAGE,
    )
    if started.returncode != 0:
        detail = (started.stderr or started.stdout or "docker run failed")[-400:]
        raise RuntimeError(detail)
    mapped = _docker("port", name, "5432")
    binding = mapped.stdout.strip().splitlines()[0] if mapped.stdout.strip() else ""
    if not binding.startswith("127.0.0.1:"):
        _docker("rm", "-f", name)
        raise RuntimeError(f"the database port is not on 127.0.0.1: {binding!r}")


class _NoAnswer(RuntimeError):
    """psql failed without PostgreSQL saying the statement was wrong."""


def _psql(database: str, sql: str) -> str:
    """Run *sql* inside the local container. psql is not a Python import.

    A missing socket means Postgres is still starting. That is retried.
    A SQL error is not: it is raised with its SQLSTATE and where the server
    raised it, which the deletion proof reads. Any other failure raises
    :class:`_NoAnswer`.
    """
    last = "psql failed"
    for _ in range(8):
        proc = subprocess.run(
            ["docker", "exec", "-i", _state["container"], "psql", "-v", "ON_ERROR_STOP=1",
             "-v", "VERBOSITY=verbose", "-U", "postgres", "-d", database, "-q", "-t", "-A"],
            input=sql.encode("utf-8"), capture_output=True, check=False,
        )
        err = proc.stderr.decode("utf-8", "replace")
        out = proc.stdout.decode("utf-8", "replace")
        if proc.returncode == 0:
            return out
        last = err or out
        if "No such file or directory" not in last and "starting up" not in last:
            break
        time.sleep(0.5)
    if "ERROR:" not in last:
        raise _NoAnswer(last[-500:])
    # The first line holds the SQLSTATE, the end where the server raised it.
    said = last[last.index("ERROR:"):]
    if len(said) > 800:
        said = said.split("\n", 1)[0][:300] + "\n" + said[-500:]
    raise RuntimeError(said)


def _wait() -> None:
    last = "the database did not answer"
    ready = 0
    for _ in range(120):
        try:
            _psql("postgres", "select 1;")
        except RuntimeError as exc:
            ready = 0
            last = str(exc)
            time.sleep(0.5)
            continue
        ready += 1
        if ready >= 2:
            return
        time.sleep(0.5)
    logs = _docker("logs", "--tail", "20", _state["container"])
    detail = (logs.stderr or logs.stdout or "")[-300:]
    raise RuntimeError(f"{last[-300:]} {detail}")


# r is an ordinary table, p a partitioned table. The tenant proof reads these.
_SUPPORTED_KINDS = frozenset({"r", "p"})
# A view, a materialized view or a foreign table can show rows the proof never reads.
_ROW_KINDS = _SUPPORTED_KINDS | frozenset({"v", "m", "f"})
# The only application schema a module may create a relation in.
_SUPPORTED_SCHEMAS = frozenset({"public"})
_SYSTEM_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast")


@dataclass(frozen=True, slots=True)
class _Relation:
    """One relation in a non-system schema, named ``schema.name``."""

    schema: str
    name: str
    kind: str
    #: ``relrowsecurity|relforcerowsecurity`` from pg_class, or empty when unread.
    flags: str = ""

    @property
    def identity(self) -> str:
        return f"{self.schema}.{self.name}"


def _relation_sql() -> str:
    """Relations that can hold or show rows, outside Postgres's own schemas."""
    schemas = ", ".join(f"'{name}'" for name in _SYSTEM_SCHEMAS)
    kinds = ", ".join(f"'{kind}'" for kind in sorted(_ROW_KINDS))
    return (
        "select n.nspname || '|' || c.relname || '|' || c.relkind::text || '|' || "
        "c.relrowsecurity::text || '|' || c.relforcerowsecurity::text "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        f"where n.nspname not in ({schemas}) "
        "and n.nspname not like 'pg_temp_%' "
        "and n.nspname not like 'pg_toast_temp_%' "
        f"and c.relkind in ({kinds}) "
        "order by 1;"
    )


def _relations() -> tuple[_Relation, ...]:
    """Every application relation, with its schema-qualified name and its flags."""
    found: list[_Relation] = []
    for line in _psql(_DATABASE, _relation_sql()).splitlines():
        parts = line.strip().split("|")
        if len(parts) != 5 or not parts[0] or not parts[1] or not parts[2]:
            continue
        schema, name, kind, enabled, forced = parts
        found.append(_Relation(schema, name, kind, f"{enabled}|{forced}"))
    return tuple(found)


def _unsupported(rel: _Relation, owner: str) -> Explained | None:
    """Refuse a schema or a relation kind the tenant proof does not cover."""
    who = owner or "the database"
    if rel.schema not in _SUPPORTED_SCHEMAS:
        return _item(
            f"{who}: unsupported application schema {rel.identity}",
            f"{who}: مخطط تطبيق غير مدعوم {rel.identity}",
            "Create tables in public. The check refuses any other application schema.",
            "أنشئ الجداول في public. الفحص يرفض أي مخطط تطبيق آخر.",
            "unsupported_schema",
        )
    if rel.kind not in _SUPPORTED_KINDS:
        return _item(
            f"{who}: unsupported relation {rel.identity}",
            f"{who}: علاقة غير مدعومة {rel.identity}",
            "Use an ordinary or partitioned table. A view or a foreign table is refused.",
            "استخدم جدولا عاديا أو مجزأ. العرض أو الجدول الأجنبي مرفوض.",
            "unsupported_relation",
        )
    return None


def _qualified(name: str) -> str:
    return name if "." in name else f"public.{name}"


def _unaccounted(
    baseline: set[str], created: Mapping[str, set[str]], now: Sequence[_Relation],
) -> Explained | None:
    """A relation no migration diff attributed, and that the proof does not cover."""
    accounted = set(baseline)
    for names in created.values():
        accounted.update(_qualified(name) for name in names)
    for rel in now:
        if rel.identity in accounted:
            continue
        problem = _unsupported(rel, "")
        if problem is not None:
            return problem
        return _item(
            f"unaccounted relation {rel.identity}",
            f"علاقة بلا حساب {rel.identity}",
            "Every application relation must come from a module migration.",
            "كل علاقة في مخطط التطبيق يجب أن تأتي من ترحيل وحدة.",
            "unaccounted_relation",
        )
    return None


def _apply(installed: Sequence[ModuleInfo]) -> Explained | None:
    from kazsocial.kernel.errors import ConfigError

    try:
        files = ordered_migrations(installed)
    except ConfigError as exc:
        return explain(str(exc))
    now = _relations()
    baseline = {rel.identity for rel in now}
    known = set(baseline)
    created: dict[str, set[str]] = {}
    for label, path in files:
        try:
            _psql(_DATABASE, path.read_text(encoding="utf-8"))  # type: ignore[attr-defined]
        except RuntimeError as exc:
            return _item(
                f"{label} failed: {exc}",
                f"فشل الترحيل {label}: {exc}",
                "Fix that migration and run the check again.",
                "أصلح هذا الترحيل ثم أعد الفحص.",
            )
        now = _relations()
        owner = label.rsplit("/", 1)[0] if "/" in label else ""
        created.setdefault(owner, set())
        for rel in now:
            if rel.identity in known:
                continue
            problem = _unsupported(rel, owner)
            if problem is not None:
                return problem
            created[owner].add(rel.name)
        known = {rel.identity for rel in now}
    problem = _unaccounted(baseline, created, now)
    if problem is not None:
        return problem
    _state["tables"] = created
    _state["flags"] = {rel.identity: rel.flags for rel in now}
    return None


def _schema_name(table: str) -> tuple[str, str] | None:
    """``schema.name`` or a bare name in the supported schema."""
    if table.count(".") > 1:
        return None
    if "." in table:
        schema, name = table.split(".", 1)
    else:
        schema, name = "public", table
    if not schema.isidentifier() or not name.isidentifier():
        return None
    return schema, name


def _flags_for(table: str) -> str:
    """Row-security flags from the inventory, read again when the inventory has none.

    The value is ``relrowsecurity|relforcerowsecurity`` from ``pg_class``.
    """
    located = _schema_name(table)
    if located is None:
        return ""
    identity = f"{located[0]}.{located[1]}"
    stored = _state.get("flags")
    if isinstance(stored, dict) and identity in stored:
        return str(stored[identity])
    schema, name = located
    return _psql(
        _DATABASE,
        "select c.relrowsecurity::text || '|' || c.relforcerowsecurity::text "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        f"where n.nspname = '{schema}' and c.relname = '{name}';",
    ).strip()


def _created() -> dict[str, set[str]]:
    found = _state.get("tables")
    return found if isinstance(found, dict) else {}


def _actual(module: ModuleInfo) -> list[str]:
    """The tables this module's migrations actually created."""
    found = _created()
    if module.id not in found:
        return _tables(module)
    return sorted(found[module.id])


def _network_id(module: ModuleInfo) -> str:
    from kazsocial.kernel.registry import RegistryKind, declarations

    found, problems = declarations(module)
    if not problems:
        for kind, item in found:
            if kind is RegistryKind.NETWORKS and hasattr(item, "id"):
                return str(item.id)
    return module.id


class _Expr:
    """A SQL expression the fixture inserts as written."""

    def __init__(self, sql: str) -> None:
        self.sql = sql


#: What fixtures.ROWS may hold: each is written into the check's insert.
_ROW_VALUES = (str, int, float, Decimal, date, uuid.UUID, type(None))


def _sql_text(value: object) -> str:
    if isinstance(value, _Expr):
        return value.sql
    if isinstance(value, uuid.UUID):
        return "'" + str(value) + "'"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (float, Decimal)):
        return "'" + str(value) + "'"
    if isinstance(value, date):  # a datetime is a date
        return "'" + value.isoformat() + "'"
    if value is None:
        return "null"
    raise TypeError(type(value))


def _columns(table: str) -> list[tuple[str, str, str, str]]:
    query = (
        "select column_name || '|' || is_nullable || '|' || "
        "coalesce(column_default, '') || '|' || udt_name "
        "from information_schema.columns "
        f"where table_schema = 'public' and table_name = '{table}' "
        "order by ordinal_position;"
    )
    rows = []
    for line in _psql(_DATABASE, query).splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        name, nullable, default, udt = line.split("|", 3)
        rows.append((name, nullable, default, udt))
    return rows


def _cell(name: str, nullable: str, default: str, udt: str, account: str = _ACCOUNT) -> object:
    if name == "tenant_id":
        return uuid.UUID(_TENANT)
    if name == "account_id":
        return uuid.UUID(account)
    if name == "workspace_id":
        return uuid.UUID(_WORKSPACE)
    if name == "id" and udt == "uuid":
        return uuid.uuid4()
    if default or nullable == "YES":
        return _SKIP
    if udt == "uuid":
        return uuid.uuid4()
    if udt in {"text", "varchar", "bpchar", "citext", "name"}:
        return "check"
    if udt.startswith("_"):
        return "{}"
    if udt in {"bytea", "xml", "hstore", "tsvector"}:
        return ""
    if udt in {"int2", "int4", "int8"}:
        return 0
    if udt == "bool":
        return False
    if udt in {"timestamptz", "timestamp", "date"}:
        return _Expr("now()")
    if udt == "jsonb":
        return _Expr("'{}'::jsonb")
    if udt == "json":
        return _Expr("'{}'::json")
    if udt in {"float4", "float8", "numeric"}:
        return 0
    return _SKIP


def _module_fixtures(
    module: ModuleInfo, tables: Mapping[str, Collection[str]],
) -> dict[str, dict[str, object]] | Explained:
    """The module's declared fixture values, from an optional ``fixtures.py``.

    ``ROWS`` maps a table to column values the check uses instead of its
    synthetic ones. It supplies values and nothing else: a column named
    there is still proved unless its type holds no words or the database closes it.
    """
    import importlib

    name = f"{module.package}.fixtures"
    try:
        source = importlib.import_module(name)
    except ImportError as exc:
        if isinstance(exc, ModuleNotFoundError) and exc.name == name:
            return {}
        return _item(
            f"{module.id}: fixtures.py could not be imported: {type(exc).__name__}: {exc}",
            f"{module.id}: تعذّر استيراد fixtures.py: {type(exc).__name__}: {exc}",
            "Fix the import error inside fixtures.py, or remove the file.",
            "أصلح خطأ الاستيراد داخل fixtures.py، أو احذف الملف.",
        )
    rows = getattr(source, "ROWS", {})
    if not isinstance(rows, dict):
        return _item(
            f"{module.id}: fixtures.ROWS is not a dict of dicts",
            f"{module.id}: fixtures.ROWS ليس قاموسا من قواميس",
            'Write ROWS = {"<table>": {"<column>": <value>}}.',
            'اكتب ROWS = {"<table>": {"<column>": <value>}}.',
        )
    checked: dict[str, dict[str, object]] = {}
    for table, values in rows.items():
        if not isinstance(table, str) or table not in tables:
            return _item(
                f"{module.id}: fixtures.ROWS names the table {table!r}, "
                "which this module did not create",
                f"{module.id}: fixtures.ROWS يسمي الجدول {table!r}، ولم تنشئه هذه الوحدة",
                "Name a table your own migrations create.",
                "سمِّ جدولا تنشئه ترحيلاتك.",
            )
        if not isinstance(values, dict):
            return _item(
                f"{module.id}: fixtures.ROWS[{table!r}] is not a dict",
                f"{module.id}: fixtures.ROWS[{table!r}] ليس قاموسا",
                "Give each table a dict of column values.",
                "اجعل لكل جدول قاموسا من قيم الأعمدة.",
            )
        for column in values:
            if not isinstance(column, str) or column not in tables[table]:
                return _item(
                    f"{module.id}: fixtures.ROWS names the column {column!r}, "
                    f"which {table} does not have",
                    f"{module.id}: fixtures.ROWS يسمي العمود {column!r}، وليس في {table}",
                    "Name a column of that table.",
                    "سمِّ عمودا من ذلك الجدول.",
                )
            if not isinstance(values[column], _ROW_VALUES):
                kind = type(values[column]).__name__
                return _item(
                    f"{module.id}: fixtures.ROWS[{table!r}][{column!r}] is a {kind}, "
                    "which the check cannot write",
                    f"{module.id}: fixtures.ROWS[{table!r}][{column!r}] من النوع {kind}، "
                    "ولا يستطيع الفحص كتابته",
                    "Give a str, int, float, Decimal, bool, date, datetime, UUID or None.",
                    "أعط str أو int أو float أو Decimal أو bool أو date أو datetime "
                    "أو UUID أو None.",
                )
        checked[table] = values
    return checked


def _row(
    table: str, account: str, overrides: dict[str, object] | None,
) -> dict[str, str] | Explained:
    """The final value of each column a probe insert names, as SQL. Made once.

    The row and the stored message it is a copy of are both written from it.
    """
    if not table.isidentifier():
        return _item(
            f"{table}: the table name is not an identifier",
            f"{table}: اسم الجدول ليس معرّفا",
            "Name the table with lowercase letters and underscores.",
            "سمّ الجدول بأحرف صغيرة وشرطات سفلية.",
        )
    from kazsocial.testing.deletion import _types, _unplain, plain_problem

    columns = _columns(table)
    if not columns:
        return _item(
            f"{table}: the migration did not create the table",
            f"{table}: الترحيل لم ينشئ الجدول",
            "Create the table in migrations/.",
            "أنشئ الجدول في migrations/.",
        )
    for name in _unplain([name for name, *_rest in columns]):
        return explain(plain_problem(table, name))
    types = _types(lambda sql: _psql(_DATABASE, sql), table)
    row: dict[str, str] = {}
    for name, nullable, default, udt in columns:
        if types[name].generated:
            # The database computes it, so no insert names it.
            if overrides and name in overrides:
                return explain(note(
                    "generated_in_rows",
                    f"{table}.{name} is generated, and fixtures.ROWS gives it a value. "
                    "Give the value to the columns it is computed from",
                    detail=f"{table}.{name}",
                ))
            continue
        if overrides and name in overrides:
            row[name] = _sql_text(overrides[name])
            continue
        value = _cell(name, nullable, default, udt, account)
        # A message id is named also where the column has a default: the stored
        # message has to carry the same one.
        if value is _SKIP and name == "external_id" and udt in {"text", "varchar"}:
            value = "check"
        if value is _SKIP:
            continue
        if value == "check" and udt in {"varchar", "bpchar"}:
            value = value[:types[name].length]
        row[name] = _sql_text(value)
    return row


def _insert_of(table: str, row: Mapping[str, str]) -> str:
    return f"insert into {table} ({', '.join(row)}) values ({', '.join(row.values())});"


def _message_of(row: Mapping[str, str]) -> str:
    """The stored message *row* is a copy of, or ``""`` where it names none.

    ``kazsocial_keep_copy`` takes words only for a stored message.
    """
    external, account = row.get("external_id"), row.get("account_id")
    if external is None or account is None or external == "null":
        return ""
    return (
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
        "external_id, visibility, occurred_at, received_at) "
        f"select gen_random_uuid(), tenant_id, id, 'check', 'check', {external}, "
        f"'public', now(), now() from conv_accounts where id = {account} "
        "on conflict (tenant_id, account_id, external_id) do nothing;"
    )


def _account_for(module_id: str) -> str:
    """One account id for this module. A second network does not reuse it."""
    return str(uuid.uuid5(uuid.UUID(_ACCOUNT), module_id))


def _fixture_sql(modules: Sequence[ModuleInfo]) -> str:
    """One connected account per network. Other modules keep the shared account."""
    # _ACCOUNT stays, so the row-security insert names an account that exists.
    # Each network also gets its own account. The proof uses that one.
    rows: list[tuple[str, str]] = [(_ACCOUNT, "check.network")]
    seen: set[str] = {_ACCOUNT}
    networks = [module for module in modules if _kind(module) == "network"]
    for module in networks:
        account = _account_for(module.id)
        if account in seen:
            continue
        seen.add(account)
        rows.append((account, _network_id(module).replace("'", "")))
    values = ",\n".join(
        f"('{account}', '{_TENANT}', '{_WORKSPACE}', '{network}', 'check', 'check', now())"
        for account, network in rows
    )
    return (
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{_TENANT}', 'modulecheck', 'Check', 'فحص');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'main', 'Main', 'رئيسي');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) values "
        f"{values};\n"
    )


def _tables(module: ModuleInfo) -> list[str]:
    from kazsocial.kernel.sql import module_sql, table_bodies

    return sorted(table_bodies(module_sql(module.path)))


def _leak_insert(
    table: str, account: str, overrides: dict[str, object] | None = None,
) -> str:
    """Insert a row that claims the owner's tenant. The session tenant is the other one.

    The values are literals. A select would see no row and look like a refusal.
    """
    row = _row(table, account, overrides)
    if isinstance(row, Explained):
        return "select 1"
    message = _message_of(row)
    if message:
        try:
            _psql(_DATABASE, message)
        except RuntimeError:
            pass  # The insert below is refused, and says why.
    return _insert_of(table, row).rstrip(";")


def _unique_names(table: str) -> set[str]:
    """Unique columns. A second probe row cannot reuse their values."""
    if not table.isidentifier():
        return set()
    found = _psql(
        _DATABASE,
        "select a.attname from pg_index i "
        "join pg_class r on r.oid = i.indrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        "join pg_attribute a on a.attrelid = r.oid and a.attnum = any (i.indkey) "
        f"where n.nspname = 'public' and r.relname = '{table}' "
        "and i.indisunique and not a.attisdropped;",
    )
    return {line.strip() for line in found.splitlines() if line.strip().isidentifier()}


def _probe_value(udt: str) -> object:
    """A new value of *udt* for a second probe row."""
    from kazsocial.testing.deletion import _typed_token

    token = _typed_token(udt)
    if udt == "uuid":
        return uuid.UUID(token)
    if udt in {"int2", "int4", "int8"}:
        return int(token)
    if udt == "bool":
        return False
    return token


def _probe_row(table: str, fixtures: dict[str, object] | None) -> dict[str, object]:
    """Fixture values, plus a typed value for each unique column the fixture does not set."""
    from kazsocial.testing.deletion import _foreign_columns, _types

    row = dict(fixtures or {})
    udts = {name: udt for name, _nullable, _default, udt in _columns(table)}
    types = _types(lambda sql: _psql(_DATABASE, sql), table)
    foreign = _foreign_columns(lambda sql: _psql(_DATABASE, sql), table)
    for name in sorted(_unique_names(table)):
        if name in row or name in {"tenant_id", "account_id", "id"} or name in foreign:
            continue
        if types[name].generated:
            continue
        value = _probe_value(udts.get(name, "text"))
        row[name] = value[:types[name].length] if isinstance(value, str) else value
    return row


def _security(
    tables: Sequence[str], fixtures: dict[str, dict[str, object]] | None = None,
    accounts: Mapping[str, str] | None = None,
) -> list[Explained]:
    """Read and write *tables* as a role that is not a superuser."""
    fixtures = fixtures or {}
    out: list[Explained] = []
    for table in tables:
        if _schema_name(table) is None:
            out.append(_item(
                f"unaccounted relation {table}",
                f"علاقة بلا حساب {table}",
                "Name the relation schema.name, with both parts as ordinary identifiers.",
                "سمّ العلاقة schema.name، وكل جزء معرّف عادي.",
                "unaccounted_relation",
            ))
            continue
        flags = _flags_for(table)
        if flags != "true|true":
            out.append(_item(
                f"{table}: row security is not enabled and forced",
                f"{table}: أمن الصفوف غير مفعّل وغير مفروض",
                "Enable and force row security. Read it from pg_class, not from the migration text.",
                "فعّل أمن الصفوف وافرضه. اقرأه من pg_class، لا من نص الترحيل.",
            ))
        account = (accounts or {}).get(table, _ACCOUNT)
        probe_row = _probe_row(table, fixtures.get(table))
        owner_insert = _leak_insert(table, account, probe_row)
        # The row placed for the proof, inserted again once that one is gone.
        same_insert = _leak_insert(table, account, fixtures.get(table))
        leak_insert = _leak_insert(table, account, _probe_row(table, fixtures.get(table)))
        script = f"""grant select, insert, update, delete on table {table} to {_ROLE};
do $$
declare leaked int;
declare seen int;
declare n int;
declare state text;
begin
  set local role {_ROLE};
  perform set_config('kazsocial.tenant_id', '{_OTHER}', true);
  select count(*) into leaked from {table};
  perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
  select count(*) into seen from {table};
  if leaked <> 0 then
    raise exception 'leaked';
  end if;
  if seen <> 1 then
    raise exception 'hidden';
  end if;
  perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
  begin
    update {table} set tenant_id = '{_OTHER}' where tenant_id = '{_TENANT}';
    get diagnostics n = row_count;
    if n <> 0 then
      raise exception 'reassigned';
    end if;
  exception
    when others then
      if SQLERRM = 'reassigned' then
        raise exception 'reassigned';
      end if;
      -- Only a row-security refusal is protection. Any other error is
      -- reported, and the message names the constraint.
      if SQLERRM not like '%row-level security%' then
        raise exception 'reassign-error: %', SQLERRM;
      end if;
  end;
  perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
  select count(*) into seen from {table};
  perform set_config('kazsocial.tenant_id', '{_OTHER}', true);
  select count(*) into leaked from {table};
  if leaked <> 0 or seen <> 1 then
    raise exception 'reassigned';
  end if;
  begin
    perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
    {owner_insert};
    raise exception 'owner-inserted';
  exception
    when others then
      if SQLERRM <> 'owner-inserted' then
        -- A table may hold one row for each organisation or account. Take the
        -- placed row away, insert it again, and undo both.
        begin
          perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
          delete from {table} where tenant_id = '{_TENANT}';
          {same_insert};
          raise exception 'owner-inserted';
        exception
          when others then
            if SQLERRM <> 'owner-inserted' then
              raise exception 'owner-insert-error: %', SQLERRM;
            end if;
        end;
      end if;
  end;
  begin
    perform set_config('kazsocial.tenant_id', '{_OTHER}', true);
    {leak_insert};
    raise exception 'wrote';
  exception
    when others then
      if SQLERRM = 'wrote' then
        raise exception 'leaked-write';
      end if;
      if SQLERRM not like '%row-level security%' then
        raise exception 'insert-error: %', SQLERRM;
      end if;
  end;
  perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
  update {table} set tenant_id = tenant_id where tenant_id = '{_TENANT}';
  get diagnostics n = row_count;
  if n < 1 then
    raise exception 'hidden-write';
  end if;
  perform set_config('kazsocial.tenant_id', '{_OTHER}', true);
  delete from {table} where tenant_id = '{_TENANT}';
  get diagnostics n = row_count;
  if n <> 0 then
    raise exception 'leaked-delete';
  end if;
  begin
    perform set_config('kazsocial.tenant_id', '{_TENANT}', true);
    delete from {table} where tenant_id = '{_TENANT}';
    get diagnostics n = row_count;
    raise exception 'rollback';
  exception
    when others then
      if SQLERRM = 'rollback' then
        if n < 1 then
          raise exception 'hidden-delete';
        end if;
      else
        raise exception 'delete-error: %', SQLERRM;
      end if;
  end;
end $$;
"""
        try:
            _psql(_DATABASE, script)
        except RuntimeError as exc:
            text = str(exc)
            if "leaked-write" in text:
                out.append(_item(
                    f"{table}: a row was written for another organisation",
                    f"{table}: كُتب صف لمنظمة أخرى",
                    "The write policy must refuse a row whose tenant_id is not kazsocial.tenant_id.",
                    "سياسة الكتابة يجب أن ترفض صفا لا يطابق tenant_id فيه kazsocial.tenant_id.",
                ))
            elif "hidden-write" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not write its row",
                    f"{table}: المنظمة المالكة لم تستطع كتابة صفها",
                    "The same policy must allow a write when kazsocial.tenant_id matches.",
                    "السياسة نفسها يجب أن تسمح بالكتابة عندما يطابق kazsocial.tenant_id.",
                ))
            elif "leaked-delete" in text:
                out.append(_item(
                    f"{table}: a row was deleted for another organisation",
                    f"{table}: حُذف صف لمنظمة أخرى",
                    "The delete policy must refuse a row whose tenant_id is not kazsocial.tenant_id.",
                    "سياسة الحذف يجب أن ترفض صفا لا يطابق tenant_id فيه kazsocial.tenant_id.",
                ))
            elif "hidden-delete" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not delete its row",
                    f"{table}: المنظمة المالكة لم تستطع حذف صفها",
                    "The same policy must allow the delete when kazsocial.tenant_id matches.",
                    "السياسة نفسها يجب أن تسمح بالحذف عندما يطابق kazsocial.tenant_id.",
                ))
            elif "reassign-error" in text:
                out.append(_item(
                    f"{table}: the tenant reassignment was refused by something "
                    f"other than row security: {exc}",
                    f"{table}: رُفض نقل المنظمة لسبب غير أمن الصفوف: {exc}",
                    "Only the row-security policy may refuse the new tenant. "
                    "The message names the other constraint.",
                    "سياسة أمن الصفوف وحدها ترفض المنظمة الجديدة. الرسالة تسمي القيد الآخر.",
                ))
            elif "reassigned" in text:
                out.append(_item(
                    f"{table}: a row's tenant was reassigned",
                    f"{table}: أُعيد تعيين منظمة الصف",
                    "The write policy must refuse a new tenant_id. Both organisations' views are checked.",
                    "سياسة الكتابة يجب أن ترفض tenant_id جديدا. يُفحص منظر المنظمتين.",
                ))
            elif "owner-insert-error" in text:
                out.append(_item(
                    f"{table}: the probe role could not insert for its own tenant",
                    f"{table}: دور الفحص لم يستطع الإدراج لمنظمته",
                    "The same role inserts a row whose tenant_id is kazsocial.tenant_id.",
                    "الدور نفسه يدرج صفا يطابق tenant_id فيه kazsocial.tenant_id.",
                ))
            elif "insert-error" in text:
                out.append(_item(
                    f"{table}: the insert was refused by something other than row security: {exc}",
                    f"{table}: رُفض الإدراج لسبب غير أمن الصفوف: {exc}",
                    "The probe values were inserted as the owner. Only the policy may refuse them.",
                    "قيم الفحص أُدرجت كالمالك. السياسة وحدها ترفضها لمنظمة أخرى.",
                ))
            elif "delete-error" in text:
                out.append(_item(
                    f"{table}: the delete could not be checked: {exc}",
                    f"{table}: تعذّر فحص الحذف: {exc}",
                    "The owner's row must be deletable, or the proof cannot tell it from a leak.",
                    "صف المالك يجب أن يكون قابلا للحذف، وإلا لم يميّز الإثبات بينه وبين التسريب.",
                ))
            elif "leaked" in text:
                out.append(_item(
                    f"{table}: a row was visible to another organisation",
                    f"{table}: ظهر صف لمنظمة أخرى",
                    "The policy must hide rows whose tenant_id is not kazsocial.tenant_id.",
                    "يجب أن تخفي السياسة الصفوف التي لا يطابق tenant_id فيها kazsocial.tenant_id.",
                ))
            elif "hidden" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not see its row",
                    f"{table}: المنظمة المالكة لم تر صفها",
                    "The same policy must show the row when kazsocial.tenant_id matches.",
                    "السياسة نفسها يجب أن تُظهر الصف عندما يطابق kazsocial.tenant_id.",
                ))
            else:
                out.append(_item(
                    f"{table}: row security could not be read: {exc}",
                    f"{table}: تعذّرت قراءة أمن الصفوف: {exc}",
                    "The probe role is not a superuser and does not bypass row security.",
                    "دور الفحص ليس مستخدما فائقا ولا يتجاوز أمن الصفوف.",
                ))
    return out


def _one_row_keys(table: str) -> str:
    """Drop, in the check's database, each unique key that allows one row only.

    The deletion proof puts a control row beside the row it deletes. A key on
    nothing but the organisation, workspace or account would refuse that row.
    Row security was checked with the key in place.
    """
    return (
        "do $$ declare r record; begin for r in select i.indexrelid::regclass as index_name, "
        "c.conname from pg_index i left join pg_constraint c on c.conindid = i.indexrelid "
        "and c.conrelid = i.indrelid "
        f"where i.indrelid = 'public.{table}'::regclass and i.indisunique and not exists ("
        "select 1 from unnest(i.indkey) as k(n) left join pg_attribute a "
        "on a.attrelid = i.indrelid and a.attnum = k.n where a.attname is null "
        "or a.attname not in ('tenant_id', 'workspace_id', 'account_id')) loop "
        "if r.conname is null then execute format('drop index %s', r.index_name); "
        f"else execute format('alter table public.{table} drop constraint %I cascade', "
        "r.conname); end if; end loop; end $$;"
    )


def _organisation_tables(module: ModuleInfo) -> list[str]:
    """The created tables that hold an organisation's rows: all but the global ones."""
    return [name for name in _actual(module) if name not in module.manifest.global_tables]


def _shared_tables(module: ModuleInfo) -> list[Explained]:
    """A global table has no organisation, and the runtime role may only read it.

    The runtime's own preparation takes every write grant on a table with no
    ``tenant_id`` from the runtime role. It does not take a grant to everyone,
    and it cannot stop a ``security definer`` function.
    """
    out: list[Explained] = []
    for table in sorted(set(_actual(module)) & set(module.manifest.global_tables)):
        if any(name == "tenant_id" for name, *_rest in _columns(table)):
            out.append(explain(note(
                "global_table_has_tenant",
                f"{module.id}: {table}: a global table has tenant_id",
            )))
            continue
        # A write in a function's whole definition: any schema, a quoted or
        # qualified name, and a body written in SQL's own form.
        written = (
            r"\m(insert\s+into|update|delete\s+from|merge\s+into)\s+(only\s+)?"
            r'("?\w+"?\s*\.\s*)?"?' + table + r'(?!\w)|\mtruncate\M[^;]*\m' + table + r"\M"
        )
        writable = _psql(_DATABASE, (
            f"select has_table_privilege('{_ROLE}', 'public.{table}', "
            "'insert, update, delete, truncate') or "
            f"has_any_column_privilege('{_ROLE}', 'public.{table}', 'insert, update') or "
            "exists (select 1 from pg_proc p where case when p.prosecdef "
            "and p.prokind in ('f', 'p') then pg_get_functiondef(p.oid) ~* "
            f"'{written}' else false end);"
        )).strip()
        if writable != "f":
            out.append(explain(note(
                "global_table_writable",
                f"{module.id}: {table}: a global table can be written at run time, "
                "by a grant to everyone or a security definer function",
            )))
    return out


def _prove(
    modules: Sequence[ModuleInfo], fixtures: dict[str, dict[str, object]] | None = None,
) -> list[Explained]:
    """Kind-only deletion clears the copy. A lift writes nothing back."""
    from kazsocial.testing.deletion import Unanswered, content_tables, prove_deletion

    networks = [module for module in modules if _kind(module) == "network"]
    if not networks:
        return []

    def run(sql: str) -> str:
        try:
            return _psql(_DATABASE, sql)
        except _NoAnswer as exc:
            raise Unanswered(str(exc)) from exc

    found: list[Explained] = []
    proved = False
    skipped = False
    for module in networks:
        _doing(f"Proving deletion for {module.id}.", f"يجري إثبات الحذف لـ {module.id}.")
        try:
            owned = tuple(_organisation_tables(module))
            shared = sorted(set(_actual(module)) - set(owned))
            if shared:
                names = ", ".join(shared)
                _done(
                    f"Shared tables of {module.id}, read-only at run time, not proved for "
                    f"deletion: {names}. Put nothing a network sent in them.",
                    f"جداول {module.id} المشتركة للقراءة فقط وقت التشغيل ولم يثبت حذفها: "
                    f"{names}. لا تضع فيها ما أرسلته شبكة.",
                )
            if not content_tables(run, module, owned):
                _state["no_copy"].add(module.id)
                _done(
                    f"No table of {module.id} holds a copy of content; no deletion to prove.",
                    f"لا جدول في {module.id} يحمل نسخة من المحتوى، فلا حذف يُثبت.",
                )
                continue
            for table, _columns_of in content_tables(run, module, owned):
                run(_one_row_keys(table))
            unproved: list[str] = []
            problems = prove_deletion(
                run, module, _TENANT, _account_for(module.id), tables=owned,
                rows=fixtures or {}, unproved=unproved,
            )
        except (Unanswered, _NoAnswer):
            print(
                f"It was not proved that {module.id} clears its copies: the database gave no "
                "answer while its tables were read or prepared. "
                f"لم يثبت أن {module.id} يمسح نسخه: لم تُجب قاعدة البيانات أثناء قراءة "
                "جداوله أو تحضيرها.",
                flush=True,
            )
            skipped = True
            continue
        except RuntimeError as exc:
            return [_item(
                f"{module.id}: the deletion proof could not run: {exc}",
                f"{module.id}: تعذّر تشغيل إثبات الحذف: {exc}",
                "Fix the migration. A kind-only update must clear the copy.",
                "أصلح الترحيل. تحديث kind فقط يجب أن يمسح النسخة.",
            )]
        found.extend(explain(item) for item in problems)
        for sentence in unproved:
            print(sentence, flush=True)
        skipped = skipped or bool(unproved)
        if not problems and not unproved:
            _state["proved"].add(module.id)
            proved = True
    if found:
        return found
    if proved and not skipped:
        _done(
            "Deletion behaviour proved. Writes made at the same time were not tried.",
            "أُثبت سلوك الحذف. لم تُجرَّب الكتابات المتزامنة.",
        )
    return []


def _answered_by_the_database(item: Explained) -> bool:
    """A reading of the migration text that the applied schema has already answered.

    Where no table holds a copy, nothing needs a handler or a trigger. Where the
    deletion was proved, a trigger is there and fires, however it was written.
    """
    trigger = item.code in ("no_sql_trigger", "does_not_fire_on_kind")
    for module_id in _state["no_copy"]:
        if (trigger or item.code == "no_on_network_deletion") and item.en.startswith(module_id + ":"):
            return True
    return trigger and any(item.en.startswith(m + ":") for m in _state["proved"])


def _database(installed: Sequence[ModuleInfo], modules: Sequence[ModuleInfo]) -> list[Explained]:
    """Apply migrations, read and write each module table, and prove a deletion.

    The container name is new for this run. It is removed only when this run
    created it. A name that already exists refuses the run.
    """
    name = _CONTAINER_PREFIX + uuid.uuid4().hex[:12]
    _state["created"] = False
    _doing(
        "Starting a disposable PostgreSQL and applying migrations. This can take some minutes.",
        "يجري تشغيل PostgreSQL مؤقت وتطبيق الترحيلات. قد يستغرق ذلك بضع دقائق.",
    )
    try:
        return _database_body(name, installed, modules)
    finally:
        if _state["created"]:
            _docker("rm", "-f", name)
        _state["container"] = ""
        _state["created"] = False


def _database_body(
    name: str, installed: Sequence[ModuleInfo], modules: Sequence[ModuleInfo],
) -> list[Explained]:
    try:
        _start(name)
    except ContainerExists as exc:
        return [_item(
            str(exc),
            "الحاوية موجودة من قبل. الفحص لا يحذف حاوية لم ينشئها.",
            "Leave that container. The check creates a new name and removes only that one.",
            "اترك تلك الحاوية. الفحص ينشئ اسما جديدا ولا يحذف إلا إياه.",
        )]
    except RuntimeError as exc:
        if _daemon_stopped(str(exc)):
            _state["notice"] = _DOCKER_STOPPED
            return []
        return [_docker_unavailable(str(exc))]
    _state["created"] = True
    _state["container"] = name
    try:
        _wait()
    except RuntimeError as exc:
        return [_item(
            f"The check database did not answer. {exc}",
            "قاعدة الفحص لم تجب.",
            "Start Docker and run the check again. No later step is reported as done.",
            "شغّل Docker ثم أعد الفحص. لا تُبلَّغ خطوة لاحقة كأنها تمت.",
        )]
    server_db = _psql("postgres", "select current_database();").strip()
    if "test" in server_db:
        return [_item(
            f"Refusing to change {server_db!r}: that is not the disposable check database.",
            f"رفض تغيير {server_db!r}: هذه ليست قاعدة الفحص المؤقتة.",
            "The check creates kazsocial_check_test and does not reuse another database.",
            "الفحص ينشئ kazsocial_check_test ولا يعيد استخدام قاعدة أخرى.",
        )]
    _psql("postgres", f"drop database if exists {_DATABASE};\ncreate database {_DATABASE};")
    current = _psql(_DATABASE, "select current_database();").strip()
    if "test" not in current:
        return [_item(
            f"Refusing to change {current!r}: the database name must contain test.",
            f"رفض تغيير {current!r}: اسم قاعدة البيانات يجب أن يحتوي test.",
            "Use a database whose name contains test.",
            "استخدم قاعدة بيانات يحتوي اسمها على test.",
        )]
    failed = _apply(installed)
    if failed is not None:
        return [failed]
    _done(
        f"Migrations applied on {name}.",
        f"طُبّقت الترحيلات على {name}.",
    )
    for module in modules:
        unseen = sorted(set(_actual(module)) - set(_tables(module)))
        if unseen:
            return [_item(
                f"{module.id}: the migration created {unseen[0]}, which the check did not see.",
                f"{module.id}: أنشأ الترحيل {unseen[0]}، ولم يره الفحص.",
                "Name each table plainly: create table <name> ( ... ), one lower-case word.",
                "سمّ كل جدول ببساطة: create table <name> ( ... )، كلمة واحدة صغيرة.",
            )]
    leftover = sorted(_created().get("", ()))
    if leftover:
        return [_item(
            f"A migration outside the modules created {leftover[0]}.",
            f"أنشأ ترحيل خارج الوحدات {leftover[0]}.",
            "Move the table into a module's own migrations.",
            "انقل الجدول إلى ترحيلات وحدة.",
        )]
    _psql(_DATABASE, (
        f"do $$ begin if not exists (select 1 from pg_roles where rolname = '{_ROLE}') "
        f"then create role {_ROLE} nosuperuser nobypassrls; end if; end $$;\n"
        f"grant usage on schema public to {_ROLE};\n"
        f"grant select on all tables in schema public to {_ROLE};\n"
        # What the runtime role holds on it (prepare_runtime_role): a copy's
        # hold takes the account's row for share, which needs more than select.
        f"grant select, insert, update, delete on conv_accounts to {_ROLE};"
    ))
    _psql(_DATABASE, _fixture_sql(modules))
    fixtures: dict[str, dict[str, object]] = {}
    for module in modules:
        tables = {
            table: tuple(name for name, *_rest in _columns(table))
            for table in _actual(module)
        }
        declared = _module_fixtures(module, tables)
        if isinstance(declared, Explained):
            return [declared]
        fixtures.update(declared)
    accounts: dict[str, str] = {}
    for module in modules:
        account = _account_for(module.id) if _kind(module) == "network" else _ACCOUNT
        for table in _organisation_tables(module):
            accounts[table] = account
            row = _row(table, account, fixtures.get(table))
            if isinstance(row, Explained):
                return [row]
            statement = _insert_of(table, row)
            try:
                message = _message_of(row)
                if message:
                    _psql(_DATABASE, message)
                _psql(_DATABASE, statement)
            except RuntimeError as exc:
                return [_item(
                    f"{table}: could not place a row to test row security: {exc}",
                    f"{table}: تعذّر وضع صف لفحص أمن الصفوف: {exc}",
                    "Make a row insertable with tenant_id and the columns you require.",
                    "اجعل الصف قابلا للإدراج مع tenant_id والأعمدة المطلوبة.",
                )]
    secured = _security(
        [table for module in modules for table in _organisation_tables(module)], fixtures,
        accounts)
    for module in modules:
        secured.extend(_shared_tables(module))
    if secured:
        return secured
    _done(
        "Row security checked as a non-superuser.",
        "فُحص أمن الصفوف بدور ليس مستخدما فائقا.",
    )
    return _prove(modules, fixtures)


def modules_under_check(
    plugins: Sequence[ModuleInfo], wanted: Sequence[str],
) -> tuple[tuple[ModuleInfo, ...], tuple[ModuleInfo, ...]]:
    """Modules to report, and every plugin kept for comparison.

    A named check still compares uuids, prefixes and dependencies with the
    plugins it does not report.
    """
    if not wanted:
        found = tuple(plugins)
        return found, found
    chosen = set(wanted)
    selected = tuple(item for item in plugins if item.id in chosen)
    return selected, tuple(plugins)


def check(wanted: Sequence[str]) -> list[Explained]:
    """Problems for the named plugin modules, or every plugin module."""
    _state["notice"] = ""
    try:
        with guard():
            return _check(wanted)
    except OutsideSocket as exc:
        return [_item(
            f"The check opened a socket to {exc.host}.",
            f"فتح الفحص مقبسا إلى {exc.host}.",
            "Do not open a socket except to 127.0.0.1 or ::1.",
            "لا تفتح مقبسا إلا إلى 127.0.0.1 أو ::1.",
        )]


def _check(wanted: Sequence[str]) -> list[Explained]:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.loader import find_builtin, find_plugins

    try:
        plugins = find_plugins()
    except ConfigError as exc:
        return [explain(str(exc))]
    chosen = set(wanted)
    if chosen:
        have = {item.id for item in plugins}
        missing = sorted(chosen - have)
        if missing:
            return [_item(
                f"No installed module has the id {missing[0]!r}.",
                f"لا وحدة مثبّتة بالمعرّف {missing[0]!r}.",
                "Install the package so its kazsocial.modules entry point is visible.",
                "ثبّت الحزمة حتى يظهر مدخل kazsocial.modules.",
            )]
    elif not plugins:
        return [_item(
            "No module is installed through the kazsocial.modules entry points.",
            "لا وحدة مثبّتة عبر مداخل kazsocial.modules.",
            "Install your package. The entry point name is the module id.",
            "ثبّت حزمتك. اسم المدخل هو معرّف الوحدة.",
        )]
    from kazsocial.testing.profiles import profile_notice_items, profile_problems
    from kazsocial.testing.support import others_faults

    selected, compared = modules_under_check(plugins, wanted)
    installed = tuple(find_builtin()) + compared
    out: list[Explained] = []
    _state["no_copy"], _state["proved"] = set(), set()
    for module in selected:
        _done(f"Module loaded: {module.id}.", f"تم تحميل الوحدة: {module.id}.")
        _doing(
            f"Checking {module.id}'s code and running it against stand-ins.",
            f"يجري فحص شيفرة {module.id} وتشغيلها أمام بدائل.",
        )
        out.extend(_contract(module, installed))
        for sentence_of in _unproved_polls(module):
            print(sentence_of, flush=True)
        sentence = _nothing_wired(module.id, _options_of(module))
        if sentence:
            print(sentence, flush=True)
        found = profile_problems(module, installed)
        notices = profile_notice_items(module, installed)
        for item in notices:
            _print(explain(item))
        if found:
            out.extend(explain(item) for item in found)
        else:
            _done("Profiles validated.", "تم التحقق من ملفات التعريف.")
    for item in others_faults(selected, installed):
        print(
            "Notice, not a fault of the checked module: startup will refuse this "
            "installation. تنبيه وليس خطأ في الوحدة المفحوصة: سيرفض بدء التشغيل هذا التثبيت."
        )
        _print(explain(item))
    out.extend(_database(installed, selected))
    return [item for item in out if not _answered_by_the_database(item)]


#: Said after a clean result, so that it is not read as more than it is.
_NOT_PROVED = (
    "Not proved: that a send leaves once, that the permit is looked at again after a wait, "
    "that two database writes at once are safe, and who a message is for when the fixture "
    "does not say. A person other than the author reviews these. "
    "لم يثبت: أن الإرسال يخرج مرة واحدة، وأن الإذن يُنظر فيه ثانية بعد الانتظار، وأن "
    "كتابتين متزامنتين في قاعدة البيانات آمنتان، ولمن الرسالة حين لا يقول المثال. "
    "يراجع هذه شخص غير مؤلف الوحدة."
)


def main(argv: Sequence[str] | None = None) -> int:
    """Print problems and return 0 when there are none."""
    _utf8_stdio()
    try:
        found = check(() if argv is None else argv)
    except Exception as exc:  # a failure of the check itself, still in both languages
        found = [_item(
            f"The check stopped: {type(exc).__name__}: {exc}",
            f"توقف الفحص: {type(exc).__name__}: {exc}",
            "Fix the cause named above and run the check again.",
            "أصلح السبب المذكور أعلاه ثم أعد الفحص.",
        )]
    notice = str(_state.get("notice") or "")
    if notice:
        print(notice)
    if not found:
        if notice:
            return DID_NOT_RUN
        print(_NOT_PROVED)
        print("No problems. لا مشكلات.")
        return 0
    for item in found:
        _print(item)
    return 1


