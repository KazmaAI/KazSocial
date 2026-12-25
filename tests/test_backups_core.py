"""Backup, restore into an empty database, and the drill: the order of the steps."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.modules.backups.services.backup import BackupRunner
from test_start import run

CTX = Context(uuid4(), Actor(ActorKind.SYSTEM, uuid4()), "test-trace")
DEPLOY = Path(__file__).resolve().parent.parent / "deploy" / "backup"


def read(name: str) -> str:
    """A script without its comment lines."""
    text = (DEPLOY / name).read_text(encoding="utf-8")
    return "\n".join(line for line in text.splitlines() if not line.startswith(("#", "--")))


def test_forgets_are_applied_again_or_the_restore_says_it_could_not() -> None:
    with pytest.raises(NotWired):
        run(BackupRunner(None, None, None).reapply_forgets(CTX))
    seen = []

    async def converge(ctx):
        seen.append(ctx)
        return 2

    assert run(BackupRunner(None, None, None, converge=converge).reapply_forgets(CTX)) == 2
    assert seen == [CTX]


def test_a_restored_database_stays_closed_until_erasures_are_done() -> None:
    script = read("restore.sh")
    order = [script.index(piece) for piece in (
        "revoke connect", "pg_restore", "replay.sql", "stop.sql", "grant connect",
    )]
    assert order == sorted(order)
    assert "set -eu" in script


def test_the_key_is_never_copied_and_the_operator_is_told_in_both_languages() -> None:
    script, shared = read("backup.sh"), read("common.sh")
    assert "secrets" not in script and "key_notice" in script
    assert "master key is NOT in this backup" in shared
    assert "المفتاح الرئيسي ليس ضمن هذه النسخة" in shared


def test_the_erasure_list_covers_both_records() -> None:
    export, replay = read("erasures.sh"), read("replay.sql")
    for table in ("conv_network_deletions", "forget_ledger"):
        assert table in export
    assert "kazsocial_note_deletion" in replay and "forget_ledger" in replay
