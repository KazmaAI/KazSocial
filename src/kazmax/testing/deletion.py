"""Prove a network deletion on the check database.

The proof stores two rows. A tombstone for one of them must clear every text
copy on that row and leave the other row alone. The same text is written
before the tombstone, so a constraint that rejects one word is not protection.
The insert must clear by itself. A later kind change must clear a row the
insert did not touch. Writing the text back while the tombstone is active
must be refused. A lift must not write it back. Tombstone ids are new on
every run.

A module that stores no text copy has nothing to prove. The proof does not
require a column named ``body``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection, Mapping, Sequence

from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.sql import module_sql, table_bodies

_TEXT = frozenset({"text", "varchar"})
_NOT_COPY = frozenset({"external_id", "id"})
_PROBE = "back"
_CONTROL = "front"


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


def _content_columns(
    columns: list[tuple[str, str]], not_content: Collection[str] = (),
) -> tuple[str, ...]:
    """Every text copy. ``body`` is first when the table has one."""
    names = [
        name for name, udt in columns
        if udt in _TEXT and name not in _NOT_COPY and not name.endswith("_ref")
        and name not in not_content
    ]
    if "body" in names:
        names.remove("body")
        names.insert(0, "body")
    return tuple(names)


def content_tables(
    run: Callable[[str], str], module: ModuleInfo, tables: Sequence[str] | None = None,
    not_content: Mapping[str, Collection[str]] | None = None,
) -> list[tuple[str, tuple[str, ...]]]:
    """``(table, text columns)`` pairs. Empty when the module stores no copy.

    *tables* are the relations the migrations actually created. Without it,
    the tables parsed from the migration text are used. *not_content* names,
    per table, the text columns the module declares are not content copies.
    """
    names = (
        [name for name in sorted(table_bodies(module_sql(module.path))) if name.isidentifier()]
        if tables is None
        else [name for name in tables if name.isidentifier()]
    )
    found: list[tuple[str, tuple[str, ...]]] = []
    skipped = not_content or {}
    for name in names:
        columns = _content_columns(_columns(run, name), skipped.get(name, ()))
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
    not_content: Mapping[str, Collection[str]] | None = None,
) -> list[str]:
    """English problems. Empty when every copy is cleared, scoped, and not restored."""
    tables = content_tables(run, module, tables, not_content)
    if not tables:
        return []
    for table, columns in tables:
        item = _prove_table(run, module, table, columns, tenant, account)
        if item:
            return [item]
    return []


def _kept(run: Callable[[str], str], table: str, columns: tuple[str, ...], row_id: str, value: str) -> bool:
    return all(_read(run, table, column, row_id) == value for column in columns)


def _prove_table(
    run: Callable[[str], str],
    module: ModuleInfo,
    table: str,
    columns: tuple[str, ...],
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
    probe = [f"{column} = {_sql(_PROBE)}" for column in columns]
    if "external_id" in names:
        probe.append(f"external_id = {_sql(external)}")
    if not _assign(run, table, target_id, probe) or not _kept(run, table, columns, target_id, _PROBE):
        return f"{module.id}: the probe text could not be written before the deletion"
    overrides = {"id": control_id, **{column: "control" for column in columns}}
    if "external_id" in names:
        overrides["external_id"] = control_external
    _clone(run, table, target_id, overrides)
    tombstone_id = str(uuid.uuid4())
    subject = external if "external_id" in names else control_external
    _tombstone(run, tombstone_id, tenant, account, subject)
    for column in columns:
        if _read(run, table, column, target_id) != "":
            return f"{module.id}: an inserted tombstone did not clear the copy in {column}"
    if not _kept(run, table, columns, control_id, "control"):
        return f"{module.id}: a deletion cleared a row other than the deleted one"
    # A person tombstone names the same external id. It must not clear a
    # content row, and an insert while it is active must be refused or clear.
    _tombstone(run, str(uuid.uuid4()), tenant, account, control_external, subject="person")
    if not _kept(run, table, columns, control_id, "control"):
        return f"{module.id}: a person deletion cleared a content row"
    for column in columns:
        accepted = _assign(run, table, target_id, [f"{column} = {_sql(_PROBE)}"])
        if _read(run, table, column, target_id) == _PROBE:
            # Text landed on an active tombstone. A kind-only update must still
            # clear it. The old body returns early when the previous lift is null.
            run(
                "update conv_network_deletions "
                f"set kind = 'withheld' where id = {_sql(tombstone_id)};"
            )
            if _read(run, table, column, target_id) == _PROBE:
                return f"{module.id}: a kind-only deletion did not clear the copy in {column}"
            return f"{module.id}: an active tombstone accepted text in {column}"
        if not accepted and _assign(run, table, target_id, [f"{column} = {_sql(_CONTROL)}"]):
            # The write was refused. A constraint that refuses the probe word
            # is not the tombstone: another word would land.
            _assign(run, table, target_id, [f"{column} = ''"])
            return f"{module.id}: a constraint, not the deletion, refused text in {column}"
    if "external_id" in names:
        inserted = str(uuid.uuid4())
        try:
            _clone(run, table, control_id, {"id": inserted, "external_id": external})
        except RuntimeError:
            pass
        else:
            for column in columns:
                if _read(run, table, column, inserted) not in ("",):
                    return f"{module.id}: a tombstone accepted an insert with text in {column}"
    run(f"update conv_network_deletions set lifted_at = now() where id = {_sql(tombstone_id)};")
    for column in columns:
        if _read(run, table, column, target_id) not in ("",):
            return f"{module.id}: a lift wrote the copy back"
    if not _kept(run, table, columns, control_id, "control"):
        return f"{module.id}: a deletion cleared a row other than the deleted one"
    # The tombstone keeps its external id. A kind change that drops the lift
    # must clear text written while it was lifted. An insert-only trigger does not.
    restored = [f"{column} = {_sql(_PROBE)}" for column in columns]
    if not _assign(run, table, target_id, restored) or not _kept(run, table, columns, target_id, _PROBE):
        return f"{module.id}: a kind-only deletion did not clear the copy"
    run(
        "update conv_network_deletions "
        f"set kind = 'withheld', lifted_at = null where id = {_sql(tombstone_id)};"
    )
    for column in columns:
        if _read(run, table, column, target_id) != "":
            return f"{module.id}: a kind-only deletion did not clear the copy in {column}"
    if not _kept(run, table, columns, control_id, "control"):
        return f"{module.id}: a deletion cleared a row other than the deleted one"
    return ""
