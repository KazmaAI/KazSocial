"""Prove a network deletion on the check database.

The proof stores two rows. A tombstone for one of them must clear that row's
text and leave the other row alone. Writing text back onto the cleared row,
while the tombstone is still active, must be refused. A later lift must not
write the text back. Tombstone ids are new on every run. Reading the
trigger's column list is not this proof.

A module that stores no text copy has nothing to prove. The proof does not
require a column named ``body``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.sql import module_sql, table_bodies

_TEXT = frozenset({"text", "varchar"})
_NOT_COPY = frozenset({"external_id", "id"})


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


def _content_column(columns: list[tuple[str, str]]) -> str:
    """The text copy, preferring ``body``. Empty when the table stores none."""
    names = [
        name for name, udt in columns
        if udt in _TEXT and name not in _NOT_COPY and not name.endswith("_ref")
    ]
    if "body" in names:
        return "body"
    return names[0] if names else ""


def content_tables(run: Callable[[str], str], module: ModuleInfo) -> list[tuple[str, str]]:
    """``(table, text column)`` pairs. Empty when the module stores no copy."""
    names = [name for name in sorted(table_bodies(module_sql(module.path))) if name.isidentifier()]
    found: list[tuple[str, str]] = []
    for name in names:
        column = _content_column(_columns(run, name))
        if column:
            found.append((name, column))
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
) -> None:
    run(
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"({_sql(row_id)}, {_sql(tenant)}, {_sql(account)}, {_sql(external)}, 'content', "
        "'suspended', now() - interval '1 minute');"
    )


def _write_back(run: Callable[[str], str], table: str, column: str, row_id: str) -> bool:
    """Whether the update stayed. A refusal leaves the copy empty and returns False."""
    statement = f"update {table} set {column} = 'back' where id = {_sql(row_id)};"
    try:
        run(statement)
    except RuntimeError as exc:
        text = str(exc)
        if "does not exist" in text or "syntax error" in text:
            raise
        return False
    return _read(run, table, column, row_id) == "back"


def prove_deletion(
    run: Callable[[str], str],
    module: ModuleInfo,
    tenant: str,
    account: str,
) -> list[str]:
    """English problems. Empty when the copy is cleared, scoped, and not restored."""
    tables = content_tables(run, module)
    if not tables:
        return []
    problems: list[str] = []
    for table, column in tables:
        item = _prove_table(run, module, table, column, tenant, account)
        if item:
            return [item]
    return problems


def _prove_table(
    run: Callable[[str], str],
    module: ModuleInfo,
    table: str,
    column: str,
    tenant: str,
    account: str,
) -> str:
    names = {name for name, _udt in _columns(run, table)}
    target_id = _one_id(run, table, tenant)
    if not target_id:
        return f"{module.id}: the deletion proof found no row"
    external = "obj-" + uuid.uuid4().hex
    control_external = "ctl-" + uuid.uuid4().hex
    control_id = str(uuid.uuid4())
    assignments = [f"{column} = 'kept'"]
    if "external_id" in names:
        assignments.append(f"external_id = {_sql(external)}")
    run(f"update {table} set {', '.join(assignments)} where id = {_sql(target_id)};")
    overrides = {"id": control_id, column: "control"}
    if "external_id" in names:
        overrides["external_id"] = control_external
    _clone(run, table, target_id, overrides)
    tombstone_id = str(uuid.uuid4())
    _tombstone(run, tombstone_id, tenant, account, external if "external_id" in names else control_external)
    if _read(run, table, column, target_id) not in ("",):
        run(f"update conv_network_deletions set kind = 'withheld' where id = {_sql(tombstone_id)};")
        if _read(run, table, column, target_id) not in ("",):
            return f"{module.id}: a kind-only deletion did not clear the copy"
    if _read(run, table, column, control_id) != "control":
        return f"{module.id}: a deletion cleared a row other than the deleted one"
    if _write_back(run, table, column, target_id):
        run(f"update conv_network_deletions set kind = 'protected' where id = {_sql(tombstone_id)};")
        if _read(run, table, column, target_id) == "back":
            return f"{module.id}: a kind-only deletion did not clear the copy"
        return f"{module.id}: an active tombstone accepted text"
    run(f"update conv_network_deletions set lifted_at = now() where id = {_sql(tombstone_id)};")
    if _read(run, table, column, target_id) not in ("",):
        return f"{module.id}: a lift wrote the copy back"
    if _read(run, table, column, control_id) != "control":
        return f"{module.id}: a deletion cleared a row other than the deleted one"
    return ""
