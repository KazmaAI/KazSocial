"""A module that stores network content or audience memory reacts to a deletion.

conversations writes the event, so it is not a handler. The other named modules
either declare ``on_network_deletion`` or a line in docs/08 that they hold
nothing to delete.
"""

from __future__ import annotations

from pathlib import Path

from kazsocial.db.registry import TABLES
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.registry import table_owners
from kazsocial.modules.privacy.ports import DataClass

ROOT = Path(__file__).resolve().parents[1]
NAMED = (
    "memory", "flows", "analytics", "scheduling", "moderation", "knowledge", "evals", "networks.x",
)
HOLDS_NOTHING = "holds nothing to delete on a network deletion"


def _has_handler(module_id: str) -> bool:
    path = ROOT / "src" / "kazsocial" / "modules" / module_id.replace(".", "/")
    return any(
        "def on_network_deletion" in item.read_text(encoding="utf-8")
        for item in path.rglob("*.py")
    )


def _holds_nothing(module_id: str, doc: str) -> bool:
    return f"`{module_id}` {HOLDS_NOTHING}" in doc


def test_every_store_of_network_content_or_audience_memory_reacts() -> None:
    owners = table_owners(find_builtin())
    watched = {DataClass.NETWORK_CONTENT, DataClass.AUDIENCE_MEMORY}
    modules = {owners[name] for name, info in TABLES.items()
               if info.data_class in watched and name in owners}
    modules.discard("conversations")
    modules.update(NAMED)
    doc = (ROOT / "docs" / "08-modules.md").read_text(encoding="utf-8")
    missing = sorted(
        module for module in modules
        if not _has_handler(module) and not _holds_nothing(module, doc)
    )
    assert missing == []
