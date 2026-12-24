"""Prove a network deletion on the check database.

The proof stores two rows. A tombstone for one of them must clear every text
copy on that row and leave the other row alone. The same text is written
before the tombstone, so a constraint that rejects one word is not protection.
The insert must clear by itself. A later kind change must clear a row the
insert did not touch. Writing the text back while the tombstone is active
must be refused. A lift must not write it back. Tombstone ids are new on
every run. The kind the runtime writes, ``deleted``, is proved twice: as a
change of kind alone on a row that holds words, and as a new tombstone.

A module that stores no copy has nothing to prove. The proof does not
require a column named ``body``. It reads the database catalogue, and every
column can hold words, and so is a copy, unless its type is known to hold none
(:data:`_NO_WORDS`, and arrays of those) or the database itself limits it to a
closed set: an enum type, a CHECK of literals, or a CHECK that limits a
reference to a form such as ``secret://``. The probe is written in a form of
the column's own type and compared with what the database stored. A name
ending in ``_ref`` is not an exemption, and
neither is a foreign key. A module's fixtures supply values; they never
exempt a column.
"""

from __future__ import annotations

import json
import itertools
import re
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.sql import module_sql, table_bodies

#: The types that can hold no words. A column of any other type, or of an array
#: of one, is a copy.
_NO_WORDS = frozenset({
    "uuid", "int2", "int4", "int8", "float4", "float8", "numeric", "money", "oid", "bool",
    "bit", "varbit", "date", "time", "timetz", "timestamp", "timestamptz", "interval",
    "inet", "cidr", "macaddr", "macaddr8", "vector", "halfvec", "sparsevec",
    "int4range", "int8range", "numrange", "daterange", "tsrange", "tstzrange",
    "int4multirange", "int8multirange", "nummultirange", "datemultirange",
    "tsmultirange", "tstzmultirange",
})
#: Types that take a word as it is written.
_WORDS = frozenset({"text", "varchar", "bpchar", "citext", "name", "char"})
_NOT_COPY = frozenset({"external_id", "id"})
#: A column name the statements of the check can write without quoting it.
_PLAIN = re.compile(r"[a-z_][a-z0-9_]*")
#: The probe word, the control word, and another word for a refused probe.
_PROBES = ("back", "control", "front")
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
        found.append((name, udt))
    return found


def _unplain(columns: Sequence[str]) -> list[str]:
    """Names a statement would have to quote. The check writes none of them."""
    return [name for name in columns if not _PLAIN.fullmatch(name)]


def plain_problem(table: str, column: str) -> str:
    return note(
        "column_not_plain",
        f"{table}.{column}: a column name must be a plain lower-case name "
        "(letters, digits and underscores), so the check can write it",
        detail=f"{table}.{column}",
    )


@dataclass(frozen=True, slots=True)
class _Type:
    """A column's own type: a domain resolved, and an array to its element."""

    base: str
    array: bool = False
    enum: bool = False
    #: The most characters a ``varchar(n)`` or ``char(n)`` takes.
    length: int | None = None
    #: The database computes it. The proof reads it and never writes it.
    generated: bool = False
    #: A generated column's expression, on one line.
    expression: str = ""

    @property
    def holds_words(self) -> bool:
        return not self.enum and self.base not in _NO_WORDS


def _types(
    run: Callable[[str], str], table: str, columns: list[tuple[str, str]] | None = None,
) -> dict[str, _Type]:
    """Column name -> its type, from ``information_schema`` and ``pg_type``."""
    found = {
        name: _Type(udt.removeprefix("_"), array=udt.startswith("_"))
        for name, udt in (_columns(run, table) if columns is None else columns)
    }
    query = (
        "select a.attname || '|' || l.typtype::text || '|' || l.typname || '|' || "
        "(f.typcategory = 'A' and f.typelem <> 0)::text || '|' || "
        "coalesce(nullif(a.atttypmod, -1), nullif(t.typtypmod, -1), -1)::text || '|' || "
        "(a.attgenerated <> '' or a.attidentity = 'a')::text || '|' || "
        # Last, because an expression can hold the separator.
        "case when a.attgenerated <> '' then coalesce((select "
        "translate(pg_get_expr(x.adbin, x.adrelid), E'\\n\\r', '  ') from pg_attrdef x "
        "where x.adrelid = a.attrelid and x.adnum = a.attnum), '') else '' end "
        "from pg_attribute a "
        "join pg_class c on c.oid = a.attrelid "
        "join pg_namespace n on n.oid = c.relnamespace "
        "join pg_type t on t.oid = a.atttypid "
        # f is the type behind a domain, e the element of an array of it.
        "join pg_type f on f.oid = case when t.typtype = 'd' then t.typbasetype else t.oid end "
        "left join pg_type e on f.typcategory = 'A' and e.oid = f.typelem "
        "join pg_type l on l.oid = case when e.oid is null then f.oid "
        "when e.typtype = 'd' then e.typbasetype else e.oid end "
        f"where n.nspname = 'public' and c.relname = '{table}' "
        "and a.attnum > 0 and not a.attisdropped order by a.attnum;"
    )
    for line in run(query).splitlines():
        parts = line.strip().split("|", 6)
        if len(parts) < 2 or parts[0] not in found:
            continue
        known = found[parts[0]]
        base, array, length, generated = known.base, known.array, None, False
        expression = ""
        if len(parts) == 7:
            base, array = parts[2], parts[3] in {"t", "true"}
            typmod = int(parts[4])
            if base in {"varchar", "bpchar"} and typmod > 4:
                length = typmod - 4
            generated = parts[5] in {"t", "true"}
            expression = parts[6]
        found[parts[0]] = _Type(base, array, parts[1] == "e", length, generated, expression)
    return found


def _element(kind: _Type, word: str) -> str | None:
    """*word* as one value of the base type, or None for a type not known here."""
    if kind.base in _WORDS:
        return word[: 1 if kind.base == "char" else kind.length]
    if kind.base in {"json", "jsonb"}:
        return json.dumps(word)
    if kind.base == "bytea":
        return "\\x" + word.encode().hex()
    if kind.base == "xml":
        return f"<w>{word}</w>"
    if kind.base == "hstore":
        return f'"w"=>"{word}"'
    if kind.base in {"tsvector", "tsquery"}:
        return f"'{word}'"
    return None


def _value(kind: _Type, word: str) -> str | None:
    """*word* as the column takes it, in an array when the column is one."""
    one = _element(kind, word)
    if one is None or not kind.array:
        return one
    return '{"' + one.replace("\\", "\\\\").replace('"', '\\"') + '"}'


def _cleared(kind: _Type) -> frozenset[str]:
    """What the database shows for a value that holds nothing. NULL reads as ''."""
    if kind.array:
        return frozenset({"", "{}"})
    if kind.base in {"json", "jsonb"}:
        return frozenset({"", "{}", "[]", '""', "null"})
    if kind.base == "bytea":
        return frozenset({"", "\\x"})
    return frozenset({""})


def _blank(kind: _Type) -> str:
    """A value of the type that holds nothing."""
    if kind.array:
        return "{}"
    if kind.base in {"json", "jsonb"}:
        return "{}"
    return ""


def _checks(run: Callable[[str], str], table: str) -> list[str]:
    """The table's CHECK definitions, as the catalogue gives them."""
    query = (
        "select pg_get_constraintdef(c.oid) from pg_constraint c "
        "join pg_class r on r.oid = c.conrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        f"where n.nspname = 'public' and r.relname = '{table}' and c.contype = 'c';"
    )
    return [line.strip() for line in run(query).splitlines() if line.strip()]


def _domain_checks(run: Callable[[str], str], table: str) -> list[str]:
    """The CHECKs of each column's domain, with the column's name for ``VALUE``.

    A domain over a domain is not read, so its column stays a copy.
    """
    query = (
        "select a.attname || '|' || pg_get_constraintdef(c.oid) from pg_attribute a "
        "join pg_class r on r.oid = a.attrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        "join pg_constraint c on c.contypid = a.atttypid and c.contype = 'c' "
        "and c.convalidated "
        f"where n.nspname = 'public' and r.relname = '{table}' "
        "and a.attnum > 0 and not a.attisdropped;"
    )
    found: list[str] = []
    for line in run(query).splitlines():
        name, bar, definition = line.strip().partition("|")
        if bar and _PLAIN.fullmatch(name):
            found.append(re.sub(r"\bVALUE\b", name, definition))
    return found


def _sources(types: Mapping[str, _Type]) -> dict[str, tuple[str, ...]]:
    """Generated column -> the columns its expression names.

    A word of the expression that is also a column name counts, so the answer
    can name too many columns and never too few.
    """
    found: dict[str, tuple[str, ...]] = {}
    for name, kind in types.items():
        if not kind.expression:
            continue
        # A string and a one-word cast are not columns.
        words = set(_WORD.findall(
            re.sub(r"::\w+", " ", re.sub(_LITERAL, " ", kind.expression))))
        found[name] = tuple(other for other in types if other != name and other in words)
    return found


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
    """Every column that can hold words. ``body`` is first when the table has one.

    A column is not a copy only when its type holds no words, or the database
    itself limits it to a closed set: an enum, a CHECK of literals, or a CHECK
    that limits a reference to a form such as ``secret://``. A name and a
    foreign key do not.
    """
    types = _types(run, table, columns)
    definitions = _checks(run, table)
    closed = _closed_columns([*definitions, *_domain_checks(run, table)])
    text_names = {
        name for name, _udt in columns
        if types[name].base in _WORDS and not types[name].array
    }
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
        name for name, _udt in columns
        if types[name].holds_words and name not in _NOT_COPY
        and name not in closed and name not in forms
    ]
    # A generated column computed only from what holds no words is not a copy.
    sources = _sources(types)
    worded = {name for name, _udt in columns if types[name].holds_words} - closed - forms
    names = [name for name in names if name not in sources or worded & set(sources[name])]
    if "body" in names:
        names.remove("body")
        names.insert(0, "body")
    return tuple(names)


def content_tables(
    run: Callable[[str], str], module: ModuleInfo, tables: Sequence[str] | None = None,
) -> list[tuple[str, tuple[str, ...]]]:
    """``(table, content columns)`` pairs. Empty when the module stores no copy.

    *tables* are the relations the migrations actually created. Without it,
    the tables parsed from the migration text are used. See the module's
    docstring for what a copy is.
    """
    names = (
        [name for name in sorted(table_bodies(module_sql(module.path))) if name.isidentifier()]
        if tables is None
        else [name for name in tables if name.isidentifier()]
    )
    found: list[tuple[str, tuple[str, ...]]] = []
    for name in names:
        # A quoted column that holds words is listed too: the proof names it.
        columns = _content_columns(run, name, _columns(run, name))
        if columns:
            found.append((name, columns))
    return found


def _sql(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _read(
    run: Callable[[str], str], table: str, column: str, row_id: str, kind: _Type,
) -> str | None:
    """The value as text, or None when the row is gone. NULL is ``''``."""
    found = _values(run, table, column, f"id = {_sql(row_id)}", kind)
    return found[0] if found else None


def _values(
    run: Callable[[str], str], table: str, column: str, where: str, kind: _Type,
) -> list[str]:
    """The value of each row *where* selects, as text. NULL is ``''``.

    One line per row: a backslash and a line break are escaped, so words on two
    lines are not taken for a row that is not there.
    """
    shown = column if kind.base in _WORDS and not kind.array else f"{column}::text"
    encoded = (
        f"replace(replace(replace(coalesce({shown}, ''), chr(92), chr(92) || chr(92)), "
        "chr(13), chr(92) || 'r'), chr(10), chr(92) || 'n')"
    )
    found = []
    for line in run(f"select '|' || {encoded} || '|' from {table} where {where};").split("\n"):
        line = line.strip()
        if line.startswith("|") and line.endswith("|") and len(line) >= 2:
            found.append(re.sub(
                r"\\(.)", lambda m: {"r": "\r", "n": "\n"}.get(m[1], m[1]), line[1:-1]))
    return found


def _copies(
    run: Callable[[str], str], table: str, column: str, kind: _Type, row_id: str,
    owned: Mapping[str, str],
) -> list[str]:
    """What a new row left behind: under its id, or under any id with its external id.

    *owned* is that tenant, account and external id. A trigger can store the
    row under an id of its own.
    """
    same = " and ".join(
        f"{name} = {_sql(value)}" for name, value in owned.items())
    return _values(run, table, column, f"id = {_sql(row_id)} or ({same})", kind)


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


#: Types :func:`_typed_token` writes as something other than words.
_NOT_WORDS = frozenset({"uuid", "int2", "int4", "int8", "date", "timestamptz", "timestamp", "bool"})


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


class _Narrow(Exception):
    """A column too narrow to hold one more distinct value."""


class Unanswered(Exception):
    """The database did not say whether a statement ran. Not a refusal."""


class _Refused(Exception):
    """A row the proof wrote was refused, and not by a trigger's own RAISE.

    A constraint says nothing about the module: it is no fault of it and no
    proof that it keeps deleted words out.
    """

    def __init__(self, code: str, said: str) -> None:
        super().__init__(f"{code}: {said}")
        self.code = code


def _inserting(write: Callable[[], None]) -> None:
    """Run one insert of the proof. Only a trigger's RAISE is left as a refusal.

    The report is PostgreSQL's verbose one: SQLSTATE before the message, and
    the server function that raised it, neither of them translated. Class 23
    is a constraint's, even from a trigger. A runner that reports no SQLSTATE
    is taken at its word.
    """
    try:
        write()
    except RuntimeError as exc:
        text = str(exc)
        found = re.search(r"ERROR:\s+([0-9A-Z]{5}):\s*([^\n]*)", text)
        if found and (found[1].startswith("23") or "exec_stmt_raise" not in text):
            raise _Refused(found[1], found[2].strip()) from exc
        raise


def _made_id(ids: Iterator[int], tag: str, width: int | None) -> str:
    """A new value, distinct within *width* however the column cuts it.

    A number of this proof comes first, ended by ``-``, so two never meet.
    """
    number, digits = next(ids), ""
    while number:
        number, digit = divmod(number, 36)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + digits
    if width is not None and len(digits) > width:
        raise _Narrow
    return f"{digits}-{tag}-{uuid.uuid4().hex}"[:width]


#: Where a counted value starts when the column holds none yet.
_COUNTED = {
    "int2": "coalesce(max({0}), 0) + {1}",
    "int4": "coalesce(max({0}), 0) + {1}",
    "int8": "coalesce(max({0}), 0) + {1}",
    "date": "coalesce(max({0}), date '2000-01-01') + {1}",
    "timestamp": "coalesce(max({0}), timestamp '2000-01-01') + {1} * interval '1 second'",
    "timestamptz": "coalesce(max({0}), timestamptz '2000-01-01') + {1} * interval '1 second'",
}


def _past(run: Callable[[str], str], table: str, column: str, udt: str, number: int) -> str:
    """A number, date or time past every one the column holds."""
    value = f"({_COUNTED[udt].format(column, number)})::{udt}"
    try:
        out = run(f"select '|' || {value}::text || '|' from {table};")
    except RuntimeError as exc:
        raise _Narrow from exc  # past the end of the type
    return out.strip().strip("|")


def _fresh_unique(
    run: Callable[[str], str], table: str, reserved: Mapping[str, str], ids: Iterator[int],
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
        width = _types(run, table)[name].length
        udt = types.get(name, "text")
        if udt in _COUNTED:
            found[name] = _past(run, table, name, udt, next(ids))
        elif udt in _NOT_WORDS:
            found[name] = _typed_token(udt)[:width]
        else:
            found[name] = _made_id(ids, "u", width)
    return found


def _insert_copy(
    run: Callable[[str], str], table: str, source_id: str, overrides: dict[str, str],
    ids: Iterator[int],
) -> None:
    """Insert a copy. Unique columns get a new value unless the caller set one."""
    full = {**_fresh_unique(run, table, overrides, ids), **overrides}
    _clone(run, table, source_id, full)


def _clone(
    run: Callable[[str], str], table: str, source_id: str, overrides: dict[str, str],
) -> None:
    types = _types(run, table)
    columns = [name for name, _udt in _columns(run, table) if not types[name].generated]
    exprs = [_sql(overrides[name]) if name in overrides else name for name in columns]
    run(
        f"insert into {table} ({', '.join(columns)}) "
        f"select {', '.join(exprs)} from {table} where id = {_sql(source_id)};"
    )


def _message(
    run: Callable[[str], str], tenant: str, account: str, external: str,
) -> None:
    """The stored message a copy is of: ``kazsocial_keep_copy`` takes no other."""
    run(
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
        "external_id, visibility, occurred_at, received_at) values "
        f"({_sql(str(uuid.uuid4()))}, {_sql(tenant)}, {_sql(account)}, 'check', 'check', "
        f"{_sql(external)}, 'public', now() - interval '1 hour', now()) "
        "on conflict (tenant_id, account_id, external_id) do nothing;"
    )


def _tombstone(
    run: Callable[[str], str], row_id: str, tenant: str, account: str, external: str,
    subject: str = "content", kind: str = "suspended",
) -> None:
    run(
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"({_sql(row_id)}, {_sql(tenant)}, {_sql(account)}, {_sql(external)}, {_sql(subject)}, "
        f"{_sql(kind)}, now() - interval '1 minute');"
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
    unproved: list[str] | None = None,
) -> list[str]:
    """English problems. Empty when every copy is cleared, scoped, and not restored.

    *rows* are the values the module declares in ``fixtures.ROWS``. They supply
    the probe of a column they name. They never exempt a column from the proof.
    A table that could not be proved, for a column too narrow or a statement the
    database gave no answer to (:class:`Unanswered`), is named in *unproved*.
    Without that list it is returned as a problem.
    """
    ids = itertools.count(1)
    values = rows or {}
    try:
        tables = content_tables(run, module, tables)
    except Unanswered:
        said = (
            f"It was not proved that {module.id} clears its copies: the database gave no "
            "answer while its tables were read. "
            f"لم يثبت أن {module.id} يمسح نسخه: لم تُجب قاعدة البيانات أثناء قراءة جداوله."
        )
        if unproved is None:
            return [said]
        unproved.append(said)
        return []
    if not tables:
        return []
    for table, columns in tables:
        for column in _unplain(columns):
            return [plain_problem(table, column)]
        try:
            item = _prove_table(run, module, table, columns, tenant, account, values, ids)
        except _Narrow:
            said = (
                f"It was not proved that {table} is cleared: a column of it is too "
                "narrow to hold the distinct ids the proof writes. "
                f"لم يثبت أن {table} يُمسح: أحد أعمدته أضيق من أن يحمل المعرفات "
                "المتمايزة التي يكتبها الإثبات."
            )
        except _Refused as exc:
            said = (
                f"It was not proved that {table} is cleared: the database refused a row the "
                f"proof itself wrote ({exc}). That is neither a fault of the module nor proof "
                "of protection: only a trigger's RAISE, outside class 23, counts. If the "
                "refused value is a word the check wrote, name one the column takes in "
                "fixtures.ROWS. "
                f"لم يثبت أن {table} يُمسح: رفضت قاعدة البيانات صفا كتبه الإثبات نفسه "
                f"({exc}). ليس هذا خطأ في الوحدة ولا دليلا على الحماية: لا يُحسب إلا RAISE "
                "من محفّز بغير الفئة 23. وإن كانت القيمة المرفوضة كلمة كتبها الفحص فسمِّ "
                "في fixtures.ROWS كلمة يقبلها العمود."
            )
        except Unanswered:
            said = (
                f"It was not proved that {table} is cleared: the database gave no answer "
                f"to a statement of the proof. لم يثبت أن {table} يُمسح: لم تُجب قاعدة "
                "البيانات عن إحدى جمل الإثبات."
            )
        else:
            if item:
                return [item]
            continue
        if unproved is None:
            return [said]
        unproved.append(said)
    return []


def _words(
    columns: tuple[str, ...], types: Mapping[str, _Type], declared: Mapping[str, object],
) -> tuple[dict[str, str], dict[str, str], dict[str, str]] | str:
    """The probe, control and other value of each copy, or the column with none.

    ``fixtures.ROWS`` supplies the probe of any column it names, unless its
    value holds nothing. A column of a type the proof cannot write has only
    that value. A generated column has none: it is never written.
    """
    probe: dict[str, str] = {}
    control: dict[str, str] = {}
    other: dict[str, str] = {}
    for column in columns:
        kind = types[column]
        if kind.generated:
            continue
        made = [_value(kind, word) for word in _PROBES]
        given = declared.get(column)
        if isinstance(given, str) and given not in _cleared(kind):
            probe[column] = given
            # A second word, where the column takes one: a unique column does
            # not take the same value in two rows.
            control[column] = made[1] if made[1] is not None else given
            other[column] = made[2] if made[2] is not None else given
        elif made[0] is None:
            return column
        else:
            probe[column], control[column], other[column] = made  # type: ignore[assignment]
    return probe, control, other


def _stored(
    run: Callable[[str], str], table: str, columns: tuple[str, ...], row_id: str,
    types: Mapping[str, _Type],
) -> dict[str, str | None]:
    return {column: _read(run, table, column, row_id, types[column]) for column in columns}


def _kept(
    run: Callable[[str], str], table: str, columns: tuple[str, ...], row_id: str,
    types: Mapping[str, _Type], words: Mapping[str, str | None],
) -> bool:
    return _stored(run, table, columns, row_id, types) == dict(words)


def _unwritten(
    module: ModuleInfo, table: str, columns: Sequence[str], types: Mapping[str, _Type],
) -> str:
    """The probe could not be written: name the column, its type and what to supply."""
    where = ", ".join(f"{table}.{column}" for column in columns)
    kinds = ", ".join(
        types[column].base + ("[]" if types[column].array else "") for column in columns)
    return note(
        "could_not_be_written_before",
        f"{module.id}: the probe text could not be written before the deletion in {where} "
        f"({kinds}). Give fixtures.ROWS[{table!r}] a value each column accepts.",
        detail=where,
    )


def _takes(
    run: Callable[[str], str], table: str, row_id: str, column: str, word: str, kind: _Type,
) -> bool:
    """Whether the column accepts *word* and keeps it."""
    if not _assign(run, table, row_id, [f"{column} = {_sql(word)}"]):
        return False
    return not _holds({column: kind}, {column: _read(run, table, column, row_id, kind)},
                      {column: word})


def _left_empty(
    module: ModuleInfo, table: str, column: str, sources: Mapping[str, tuple[str, ...]],
) -> str:
    """A generated column the probe did not fill: the value belongs to its sources."""
    named = ", ".join(sources.get(column, ())) or "its sources"
    return note(
        "could_not_be_written_before",
        f"{module.id}: {table}.{column} is generated and stayed empty after the probe. "
        f"Give fixtures.ROWS[{table!r}] a value for {named} that fills it; "
        "a generated column takes none itself",
        detail=f"{table}.{column}",
    )


def _write_probe(
    run: Callable[[str], str], table: str, row_id: str, probe: Mapping[str, str],
    extra: Sequence[str] = (),
) -> bool:
    assignment = [f"{column} = {_sql(word)}" for column, word in probe.items()]
    assignment.extend(extra)
    return not assignment or _assign(run, table, row_id, assignment)


def _holds(
    types: Mapping[str, _Type], found: Mapping[str, str | None],
    probe: Mapping[str, str],
) -> list[str]:
    """Columns that do not hold the probe after it was written.

    A plain word column holds it as written. Another type holds the form the
    database gives it, which only has to be something.
    """
    wrong = []
    for column, value in found.items():
        kind = types[column]
        if value is None or value in _cleared(kind):
            wrong.append(column)
        elif kind.base in _WORDS and not kind.array and column in probe and value != probe[column]:
            wrong.append(column)
    return wrong


def _prove_table(
    run: Callable[[str], str],
    module: ModuleInfo,
    table: str,
    columns: tuple[str, ...],
    tenant: str,
    account: str,
    rows: Mapping[str, Mapping[str, object]], ids: Iterator[int],
) -> str:
    names = {name for name, _udt in _columns(run, table)}
    types = _types(run, table)
    target_id = _one_id(run, table, tenant)
    if not target_id:
        return note("found_no_row", f"{module.id}: the deletion proof found no row")
    # A made-up id is cut to the length the column declares.
    width = types["external_id"].length if "external_id" in names else None
    external = _made_id(ids, "obj", width)
    control_external = _made_id(ids, "ctl", width)
    control_id = str(uuid.uuid4())
    words = _words(columns, types, rows.get(table, {}))
    if isinstance(words, str):
        return _unwritten(module, table, (words,), types)
    probe, control, other_word = words
    extra = [f"external_id = {_sql(external)}"] if "external_id" in names else []
    for made in (external, control_external):
        _message(run, tenant, account, made)
    if extra and not _assign(run, table, target_id, extra):
        return note(
            "external_id_refused",
            f"{module.id}: the check's made-up id could not be written in {table}.external_id. "
            "external_id must be text that takes any id the network sends",
            detail=f"{table}.external_id",
        )
    for column, word in control.items():
        kind = types[column]
        if word != probe[column] and column in rows.get(table, {}) \
                and not _takes(run, table, target_id, column, word, kind):
            control[column] = probe[column]
    written = _write_probe(run, table, target_id, probe, extra)
    target = _stored(run, table, columns, target_id, types)
    wrong = _holds(types, target, probe)
    if not written or wrong:
        if not written:
            wrong = [
                column for column, word in probe.items()
                if not _write_probe(run, table, target_id, {column: word})
            ]
        empty = [column for column in wrong if types[column].generated]
        if written and empty == wrong:
            return _left_empty(module, table, empty[0], _sources(types))
        wrong = [column for column in wrong if not types[column].generated]
        return _unwritten(module, table, wrong or list(probe) or columns, types)
    overrides = {"id": control_id, **control}
    if "external_id" in names:
        overrides["external_id"] = control_external
    try:
        _inserting(lambda: _insert_copy(run, table, target_id, overrides, ids))
    except _Refused as exc:
        unique = _unique_columns(run, table)
        same = [column for column in probe if column in unique and control[column] == probe[column]]
        if not same:
            raise
        where = ", ".join(f"{table}.{column}" for column in same)
        raise _Refused(exc.code, f"{exc}; {where} is unique and holds the fixtures.ROWS value "
                       "in both rows") from exc
    except RuntimeError:
        unique = _unique_columns(run, table)
        same = [column for column in probe if column in unique and control[column] == probe[column]]
        if same:
            where = ", ".join(f"{table}.{column}" for column in same)
            return note(
                "could_not_be_written_before",
                f"{module.id}: a second row could not be written beside the first: {where} is "
                "unique and accepts only the fixtures.ROWS value, not the check's own word",
                detail=where,
            )
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    beside = _stored(run, table, columns, control_id, types)
    for column in _holds(types, beside, control):
        # The insert did not keep it: the comparison below must fail. A generated
        # column was not written, and stays as the database computed it.
        if column in control:
            beside[column] = control[column]
    tombstone_id = str(uuid.uuid4())
    subject = external if "external_id" in names else control_external
    _tombstone(run, tombstone_id, tenant, account, subject)
    withheld = (
        "update conv_network_deletions "
        f"set kind = 'withheld' where id = {_sql(tombstone_id)};"
    )

    def read(column: str, row_id: str) -> str | None:
        return _read(run, table, column, row_id, types[column])

    def not_cleared(column: str, how: str) -> str:
        return note(
            "did_not_clear_the_copy",
            f"{module.id}: {how} did not clear the copy in {table}.{column} "
            "when the content is deleted or the person is erased",
        )

    for column in columns:
        if read(column, target_id) not in _cleared(types[column]):
            return not_cleared(column, "an inserted tombstone")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    # Kind alone, with another account holding the same external id.
    other_id = str(uuid.uuid4())
    other_account = str(uuid.uuid4())
    run(
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) "
        f"select {_sql(other_account)}, tenant_id, workspace_id, network, "
        f"{_sql('other-' + other_account)}, 'other', now() from conv_accounts "
        f"where id = {_sql(account)};"
    )
    _message(run, tenant, other_account, subject)
    other = {"id": other_id, "account_id": other_account, **probe}
    if "external_id" in names:
        other["external_id"] = subject
    try:
        _inserting(lambda: _insert_copy(run, table, target_id, other, ids))
    except RuntimeError:
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    run(withheld)
    for column in columns:
        value = read(column, other_id)
        if value is not None and value in _cleared(types[column]):
            return note("cleared_another_account",
                    f"{module.id}: a kind-only deletion cleared another account")
    # A person tombstone names the same external id. It must not clear a
    # content row, and an insert while it is active must be refused or clear.
    person_id = str(uuid.uuid4())
    _tombstone(run, person_id, tenant, account, control_external, subject="person")
    run(f"update conv_network_deletions set kind = 'deleted' where id = {_sql(person_id)};")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("cleared_a_content_row",
                    f"{module.id}: a person deletion cleared a content row")
    for column in probe:
        kind = types[column]
        accepted = _assign(run, table, target_id, [f"{column} = {_sql(probe[column])}"])
        if read(column, target_id) not in _cleared(kind):
            # Text landed on an active tombstone. A kind-only update must still
            # clear it. The old body returns early when the previous lift is null.
            run(withheld)
            if read(column, target_id) not in _cleared(kind):
                return not_cleared(column, "a kind-only deletion")
            return note(
                "accepted_text",
                f"{module.id}: an active tombstone accepted text in {table}.{column}",
            )
        if not accepted and _assign(
            run, table, target_id, [f"{column} = {_sql(other_word[column])}"],
        ):
            # The write was refused. A constraint that refuses the probe word
            # is not the tombstone: another word would land.
            _assign(run, table, target_id, [f"{column} = {_sql(_blank(kind))}"])
            return note(
                "not_the_deletion",
                f"{module.id}: a constraint, not the deletion, refused text in {table}.{column}",
            )
    if "external_id" in names:
        rehearsal, rehearsed = str(uuid.uuid4()), _made_id(ids, "reh", width)
        _message(run, tenant, account, rehearsed)
        try:
            _inserting(lambda: _insert_copy(run, table, control_id, {
                "id": rehearsal,
                "external_id": rehearsed,
                **probe,
            }, ids))
        except RuntimeError:
            return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
        # The rehearsal row holds the probe. Left there, a unique column would
        # refuse the next insert, and the last write, instead of the deletion.
        if set(probe) & _unique_columns(run, table):
            try:
                run(f"delete from {table} where id = {_sql(rehearsal)};")
            except RuntimeError:
                pass  # The module keeps its rows. The proof goes on beside this one.
        inserted = str(uuid.uuid4())
        # A second copy of a deleted id, beside the first: a trigger refuses it
        # or clears it. The module's own key on external_id keeps it out too,
        # which proves nothing; the insert under a new id, below, is the proof.
        stored = False
        try:
            _inserting(lambda: _insert_copy(run, table, control_id, {
                "id": inserted, "external_id": external, **probe,
            }, ids))
            stored = True
        except _Refused as exc:
            if not (exc.code == "23505" and "external_id" in _unique_columns(run, table)):
                raise
        except RuntimeError:
            # The same shape succeeded before the tombstone. This refusal is the deletion.
            pass
        if stored:
            owned = _owned(types, tenant, account, external)
            for column in columns:
                kind = types[column]
                left = _copies(run, table, column, kind, inserted, owned)
                if any(value not in _cleared(kind) for value in left):
                    return note(
                        "accepted_text",
                        f"{module.id}: a tombstone accepted an insert with text in {table}.{column}",
                    )
    run(f"update conv_network_deletions set lifted_at = now() where id = {_sql(tombstone_id)};")
    for column in columns:
        if read(column, target_id) not in _cleared(types[column]):
            return note("wrote_the_copy_back", f"{module.id}: a lift wrote the copy back")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    # The tombstone keeps its external id. A kind change that drops the lift
    # must clear text written while it was lifted. An insert-only trigger does not.
    if not _write_probe(run, table, target_id, probe) or _holds(
        types, _stored(run, table, columns, target_id, types), probe
    ):
        return note("did_not_clear_the_copy",
                    f"{module.id}: a kind-only deletion did not clear the copy")
    run(
        "update conv_network_deletions "
        f"set kind = 'withheld', lifted_at = null where id = {_sql(tombstone_id)};"
    )
    for column in columns:
        if read(column, target_id) not in _cleared(types[column]):
            return not_cleared(column, "a kind-only deletion")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")

    # The runtime writes 'deleted', as a new tombstone and as a change of kind.
    # The change of kind alone, on a row that holds words: they are written
    # while the tombstone is lifted. The database drops the lift itself, so a
    # trigger that does not listen for kind does not run.
    run(f"update conv_network_deletions set lifted_at = now() where id = {_sql(tombstone_id)};")
    if not _write_probe(run, table, target_id, probe) or _holds(
        types, _stored(run, table, columns, target_id, types), probe
    ):
        return note("did_not_clear_the_copy",
                    f"{module.id}: a kind-only deletion did not clear the copy")
    other_words = _stored(run, table, columns, other_id, types)
    run(f"update conv_network_deletions set kind = 'deleted' where id = {_sql(tombstone_id)};")
    for column in columns:
        if read(column, target_id) not in _cleared(types[column]):
            return not_cleared(column, "a kind-only change to 'deleted'")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    if not _kept(run, table, columns, other_id, types, other_words):
        return note("cleared_another_account",
                    f"{module.id}: a kind-only deletion cleared another account")

    # A new 'deleted' tombstone, on a new row that holds words.
    if "external_id" not in names:
        return ""
    fresh, fresh_id = _made_id(ids, "del", width), str(uuid.uuid4())
    _message(run, tenant, account, fresh)
    try:
        _inserting(lambda: _insert_copy(
            run, table, control_id, {"id": fresh_id, "external_id": fresh, **probe}, ids))
    except RuntimeError:
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    held = _stored(run, table, columns, fresh_id, types)
    if _holds(types, held, probe):
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    _tombstone(run, str(uuid.uuid4()), tenant, account, fresh, subject="person", kind="deleted")
    if not _kept(run, table, columns, fresh_id, types, held):
        return note("cleared_a_content_row",
                    f"{module.id}: a person deletion cleared a content row")
    _tombstone(run, str(uuid.uuid4()), tenant, account, fresh, kind="deleted")
    for column in columns:
        if read(column, fresh_id) not in _cleared(types[column]):
            return not_cleared(column, "an inserted 'deleted' tombstone")
    if not _kept(run, table, columns, control_id, types, beside):
        return note("other_than_the_deleted",
                    f"{module.id}: a deletion cleared a row other than the deleted one")
    for column in probe:
        _assign(run, table, fresh_id, [f"{column} = {_sql(probe[column])}"])
        if read(column, fresh_id) not in _cleared(types[column]):
            return note(
                "accepted_text",
                f"{module.id}: an active tombstone accepted text in {table}.{column}",
            )
    return _first_insert(run, module, table, columns, tenant, account, control_id,
                         probe, other_word, types, width, ids)


def _owned(
    types: Mapping[str, _Type], tenant: str, account: str, external: str,
) -> dict[str, str]:
    """The columns that say whose a row is and what it copies, as far as the table has them."""
    said = {"tenant_id": tenant, "account_id": account, "external_id": external}
    return {name: value for name, value in said.items() if name in types}


def _first_insert(
    run: Callable[[str], str], module: ModuleInfo, table: str, columns: tuple[str, ...],
    tenant: str, account: str, source_id: str, probe: Mapping[str, str],
    other_word: Mapping[str, str], types: Mapping[str, _Type], width: int | None,
    ids: Iterator[int],
) -> str:
    """An id deleted before its first copy: the insert is refused or stores no words.

    The same insert runs first under no tombstone, so that a refusal by a
    constraint is not taken for the deletion. ``deleted`` is the kind the
    runtime writes.
    """
    unique = _unique_columns(run, table)

    def shaped() -> tuple[str, str, dict[str, str]]:
        row_id, external = str(uuid.uuid4()), _made_id(ids, "new", width)
        _message(run, tenant, account, external)
        row = {"id": row_id, "external_id": external, **probe}
        return row_id, external, {**_fresh_unique(run, table, row, ids), **row}

    before_id, _external, row = shaped()
    try:
        _inserting(lambda: _clone(run, table, source_id, row))
    except RuntimeError:
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    before = [_read(run, table, column, before_id, types[column]) for column in probe]
    if any(value is None or value in _cleared(types[column])
           for column, value in zip(probe, before)):
        return note("could_not_be_written_before",
                    f"{module.id}: an insert failed before a tombstone")
    # Out of the way of a unique index on the words, so that it cannot refuse
    # the second insert and pass for the deletion.
    for column in probe:
        moved = _assign(run, table, before_id, [f"{column} = {_sql(other_word[column])}"])
        if not moved and column in unique:
            return note("could_not_be_written_before",
                        f"{module.id}: an insert failed before a tombstone")
    row_id, external, row = shaped()
    _tombstone(run, str(uuid.uuid4()), tenant, account, external, kind="deleted")
    try:
        _inserting(lambda: _clone(run, table, source_id, row))
    except RuntimeError:
        return ""  # The same insert went in without the tombstone.
    owned = _owned(types, tenant, account, external)
    for column in columns:
        # No row at all is a refusal too: a before-insert trigger that returns null.
        left = _copies(run, table, column, types[column], row_id, owned)
        if any(value not in _cleared(types[column]) for value in left):
            return note(
                "accepted_text",
                f"{module.id}: a 'deleted' tombstone accepted an insert with text in "
                f"{table}.{column}",
            )
    return ""
