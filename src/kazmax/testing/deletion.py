"""Prove a network deletion on the check database.

The proof stores a row, sets only ``kind`` while ``lifted_at`` is still null,
and requires the module's ``body`` to be cleared. A later lift must not write
the text back. Reading the trigger's column list is not this proof.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.sql import module_sql, table_bodies

_KIND = "00000000-0000-7000-8000-0000000000c5"
_LIFT = "00000000-0000-7000-8000-0000000000c6"


def body_tables(run: Callable[[str], str], module: ModuleInfo) -> list[str]:
    """Module tables that have a ``body`` column on the check database."""
    names = [name for name in sorted(table_bodies(module_sql(module.path))) if name.isidentifier()]
    if not names:
        return []
    listed = ", ".join("'" + name + "'" for name in names)
    query = (
        "select table_name from information_schema.columns "
        "where table_schema = 'public' and column_name = 'body' "
        f"and table_name in ({listed}) order by table_name;"
    )
    return [line.strip() for line in run(query).splitlines() if line.strip()]


def _bodies(run: Callable[[str], str], table: str, tenant: str) -> list[str]:
    query = (
        f"select length(body)::text || ':' || body from {table} "
        f"where tenant_id = '{tenant}';"
    )
    found: list[str] = []
    for line in run(query).splitlines():
        if ":" not in line:
            continue
        _length, body = line.split(":", 1)
        found.append(body)
    return found


def _columns(run: Callable[[str], str], table: str) -> set[str]:
    query = (
        "select column_name from information_schema.columns "
        f"where table_schema = 'public' and table_name = '{table}';"
    )
    return {line.strip() for line in run(query).splitlines() if line.strip()}


def _set_body(
    run: Callable[[str], str], tables: Sequence[str], tenant: str, text: str, external: str,
) -> None:
    """Put *text* back. Match *external* when the table stores one object that way."""
    for table in tables:
        if "external_id" in _columns(run, table):
            run(
                f"update {table} set body = '{text}', external_id = '{external}' "
                f"where tenant_id = '{tenant}';"
            )
        else:
            run(f"update {table} set body = '{text}' where tenant_id = '{tenant}';")


def _tombstone(run: Callable[[str], str], row_id: str, tenant: str, account: str, external: str) -> None:
    run(
        "insert into conv_network_deletions "
        "(id, tenant_id, account_id, external_id, subject, kind, network_at) values "
        f"('{row_id}', '{tenant}', '{account}', '{external}', 'content', "
        "'suspended', now() - interval '1 minute');"
    )


def prove_deletion(
    run: Callable[[str], str],
    module: ModuleInfo,
    tenant: str,
    account: str,
) -> list[str]:
    """English problems. Empty when a kind-only deletion clears and a lift does not write back."""
    tables = body_tables(run, module)
    if not tables:
        return [f"{module.id}: the module has no body column for the deletion proof"]
    _set_body(run, tables, tenant, "kept", "check-kind")
    _tombstone(run, _KIND, tenant, account, "check-kind")
    # The insert is itself a deletion, so the copy may already be empty.
    _set_body(run, tables, tenant, "kept", "check-kind")
    run(
        "update conv_network_deletions set kind = 'deleted' "
        f"where id = '{_KIND}';"
    )
    if any(body != "" for table in tables for body in _bodies(run, table, tenant)):
        return [f"{module.id}: a kind-only deletion did not clear the copy"]
    _set_body(run, tables, tenant, "stay", "check-lift")
    _tombstone(run, _LIFT, tenant, account, "check-lift")
    _set_body(run, tables, tenant, "stay", "check-lift")
    run(f"update conv_network_deletions set lifted_at = now() where id = '{_LIFT}';")
    if any(body != "stay" for table in tables for body in _bodies(run, table, tenant)):
        return [f"{module.id}: a lift wrote the copy back"]
    return []
