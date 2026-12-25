"""What a restore erases again: the list of what survived, and the order of the replay.

Read from the scripts. Nothing is run.
"""

from __future__ import annotations

from pathlib import Path

from kazsocial.kernel import gates
from kazsocial.kernel.loader import find_builtin

DEPLOY = Path(__file__).resolve().parent.parent / "deploy" / "backup"


def read(name: str) -> str:
    """A script without its comment lines."""
    text = (DEPLOY / name).read_text(encoding="utf-8")
    return "\n".join(line for line in text.splitlines() if not line.startswith(("#", "--")))


def test_the_list_is_built_from_the_catalogue_and_keeps_no_words() -> None:
    export = read("erasures.sql")
    assert "pg_class" in export and "indisprimary" in export
    assert "md5(" in export and "raise exception" in export
    # No table is named, so a table added later is listed without an edit.
    assert "conv_interactions" not in export and "memory_facts" not in export


def test_the_replay_removes_what_is_not_listed_before_the_tombstones() -> None:
    replay = read("replay.sql")
    order = [replay.index(piece) for piece in (
        "session_replication_role = replica", "delete from", "session_replication_role = origin",
        "kazsocial_note_deletion", "commit;",
    )]
    assert order == sorted(order)
    assert "does not name the table" in replay


def test_a_restored_database_stays_closed_until_erasures_are_done() -> None:
    script = read("restore.sh")
    order = [script.index(piece) for piece in (
        "revoke connect", "pg_restore", "replay.sql", "stop.sql", "files.sha256",
        "grant connect",
    )]
    assert order == sorted(order)
    assert "set -eu" in script


def test_nothing_leaves_the_containers_unencrypted() -> None:
    backup = read("backup.sh")
    assert "pg_dump" in backup and "database.dump.enc" in backup
    assert "files.tar.enc" in backup and "| seal" in backup
    assert "openssl enc -aes-256-cbc -pbkdf2" in read("common.sh")


def test_the_keys_are_never_copied_and_the_operator_is_told_in_both_languages() -> None:
    script, shared = read("backup.sh"), read("common.sh")
    assert "kazsocial_master_key" not in script and "key_notice" in script
    assert "master key is NOT in this backup" in shared
    assert "المفتاح الرئيسي ليس ضمن هذه النسخة" in shared


def test_the_list_carries_tombstones_and_the_files_that_survive() -> None:
    export = read("erasures.sh")
    for piece in ("erasures.sql", "conv_network_deletions", "forget_ledger", "files.sha256"):
        assert piece in export


def test_a_table_without_a_primary_key_is_refused_by_the_module_check() -> None:
    sql = "create table made_up (tenant_id uuid not null);"
    found = gates.primary_key_problems(gates.table_bodies(sql))
    assert found == ["made_up: no primary key, so a restore cannot erase from it"]
    assert gates.primary_key_problems({"made_up": "id uuid primary key"}) == []


def test_every_module_table_can_be_erased_from() -> None:
    """A table is judged where it is created. A later alter in another module is not a second table."""
    for module in find_builtin():
        sql = gates.module_sql(module.path)
        created = set(gates.table_bodies(sql))
        bodies = {
            name: body for name, body in gates.effective_table_bodies(sql).items()
            if name in created
        }
        assert gates.primary_key_problems(bodies) == [], module.id
