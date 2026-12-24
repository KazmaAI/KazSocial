"""Every migration, legacy and of the modules, in the one order they run in."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import SampleTree

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.storage.ports import MigrationRecord
from kazsocial.modules.storage.services.migrations import LEGACY, checksum_problems, discover, schema_sql


def _legacy(tmp_path: Path, *names: str) -> Path:
    folder = tmp_path / "legacy"
    folder.mkdir()
    for name in names:
        (folder / name).write_text(f"-- {name}\n", encoding="utf-8")
    return folder


def _tree(sample_tree: SampleTree) -> SampleTree:
    sample_tree.add("storage", layer=1, files={"migrations/0001_storage.sql": "-- storage\n"})
    sample_tree.add("tenancy", layer=2, requires=["storage"],
                    files={"migrations/0001_tenancy.sql": "-- tenancy\n"})
    sample_tree.add("conversations", layer=3, files={"migrations/0001_conversations.sql": "-- conv\n",
                                                     "migrations/0002_more.sql": "-- more\n"})
    sample_tree.add("nothing")
    return sample_tree


def test_lower_modules_run_before_legacy_and_higher_ones_after(
        sample_tree: SampleTree, tmp_path: Path) -> None:
    legacy = _legacy(tmp_path, "0001_foundation.sql", "0002_security.sql")
    files = discover(legacy, _tree(sample_tree).modules())
    assert [(f.source, f.version, f.name) for f in files] == [
        ("storage", "0001", "storage"), ("tenancy", "0001", "tenancy"),
        (LEGACY, "0001", "foundation"), (LEGACY, "0002", "security"),
        ("conversations", "0001", "conversations"), ("conversations", "0002", "more"),
    ]
    assert schema_sql(legacy, sample_tree.modules()).split("\n")[:3] == ["-- storage", "", "-- tenancy"]


def test_a_changed_file_is_named_with_its_source(sample_tree: SampleTree, tmp_path: Path) -> None:
    legacy = _legacy(tmp_path, "0001_foundation.sql")
    files = discover(legacy, _tree(sample_tree).modules())
    applied = [MigrationRecord("0001", "storage", "0" * 64, source="storage"),
               MigrationRecord("0001", "foundation", "0" * 64),
               MigrationRecord("0009", "gone", "0" * 64, source="conversations")]
    assert checksum_problems(files, applied) == [
        "storage/0001_storage: the file changed after it was applied",
        "0001_foundation: the file changed after it was applied",
        "conversations/0009_gone: applied, but the file is gone",
    ]


def test_a_repeated_legacy_version_is_refused(tmp_path: Path) -> None:
    legacy = _legacy(tmp_path, "0001_a.sql", "0001_b.sql")
    with pytest.raises(ConfigError):
        discover(legacy, ())
