"""Prove a network deletion on the check database.

The proof stores two rows. A tombstone for one of them must clear every text
copy on that row and leave the other row alone. The same text is written
before the tombstone, so a constraint that rejects one word is not protection.
The insert must clear by itself. A later kind change must clear a row the
insert did not touch. Writing the text back while the tombstone is active
must be refused. A lift must not write it back. Tombstone ids are new on
every run.

A module that stores no text copy has nothing to prove. The proof does not
require a column named ``body``. It reads the database catalogue, and a text
column is a copy unless the database itself limits it to a closed set: an
enum type, a CHECK of literals, or a CHECK that limits a reference to a form
such as ``secret://``. A name ending in ``_ref`` is not an exemption, and
neither is a foreign key. A module's fixtures supply values; they never
exempt a column.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone

from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.sql import module_sql, table_bodies

_TEXT = frozenset({"text", "varchar", "json", "jsonb", "bytea"})
_NOT_COPY = frozenset({"external_id", "id"})
_PROBE = "back"
_CONTROL = "front"
_LITERAL = r"'((?:[^']|'')*)'"
_CAST = re.compile(r"::[A-Za-z_][A-Za-z0-9_ ]*(\[\])?")
_WORD = re.compile(r"[A-Za-z_]\w*")


def _columns(run: Callable[[str], str], table: str) -> list[tuple[str, str]]:
    """``(name, udt)`` for *table*, in table order."""
    query = (
        "select column_name || '|' || udt_name from information_schema.columns "
        f"where table_schema = 'public' and table_name = '{table}' "
        "order by ordinal_position;"
    )
    found: list[tuple[str, str]] = []
    for line in run(query).splitlines():
        line = line.strip()
        if "|" not in line:
            continue
        name, udt = line.split("|", 1)
        if name.isidentifier():
            found.append((name, udt))
    return found


def _type_kinds(run: Callable[[str], str], table: str) -> dict[str, bool]:
    """Column name -> whether its type is an enum, a closed list of labels."""
    query = (
        "select a.attname || '|' || t.typtype::text from pg_attribute a "
        "join pg_class c on c.oid = a.attrelid "
        "join pg_namespace n on n.oid = c.relnamespace "
        "join pg_type t on t.oid = a.atttypid "
        f"where n.nspname = 'public' and c.relname = '{table}' "
        "and a.attnum > 0 and not a.attisdropped order by a.attnum;"
    )
    kinds: dict[str, bool] = {}
    for line in run(query).splitlines():
        line = line.strip()
        if "|" in line:
            name, kind = line.split("|", 1)
            kinds[name] = kind == "e"
    return kinds


def _checks(run: Callable[[str], str], table: str) -> list[str]:
    """The table's CHECK definitions, as the catalogue gives them."""
    query = (
        "select pg_get_constraintdef(c.oid) from pg_constraint c "
        "join pg_class r on r.oid = c.conrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        f"where n.nspname = 'public' and r.relname = '{table}' and c.contype = 'c';"
    )
    return [line.strip() for line in run(query).splitlines() if line.strip()]


def _plain(definition: str) -> str:
    """A check definition without casts or parentheses, for matching only."""
    text = definition.strip()
    if text.upper().startswith("CHECK"):
        text = text[5:]
    text = _CAST.sub("", text)
    text = text.replace("(", " ").replace(")", " ")
    return " ".join(text.split())


def _closed_column(definition: str) -> str:
    """The column a CHECK limits to a list of literals, or '' when unsure."""
    text = _plain(definition)
    match = re.fullmatch(
        rf"(\w+)\s*=\s*ANY\s+ARRAY\s*\[(?:\s*{_LITERAL}\s*,?)+\]",
        text, re.IGNORECASE,
    )
    if match:
        return match.group(1)
    match = re.fullmatch(rf"(\w+)\s*=\s*{_LITERAL}", text)
    return match.group(1) if match else ""


def _closed_columns(definitions: Sequence[str]) -> set[str]:
    """Columns the catalogue shows are limited to a closed list."""
    found: set[str] = set()
    for definition in definitions:
        name = _closed_column(definition)
        if name:
            found.add(name)
    return found


def _outer(text: str) -> str:
    """Drop one matching pair of parentheses around the whole text."""
    text = text.strip()
    while text.startswith("(") and text.endswith(")") and _balanced(text[1:-1]):
        text = text[1:-1].strip()
    return text


def _balanced(text: str) -> bool:
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _ands(text: str) -> list[str]:
    """Top-level AND parts. OR stays inside a part."""
    parts: list[str] = []
    depth = 0
    start = 0
    lower = text.lower()
    i = 0
    while i < len(text):
        char = text[i]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and lower.startswith(" and ", i):
            parts.append(text[start:i].strip())
            i += 5
            start = i
            continue
        i += 1
    parts.append(text[start:].strip())
    return [part for part in parts if part]


_FORCED = re.compile(r"^(\w+)\s+like\s+'secret://%'$", re.IGNORECASE)
_NULLABLE = re.compile(
    r"^(\w+)\s+is\s+null\s+or\s+(\w+)\s+like\s+'secret://%'$", re.IGNORECASE,
)


def _forced_column(conjunct: str) -> str:
    """The column one conjunct forces into ``secret://``, or ''."""
    text = _outer(conjunct)
    if re.search(r"\bnot\b", text, re.IGNORECASE):
        return ""
    match = _FORCED.match(text)
    if match:
        return match.group(1)
    match = _NULLABLE.match(text)
    if match and match.group(1) == match.group(2):
        return match.group(1)
    return ""


def _normal_check(definition: str) -> str:
    text = _CAST.sub("", definition.strip())
    if text.lower().startswith("check"):
        text = text[5:]
    return _outer(re.sub(r"~~", "like", text, flags=re.IGNORECASE))


def _reference_forms(definitions: Sequence[str], names: set[str]) -> set[str]:
    """Columns a CHECK forces into ``secret://`` and nothing else.

    A conjunct on that column alone, a positive anchored match, null allowed.
    Negation, OR with another predicate, and an unanchored pattern do not.
    """
    found: set[str] = set()
    for definition in definitions:
        if "secret://" not in definition.lower():
            continue
        for conjunct in _ands(_normal_check(definition)):
            column = _forced_column(conjunct)
            if column in names:
                found.add(column)
    return found


def _named_checks(
    run: Callable[[str], str], table: str,
) -> list[tuple[str, str, bool]] | None:
    """``(name, definition, validated)`` for each CHECK, or None when unread."""
    query = (
        "select c.conname || '|' || c.convalidated::text || '|' || "
        "pg_get_constraintdef(c.oid) from pg_constraint c "
        "join pg_class r on r.oid = c.conrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        f"where n.nspname = 'public' and r.relname = '{table}' and c.contype = 'c';"
    )
    try:
        out = run(query)
    except (AssertionError, RuntimeError, OSError):
        return None
    found: list[tuple[str, str, bool]] = []
    for line in out.splitlines():
        line = line.strip()
        if line.count("|") < 2:
            if line:
                return None
            continue
        name, validated, definition = line.split("|", 2)
        flag = validated.strip().lower()
        found.append((name.strip(), definition.strip(), flag in {"t", "true"}))
    return found


def _forcing_names(checks: Sequence[tuple[str, str, bool]], column: str) -> tuple[str, ...]:
    """Validated checks whose text forces *column* into ``secret://`` on every row."""
    names = []
    for name, definition, validated in checks:
        if not validated or not name.isidentifier():
            continue
        if column in _reference_forms((definition,), {column}):
            names.append(name)
    return tuple(names)


def _probe_forms(run: Callable[[str], str], table: str, names: set[str]) -> set[str] | None:
    """Columns a validated check forces into ``secret://``, proved on every row.

    None when this runner cannot ask Postgres. A column is exempt only when
    its definition forces the form for every row and an update of every row
    to plain text is refused by that constraint's own name. A length limit,
    a NOT VALID check, and a check that lets one row through do not exempt.
    """
    if not table.isidentifier() or not names:
        return set()
    checks = _named_checks(run, table)
    if checks is None:
        return None
    listed = [name for name in sorted(names) if name.isidentifier()]
    if not listed:
        return set()
    # An unforced column passes an empty array. array[null] is not empty.
    parts = []
    for column in listed:
        forcing = _forcing_names(checks, column)
        listed_names = ", ".join(f"'{item}'" for item in forcing)
        array = f"array[{listed_names}]::text[]" if forcing else "array[]::text[]"
        parts.append(f"('{column}', {array})")
    pairs = ", ".join(parts)
    script = (
        "select name || '|' || result from ("
        "select pair.name, pg_temp.kx_form_result('" + table + "', pair.name, pair.forcing) "
        "as result from (values " + pairs + ") as pair(name, forcing)"
        ") probe;"
    )
    prepare = (
        "create or replace function pg_temp.kx_form_result("
        "tbl text, col text, forcing text[]) "
        "returns text language plpgsql as $kx$ "
        "declare rec record; cname text; saw boolean := false; "
        "begin "
        "if forcing is null or cardinality(forcing) = 0 then return 'copy'; end if; "
        "for rec in execute format('select ctid from %I', tbl) loop "
        "  saw := true; "
        "  begin "
        "    execute format('update %I set %I = %L where ctid = $1', tbl, col, 'plain note') "
        "      using rec.ctid; "
        "    return 'copy'; "
        "  exception "
        "    when check_violation then "
        "      get stacked diagnostics cname = constraint_name; "
        "      if not (cname = any(forcing)) then return 'copy'; end if; "
        "    when others then return 'copy'; "
        "  end; "
        "end loop; "
        "if not saw then return 'skip'; end if; "
        "for rec in execute format('select ctid from %I', tbl) loop "
        "  begin "
        "    execute format('update %I set %I = %L where ctid = $1', tbl, col, "
        "'xsecret://vault/one') using rec.ctid; "
        "    return 'copy'; "
        "  exception "
        "    when check_violation then "
        "      get stacked diagnostics cname = constraint_name; "
        "      if not (cname = any(forcing)) then return 'copy'; end if; "
        "    when others then return 'copy'; "
        "  end; "
        "end loop; "
        "begin "
        "  execute format('update %I set %I = %L where ctid = "
        "(select ctid from %I limit 1)', tbl, col, 'secret://vault/one', tbl); "
        "exception when others then return 'copy'; "
        "end; "
        "return 'exempt'; "
        "end $kx$; "
    )
    try:
        out = run(prepare + script)
    except (AssertionError, RuntimeError, OSError):
        return None
    found: set[str] = set()
    seen = False
    for line in out.splitlines():
        line = line.strip()
        if "|" not in line:
            continue
        name, result = line.split("|", 1)
        result = result.strip()
        if result == "skip":
            continue
        seen = True
        if result == "exempt" and name in names:
            found.add(name)
    return found if seen else None


def _content_columns(
    run: Callable[[str], str], table: str, columns: list[tuple[str, str]],
) -> tuple[str, ...]:
    """Every text copy. ``body`` is first when the table has one.

    A text column is not a copy only when the database itself limits it to a
    closed set: an enum, a CHECK of literals, or a CHECK that limits a
    reference to a form such as ``secret://``. A name and a foreign key do not.
    """
    enums = _type_kinds(run, table)
    definitions = _checks(run, table)
    closed = _closed_columns(definitions)
    text_names = {name for name, udt in columns if udt in _TEXT}
    parsed = _reference_forms(definitions, text_names)
    probed = _probe_forms(run, table, text_names)
    # The probe replaces nothing. Either answer of "no", or a probe that
    # cannot name the constraint, leaves the column a copy. A runner that
    # cannot ask Postgres at all keeps the definition.
    if probed is None:
        forms = parsed
    else:
        forms = parsed & probed
    names = [
        name for name, udt in columns
        if udt in _TEXT and name not in _NOT_COPY
        and not enums.get(name) and name not in closed and name not in forms
    ]
    if "body" in names:
        names.remove("body")
        names.insert(0, "body")
    return tuple(names)


def _form_columns(run: Callable[[str], str], table: str) -> set[str]:
    """Text columns a CHECK constrains in form: a length, a pattern, another rule."""
    names = {name for name, _udt in _columns(run, table)}
    found: set[str] = set()
    for definition in _checks(run, table):
        if _closed_column(definition):
            continue
        found |= set(_WORD.findall(_plain(definition))) & names
    return found


def content_tables(
    run: Callable[[str], str], module: ModuleInfo, tables: Sequence[str] | None = None,
) -> list[tuple[str, tuple[str, ...]]]:
    """``(table, text columns)`` pairs. Empty when the module stores no copy.

    *tables* are the relations the migrations actually created. Without it,
    the tables parsed from the migration text are used. A text column is a
    copy unless the database limits it to a closed set.
    """
    names = (
        [name for name in sorted(table_bodies(module_sql(module.path))) if name.isidentifier()]
        if tables is None
        else [name for name in tables if name.isidentifier()]
    )
    found: list[tuple[str, tuple[str, ...]]] = []
    for name in names:
        columns = _content_columns(run, name, _columns(run, name))
        if columns:
            found.append((name, columns))
    return found


def _sql(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _read(run: Callable[[str], str], table: str, column: str, row_id: str) -> str | None:
    """The text, or None when the row is gone. An empty copy is ``''``."""
    query = (
        f"select '|' || coalesce({column}, '') || '|' from {table} "
        f"where id = {_sql(row_id)};"
    )
    for line in run(query).splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|") and len(line) >= 2:
            return line[1:-1]
    return None


def _one_id(run: Callable[[str], str], table: str, tenant: str) -> str:
    query = f"select id::text from {table} where tenant_id = {_sql(tenant)} limit 1;"
    for line in run(query).splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def _unique_columns(run: Callable[[str], str], table: str) -> set[str]:
    """Columns of a unique index. A copied value is not the tombstone refusing."""
    query = (
        "select a.attname from pg_index i "
        "join pg_class r on r.oid = i.indrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        "join pg_attribute a on a.attrelid = r.oid and a.attnum = any (i.indkey) "
        f"where n.nspname = 'public' and r.relname = '{table}' "
        "and i.indisunique and not a.attisdropped;"
    )
    return {line.strip() for line in run(query).splitlines() if line.strip().isidentifier()}


def _udt(run: Callable[[str], str], table: str) -> dict[str, str]:
    return {name: udt for name, udt in _columns(run, table)}


def _foreign_columns(run: Callable[[str], str], table: str) -> set[str]:
    """Columns a foreign key owns. A new value has to exist on the other side."""
    if not table.isidentifier():
        return set()
    query = (
        "select a.attname from pg_constraint c "
        "join pg_class r on r.oid = c.conrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        "join pg_attribute a on a.attrelid = r.oid and a.attnum = any (c.conkey) "
        f"where n.nspname = 'public' and r.relname = '{table}' and c.contype = 'f' "
        "and not a.attisdropped;"
    )
    try:
        out = run(query)
    except (AssertionError, RuntimeError, OSError):
        return set()
    return {line.strip() for line in out.splitlines() if line.strip().isidentifier()}


def _typed_token(udt: str) -> str:
    """A new literal of *udt*. Quoted later, so an integer is digits.

    A date or a timestamp varies. A second row with the same value would
    fail a unique index on that column, and the proof would blame the tombstone.
    """
    nonce = uuid.uuid4().int
    if udt == "uuid":
        return str(uuid.UUID(int=nonce))
    if udt == "int2":
        return str(1 + (nonce % 32000))
    if udt in {"int4", "int8"}:
        return str(1 + (nonce % 1_000_000_000))
    if udt == "date":
        return (date(1990, 1, 1) + timedelta(days=nonce % 20000)).isoformat()
    if udt in {"timestamptz", "timestamp"}:
        stamp = datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(
            seconds=nonce % 150_000_000, microseconds=(nonce // 8) % 1_000_000,
        )
        return stamp.strftime("%Y-%m-%d %H:%M:%S.%f+00")
    if udt == "bool":
        return "false"
    return "u-" + uuid.uuid4().hex


def _fresh_unique(
    run: Callable[[str], str], table: str, reserved: Mapping[str, str],
) -> dict[str, str]:
    """A new value for each unique column this insert does not already set.

    The value matches the column's type. A foreign key keeps the copied value:
    a new key would have to exist on the other side. A module fixture in
    *reserved* wins over a generated value.
    """
    keep = {"tenant_id", "account_id"}
    types = _udt(run, table)
    foreign = _foreign_columns(run, table)
    found: dict[str, str] = {}
    for name in sorted(_unique_columns(run, table)):
        if name in reserved or name in keep or name in foreign:
            continue
        found[name] = _typed_token(types.get(name, "text"))
    return found


def _insert_copy(
    run: Callable[[str], str], table: str, source_id: str, overrides: dict[str, str],
) -> None:
    """Insert a copy. Unique columns get a new value unless the caller set one."""
    full = {**_fresh_unique(run, table, overrides), **overrides}
    _clone(run, table, source_id, full)


def _clone(
    run: Callable[[str], str], table: str, source_id: str, overrides: dict[str, str],
) -> None:
    columns = [name for name, _udt in _columns(run, table)]
    exprs = [_sql(overrides[name]) if name in overrides else name for name in columns]
    run(
        f"insert into {table} ({', '.join(columns)}) "
        f"select {', '.join(exprs)} from {table} where id = {_sql(source_id)};"
    )


def _tombstone(
    run: Callable[[str], str], row_id: str, tenant: str, account: str, external: str,
    subject: str = "content",
) -> None:
    run(
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"({_sql(row_id)}, {_sql(tenant)}, {_sql(account)}, {_sql(external)}, {_sql(subject)}, "
        "'suspended', now() - interval '1 minute');"
    )


def _assign(run: Callable[[str], str], table: str, row_id: str, assignments: list[str]) -> bool:
    """Whether the update was accepted. A refusal is False. A bad statement raises."""
    statement = f"update {table} set {', '.join(assignments)} where id = {_sql(row_id)};"
    try:
        run(statement)
    except RuntimeError as exc:
        text = str(exc)
        if "does not exist" in text or "syntax error" in text:
            raise
        return False
    return True


def prove_deletion(
    run: Callable[[str], str],
    module: ModuleInfo,
    tenant: str,
    account: str,
    tables: Sequence[str] | None = None,
    rows: Mapping[str, Mapping[str, object]] | None = None,
) -> list[str]:
    """English problems. Empty when every copy is cleared, scoped, and not restored.

    *rows* are the values the module declares in ``fixtures.ROWS``. They supply
    the probe word of a copy with a format constraint. They never exempt a column
    from the proof.
    """
    values = rows or {}
    tables = content_tables(run, module, tables)
    if not tables:
        return []
    for table, columns in tables:
        item = _prove_table(run, module, table, columns, tenant, account, values)
        if item:
            return [item]
    return []


def _words(
    run: Callable[[str], str], table: str, columns: tuple[str, ...],
    rows: Mapping[str, Mapping[str, object]],
) -> tuple[dict[str, str], dict[str, str]]:
    """The probe and control word for each copy.

    A column with a format constraint takes the value the module declares, so a
    length or a pattern does not refuse the probe word.
    """
    forms = _form_columns(run, table)
    declared = rows.get(table, {})
    probe: dict[str, str] = {}
    control: dict[str, str] = {}
    for column in columns:
        value = declared.get(column)
        if column in forms and isinstance(value, str) and value:
            probe[column] = value
            control[column] = value
        else:
            probe[column] = _PROBE
            control[column] = "control"
    return probe, control


def _kept(
    run: Callable[[str], str], table: str, columns: tuple[str, ...], row_id: str,
    words: Mapping[str, str],
) -> bool:
    return all(_read(run, table, column, row_id) == words[column] for column in columns)


def _prove_table(
    run: Callable[[str], str],
    module: ModuleInfo,
    table: str,
    columns: tuple[str, ...],
    tenant: str,
    account: str,
    rows: Mapping[str, Mapping[str, object]],
) -> str:
    names = {name for name, _udt in _columns(run, table)}
    target_id = _one_id(run, table, tenant)
    if not target_id:
        return note("found_no_row", f"{module.id}: the deletion proof found no row")
    external = "obj-" + uuid.uuid4().hex
    control_external = "ctl-" + uuid.uuid4().hex
    control_id = str(uuid.uuid4())
    probe, control = _words(run, table, columns, rows)
    assignment = [f"{column} = {_sql(probe[column])}" for column in columns]
    if "external_id" in names:
        assignment.append(f"external_id = {_sql(external)}")
    if not _assign(run, table, target_id, assignment) or not _kept(
        run, table, columns, target_id, probe
    ):
        return note("could_not_be_written_before",
                    f"{module.id}: the probe text could not be written before the deletion")
    overrides = {"id": control_id, **control}
    if "external_id" in names:
        overrides["external_id"] = control_external
    try:
        _insert_copy(run, table, target_id, overrides)
    except RuntimeError:
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    tombstone_id = str(uuid.uuid4())
    subject = external if "external_id" in names else control_external
    _tombstone(run, tombstone_id, tenant, account, subject)
    for column in columns:
        if _read(run, table, column, target_id) != "":
            return note(
                "did_not_clear_the_copy",
                f"{module.id}: an inserted tombstone did not clear the copy in {table}.{column} "
                "when the content is deleted or the person is erased",
            )
    if not _kept(run, table, columns, control_id, control):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    # Kind alone, with another account holding the same external id.
    other_id = str(uuid.uuid4())
    other_account = str(uuid.uuid4())
    run(
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) "
        f"select {_sql(other_account)}, tenant_id, workspace_id, network, "
        f"'other-' || id::text, 'other', now() from conv_accounts "
        f"where id = {_sql(account)};"
    )
    other = {"id": other_id, "account_id": other_account, **probe}
    if "external_id" in names:
        other["external_id"] = subject
    try:
        _insert_copy(run, table, target_id, other)
    except RuntimeError:
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    run(
        "update conv_network_deletions "
        f"set kind = 'withheld' where id = {_sql(tombstone_id)};"
    )
    for column in columns:
        if _read(run, table, column, other_id) in ("",):
            return note("cleared_another_account",
                    f"{module.id}: a kind-only deletion cleared another account")
    # A person tombstone names the same external id. It must not clear a
    # content row, and an insert while it is active must be refused or clear.
    _tombstone(run, str(uuid.uuid4()), tenant, account, control_external, subject="person")
    if not _kept(run, table, columns, control_id, control):
        return note("cleared_a_content_row",
                    f"{module.id}: a person deletion cleared a content row")
    for column in columns:
        accepted = _assign(run, table, target_id, [f"{column} = {_sql(probe[column])}"])
        if _read(run, table, column, target_id) == probe[column]:
            # Text landed on an active tombstone. A kind-only update must still
            # clear it. The old body returns early when the previous lift is null.
            run(
                "update conv_network_deletions "
                f"set kind = 'withheld' where id = {_sql(tombstone_id)};"
            )
            if _read(run, table, column, target_id) == probe[column]:
                return note(
                    "did_not_clear_the_copy",
                    f"{module.id}: a kind-only deletion did not clear the copy in {table}.{column} "
                    "when the content is deleted or the person is erased",
                )
            return note(
                "accepted_text",
                f"{module.id}: an active tombstone accepted text in {table}.{column}",
            )
        if not accepted and _assign(run, table, target_id, [f"{column} = {_sql(_CONTROL)}"]):
            # The write was refused. A constraint that refuses the probe word
            # is not the tombstone: another word would land.
            _assign(run, table, target_id, [f"{column} = ''"])
            return note(
                "not_the_deletion",
                f"{module.id}: a constraint, not the deletion, refused text in {table}.{column}",
            )
    if "external_id" in names:
        rehearsal = str(uuid.uuid4())
        try:
            _insert_copy(run, table, control_id, {
                "id": rehearsal,
                "external_id": "reh-" + uuid.uuid4().hex,
                **probe,
            })
        except RuntimeError:
            return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
        inserted = str(uuid.uuid4())
        try:
            _insert_copy(run, table, control_id, {
                "id": inserted, "external_id": external, **probe,
            })
        except RuntimeError:
            # The same shape succeeded before the tombstone. This refusal is the deletion.
            pass
        else:
            for column in columns:
                if _read(run, table, column, inserted) not in ("",):
                    return note(
                        "accepted_text",
                        f"{module.id}: a tombstone accepted an insert with text in {table}.{column}",
                    )
    run(f"update conv_network_deletions set lifted_at = now() where id = {_sql(tombstone_id)};")
    for column in columns:
        if _read(run, table, column, target_id) not in ("",):
            return note("wrote_the_copy_back", f"{module.id}: a lift wrote the copy back")
    if not _kept(run, table, columns, control_id, control):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    # The tombstone keeps its external id. A kind change that drops the lift
    # must clear text written while it was lifted. An insert-only trigger does not.
    restored = [f"{column} = {_sql(probe[column])}" for column in columns]
    if not _assign(run, table, target_id, restored) or not _kept(
        run, table, columns, target_id, probe
    ):
        return note("did_not_clear_the_copy",
                    f"{module.id}: a kind-only deletion did not clear the copy")
    run(
        "update conv_network_deletions "
        f"set kind = 'withheld', lifted_at = null where id = {_sql(tombstone_id)};"
    )
    for column in columns:
        if _read(run, table, column, target_id) != "":
            return note(
                "did_not_clear_the_copy",
                f"{module.id}: a kind-only deletion did not clear the copy in {table}.{column} "
                "when the content is deleted or the person is erased",
            )
    if not _kept(run, table, columns, control_id, control):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    return ""
