"""The database schema, read from the migrations with no database: every documented table exists, every
tenant table carries tenant_id with row security enabled, forced and one tenant policy, and the rules of
the data model hold (append-only audit log, vectors, provenance, no secret columns, the table register).
"""

from __future__ import annotations

import re
from pathlib import Path

from kazsocial.db import registry
from kazsocial.modules.storage.services.migrations import checksum_problems, discover, schema_sql
from kazsocial.modules.privacy.ports import SENSITIVE_CATEGORIES, DataClass
from kazsocial.modules.jobs.ports import CalendarSystem
from kazsocial.modules.storage.ports import MigrationRecord, RouteKind

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "06-architecture.md").read_text(encoding="utf-8")
SQL = schema_sql()
GLOBAL = frozenset({"tenants", "users", "user_identities", "user_credentials", "user_sessions",
                    "schema_migrations", "conv_private_kinds", "setup_codes",
                    "profile_locks", "profile_module_requires", "profile_module_catalog",
                    "setting_bounds", "public_actions", "profile_rule_installs"})
POLICY = ("create policy {t}_tenant on {t} using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) "
          "with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);")
_TABLE = re.compile(r"^create table ([a-z_][a-z0-9_]*) \(", re.MULTILINE)
#: A column name that says it holds a secret (hashes, references and prefixes end otherwise).
SECRET_NAME = re.compile(r"(^|_)(password|passwd|secret|token|api_key|private_key|access_key|passphrase)$")


def bodies(sql: str) -> dict[str, str]:
    """Table name to the text between its parentheses."""
    out = {}
    for match in _TABLE.finditer(sql):
        depth, i = 1, match.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(sql[i], 0)
            i += 1
        out[match.group(1)] = sql[match.end(): i - 1]
    return out


def documented() -> set[str]:
    """Every table named in the data model: the global tables paragraph and the groups table."""
    section = DOC.split("## Data model", 1)[1].split("\n## ", 1)[0]
    names: set[str] = set()
    paragraph = section.split("**Global tables**", 1)[1].split("\n\n", 1)[0]
    names.update(n for n in re.findall(r"`([a-z_][a-z0-9_]*)`", paragraph) if n != "tenant_id")
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("| Group"):
            names.update(re.findall(r"`([a-z_][a-z0-9_]*)`", line.split("|")[2]))
    return names


def rls_problems(sql: str, global_tables: frozenset[str] = GLOBAL) -> list[str]:
    """Tenant tables without tenant_id, row security enabled and forced, the policy or a tenant index."""
    out = []
    for name, body in bodies(sql).items():
        if name in global_tables:
            if re.search(r"\btenant_id\b", body):
                out.append(f"{name}: a global table has tenant_id")
            continue
        if "tenant_id uuid not null references tenants (id)" not in body:
            out.append(f"{name}: no tenant_id")
        for line in (f"alter table {name} enable row level security;",
                     f"alter table {name} force row level security;", POLICY.format(t=name)):
            if line not in sql:
                out.append(f"{name}: missing '{line[:40]}...'")
        if not re.search(rf"create (unique )?index \w+ on {name} (using \w+ )?\(tenant_id[,)]", sql):
            out.append(f"{name}: no index starting with tenant_id")
    return out


#: Columns whose name looks like a secret but which hold none, each with its reason.
NOT_SECRETS = {
    "leases.fencing_token": "a counter that grows on every acquisition, not a credential",
}


def secret_columns(sql: str) -> list[str]:
    """Columns that would hold a secret in clear (hashes, references and prefixes are fine)."""
    out = []
    for name, body in bodies(sql).items():
        for line in body.splitlines():
            col = line.strip().split(" ", 1)[0]
            if f"{name}.{col}" in NOT_SECRETS:
                continue
            if SECRET_NAME.search(col):
                out.append(f"{name}.{col}")
    return out


def check_values(body: str, column: str) -> set[str]:
    match = re.search(rf"\b{column} text[^,]*?check \({column} in \(([^)]*)\)\)", body)
    assert match, column
    return set(re.findall(r"'([a-z_0-9]+)'", match.group(1)))


TABLES = bodies(SQL)


def test_every_documented_table_is_created() -> None:
    assert sorted(documented() - set(TABLES)) == []


def test_only_declared_additions_beyond_the_data_model() -> None:
    assert sorted(set(TABLES) - documented()) == sorted(registry.ADDED_TABLES)


def test_the_register_matches_the_migrations() -> None:
    assert set(registry.TABLES) == set(TABLES)
    assert registry.global_tables() == GLOBAL
    assert registry.tenant_tables() == set(TABLES) - GLOBAL


def test_every_tenant_table_has_row_security() -> None:
    assert rls_problems(SQL) == []


def test_every_table_has_id_and_timestamps() -> None:
    for name, body in TABLES.items():
        assert "id uuid primary key" in body, name
        assert "created_at timestamptz not null default now()" in body, name
        assert "updated_at timestamptz not null default now()" in body, name


def test_tenant_routes_maps_a_key_to_one_organisation_under_row_security() -> None:
    body = TABLES["tenant_routes"]
    columns = {line.strip().split(" ", 1)[0] for line in body.splitlines() if line.strip()}
    assert columns == {"id", "kind", "key", "tenant_id", "created_at", "updated_at", "unique"}
    assert "unique (kind, key)" in body
    # The check in force: a later migration may replace the one the table was made with.
    later = re.findall(
        r"alter table tenant_routes add constraint tenant_routes_kind_check"
        r" check \(kind in \(([^)]*)\)\)", SQL)
    in_force = (
        set(re.findall(r"'([a-z_0-9]+)'", later[-1])) if later else check_values(body, "kind"))
    assert in_force == {k.value for k in RouteKind}
    assert "alter table tenant_routes enable row level security;" in SQL
    assert "alter table tenant_routes force row level security;" in SQL
    assert POLICY.format(t="tenant_routes") in SQL
    assert not any(re.search(r"\btenant_id\b", TABLES[name]) for name in GLOBAL)


def test_tenant_references_stay_inside_the_tenant() -> None:
    """Every tenant key starts with tenant_id and points at id.

    A key may name more columns of that same row, in the same order on both
    sides. ``x_account_details`` does this for ``network``.
    """
    refs = re.findall(r"foreign key \(([a-z_, ]+)\) references (\w+) \(([a-z_, ]+)\)", SQL)
    assert refs
    for cols, _table, target in refs:
        source = [part.strip() for part in cols.split(",")]
        dest = [part.strip() for part in target.split(",")]
        assert source[0] == "tenant_id" and dest[:2] == ["tenant_id", "id"], (cols, target)
        assert len(source) == len(dest) > 1, (cols, target)


def test_audit_log_is_append_only_and_hash_chained() -> None:
    body = TABLES["audit_log"]
    assert "prev_hash bytea not null" in body and "row_hash bytea not null" in body
    assert "unique (tenant_id, seq)" in body
    assert "create trigger audit_log_append_only before update or delete on audit_log" in SQL
    assert "create trigger audit_log_no_truncate before truncate on audit_log" in SQL
    assert "create trigger audit_log_touch" not in SQL


def test_vectors_use_pgvector() -> None:
    assert "create extension if not exists vector;" in SQL
    for name in ("memory_vectors", "kb_vectors"):
        assert "embedding vector not null" in TABLES[name]
        assert "vector_dims(embedding) = dimensions" in TABLES[name]


def test_memory_facts_carry_provenance_speaker_and_validity() -> None:
    body = TABLES["memory_facts"]
    for column in ("provenance text not null", "speaker_kind text not null", "valid_from timestamptz",
                   "valid_to timestamptz"):
        assert column in body
    assert "provenance <> 'model_reading' or speaker_kind = 'the_model'" in body
    sensitive = re.search(r"provenance = 'model_reading' and category in \(([^)]*)\)", body)
    assert sensitive and set(re.findall(r"'(\w+)'", sensitive.group(1))) == SENSITIVE_CATEGORIES


def test_no_secret_is_stored_in_clear() -> None:
    assert secret_columns(SQL) == []


def test_enum_checks_match_the_ports() -> None:
    assert check_values(TABLES["calendars"], "system") == {c.value for c in CalendarSystem}
    assert check_values(TABLES["retention_policies"], "data_class") == {d.value for d in DataClass}


def test_migrations_are_ordered_with_checksums() -> None:
    files = discover()
    for source in {f.source for f in files}:
        versions = [f.version for f in files if f.source == source]
        assert versions == sorted(versions), source
    assert files[0].label == "storage/0001_storage"
    assert all(len(f.checksum) == 64 for f in files)
    legacy = next(f for f in files if f.source == "legacy")
    applied = [MigrationRecord(legacy.version, legacy.name, "0" * 64)]
    assert checksum_problems(files, applied) == ["0001_foundation: the file changed after it was applied"]


# -- negative controls -----------------------------------------------------------------------

_SAMPLE = """
create table things (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    access_token text,
    token_hash bytea,
    secret_ref_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index things_tenant_idx on things (tenant_id, created_at);
alter table things enable row level security;
""" + POLICY.format(t="things")


def test_negative_control_rls_checker_catches_missing_force() -> None:
    assert rls_problems(_SAMPLE) == ["things: missing 'alter table things force row level secur...'"]


def test_negative_control_rls_checker_catches_a_global_table_with_tenant_id() -> None:
    sql = "create table users (\n    id uuid primary key,\n    tenant_id uuid\n);"
    assert rls_problems(sql) == ["users: a global table has tenant_id"]


def test_negative_control_secret_checker_catches_a_token_column() -> None:
    assert secret_columns(_SAMPLE) == ["things.access_token"]


def test_negative_control_documented_tables_reads_the_wrapped_global_paragraph() -> None:
    assert {"tenant_routes", "schema_migrations", "user_sessions"} <= documented()
