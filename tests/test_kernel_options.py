"""Options declared by modules join the catalogue beside the options of today's areas."""

from __future__ import annotations

import pytest
from conftest import SampleTree

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.options import Option, Status
from kazsocial.options.anchors import legacy_tables, schema_tables
from kazsocial.options.catalog_doc import render
from kazsocial.options.model import Area
from kazsocial.options.registry import module_options

B = Bilingual("Sample", "عينة")

OPTIONS = '''"""Options."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

OPTIONS = (
    Option("memory.store.postgres", "{area}", B("Memory in Postgres", "الذاكرة في Postgres"),
           "py:kazsocial.kernel.ids:new_id"),
    Option("memory.recall", "{area}", B("Recall", "الاسترجاع"), "py:kazsocial.kernel.ids:new_id",
        Status.WIRED),
)
'''


def test_module_options_are_collected_with_their_module(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"options.py": OPTIONS.format(area="memory")})
    found = module_options(sample_tree.modules())
    assert [(o.id, o.area, o.status) for o in found] == [
        ("memory.store.postgres", "memory", Status.STUB), ("memory.recall", "memory", Status.WIRED)]


def test_a_module_option_must_name_its_own_module_as_its_area(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"options.py": OPTIONS.format(area="core")})
    with pytest.raises(ConfigError) as caught:
        module_options(sample_tree.modules())
    assert "memory.store.postgres" in caught.value.safe_message


def test_the_catalogue_lists_module_options_after_the_areas() -> None:
    text = render((Option("core.ids.uuid7", Area.CORE, B, "py:kazsocial.kernel.ids:new_id", Status.WIRED),
                   Option("memory.recall", "memory", B, "py:kazsocial.kernel.ids:new_id")))
    assert "| memory | 1 | 0 | 1 |" in text
    assert "| **all** | **2** | **1** | **1** |" in text
    assert text.index("## core") < text.index("## memory")
    assert "| `memory.recall` | Sample | عينة | stub |" in text


def test_table_anchors_see_module_tables(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", files={"migrations/0001_memory.sql": "create table memory_facts (id uuid);\n"})
    tables = schema_tables(sample_tree.modules())
    assert tables == frozenset({"memory_facts"}) | legacy_tables()
