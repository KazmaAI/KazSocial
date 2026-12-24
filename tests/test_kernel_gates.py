"""The gates that hold modules to their contract (docs/08-modules.md, "The rules").

Each gate runs on the real repository and on a deliberately broken sample
(its negative control), so a gate that stops seeing problems fails too.
Until the code moves into modules (step 2 onwards), the real repository has
no modules, and only the negative controls show that the gates see problems.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import SampleTree

from kazsocial.kernel import gates
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.registry import (
    RegistryKind, action_option_problems, build_registries, registry_problems,
)
from kazsocial.options.anchors import legacy_tables
from kazsocial.options.registry import area_options

SRC = Path(gates.__file__).resolve().parents[1]
ROOT = SRC.parents[1]
DECISIONS = (ROOT / "docs" / "04-decisions.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def sources() -> dict[str, tuple[str, bool]]:
    return gates.package_sources(SRC)


@pytest.fixture(scope="module")
def real_modules():
    return find_builtin()


# -- rule 1: the kernel imports nothing from any module -----------------------

def test_the_kernel_imports_only_the_kernel(sources) -> None:
    assert gates.kernel_import_problems(sources) == []


def test_nothing_outside_testing_imports_it() -> None:
    """Production code does not import kazsocial.testing. The check package stays a check."""
    assert gates.testing_import_problems(SRC) == []


def test_kernel_import_checker_catches_module_imports() -> None:
    found = gates.kernel_import_problems({
        "kazsocial.kernel.sample": ("from kazsocial.modules.memory.ports import Fact\n", False),
        "kazsocial.kernel.other": ("import kazsocial.services.memory\n", False),
        "kazsocial.kernel.fine": ("from kazsocial.kernel.errors import ConfigError\nfrom . import loader\n",
            False),
        "kazsocial.services.other": ("from kazsocial.adapters import x\n", False),
    })
    assert found == ["kazsocial.kernel.other:1 imports kazsocial.services.memory",
                     "kazsocial.kernel.sample:1 imports kazsocial.modules.memory.ports"]


# -- module shape -------------------------------------------------------------

def test_every_module_has_its_shape(real_modules) -> None:
    assert gates.shape_problems(real_modules) == []


def test_shape_checker_catches_missing_files_and_nested_modules(sample_tree: SampleTree) -> None:
    sample_tree.add("memory", ports=None)
    sample_tree.add("networks", layer=6)
    sample_tree.add("networks.x", layer=6)
    folder = sample_tree.add("agent")
    (folder / "__init__.py").unlink()
    found = gates.shape_problems(sample_tree.modules())
    assert found == ["agent: no __init__.py", "memory: no ports.py",
                     "networks.x: lies inside the module networks"]


# -- rule 3: dependencies -----------------------------------------------------

def test_module_dependencies_are_sound(real_modules) -> None:
    assert gates.dependency_problems(real_modules) == []


def test_dependency_checker_catches_bad_dependencies(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", requires=["memory", "models", "agent"], optional=["models", "not_installed"])
    sample_tree.add("models")
    sample_tree.add("conversations", layer=3, requires=["networks.x"])
    sample_tree.add("networks.x", layer=6, requires=["conversations"])
    sample_tree.add("old", manifest=(
        'id = "old"\nversion = "0.1.0"\ntitle_en = "Old"\ntitle_ar = "قديم"\nlayer = 2\n'
        'kernel = ">=2.0"\n'))
    found = gates.dependency_problems(sample_tree.modules())
    assert found == [
        "agent: 'models' is both required and optional",
        "agent: depends on itself",
        "agent: requires 'memory', which is not a module",
        "conversations (layer 3) depends on networks.x (layer 6), a higher layer",
        "dependency loop: conversations -> networks.x -> conversations",
        "old: needs kernel >=2.0, and this kernel is 0.1.0",
    ]


# -- rules 2 and 8: imports between modules -----------------------------------

def test_modules_import_only_what_they_declare(real_modules) -> None:
    assert gates.import_problems(real_modules) == []


def test_import_checker_catches_imports_across_module_boundaries(sample_tree: SampleTree) -> None:
    pkg = sample_tree.package
    sample_tree.add("conversations", layer=3)
    sample_tree.add("models")
    sample_tree.add("agent")
    sample_tree.add("memory", requires=["conversations"], optional=["models"], files={
        "ports.py": f'"""P."""\nfrom kazsocial.kernel.errors import ConfigError\n'
                    f"from {pkg}.conversations.ports import Person\n",
        "services/__init__.py": '"""S."""\n',
        "services/internals.py": f'"""S."""\nfrom {pkg}.conversations.services import x\n',
        "services/undeclared.py": f'"""S."""\nfrom {pkg}.agent.ports import Run\n',
        "services/legacy.py": '"""S."""\nfrom kazsocial.services.memory import writer\n',
        "services/contract.py": '"""S."""\nfrom kazsocial.ports.base import Port\n',
        "services/relative.py": '"""S."""\nfrom . import internals\nfrom ..ports import Fact\n',
        "services/package.py": f'"""S."""\nfrom {pkg}.conversations import ports\n',
        "adapters/__init__.py": '"""A."""\n',
        "adapters/eager.py": f'"""A."""\nfrom {pkg}.models.ports import Model\n',
        "adapters/lazy.py": f'"""A."""\ndef f():\n    from {pkg}.models.ports import Model\n',
    })
    found = gates.import_problems(sample_tree.modules())
    m = f"{pkg}.memory"
    assert found == [
        f"{m}.adapters.eager:2 imports {pkg}.models.ports at import time, but models is optional",
        f"{m}.services.internals:2 imports {pkg}.conversations.services",
        f"{m}.services.legacy:2 imports kazsocial.services.memory",
        f"{m}.services.package:2 imports {pkg}.conversations",
        f"{m}.services.undeclared:2 imports {pkg}.agent.ports",
    ]


# -- rule 9: outside packages and SDKs ----------------------------------------

def test_outside_packages_stay_in_their_adapters(real_modules) -> None:
    assert gates.sdk_problems(real_modules) == []


def test_sdk_checker_catches_misplaced_outside_packages(sample_tree: SampleTree) -> None:
    pkg = sample_tree.package
    sample_tree.add("networks.x", layer=6, extra='sdk_homes = ["xdk"]\n')
    sample_tree.add("other", extra='sdk_homes = ["vendorsdk"]\n')
    sample_tree.add("memory", extra='sdk_homes = ["vendorsdk"]\n', files={
        "services/__init__.py": '"""S."""\n',
        "services/fetch.py": '"""S."""\ndef f():\n    import httpx\n',
        "adapters/__init__.py": '"""A."""\n',
        "adapters/top.py": '"""A."""\nimport psycopg\n',
        "adapters/fine.py": ('"""A."""\nimport json\n'
                             'def f():\n    import psycopg\n    import vendorsdk.client\n'),
        "adapters/foreign.py": '"""A."""\ndef f():\n    import xdk\n',
    })
    found = gates.sdk_problems(sample_tree.modules())
    m = f"{pkg}.memory"
    assert found == [
        f"{m}.adapters.foreign:3 imports xdk: only networks.x may use it",
        f"{m}.adapters.top:2 imports psycopg at import time",
        f"{m}.services.fetch:3 imports httpx: outside packages only in adapters",
        f"{m}: vendorsdk is listed in sdk_homes of memory and other",
        f"{pkg}.other: vendorsdk is listed in sdk_homes of memory and other",
    ]


def test_no_module_starts_a_child_process() -> None:
    """No module starts a process. There is no allow-list: none is justified."""
    root = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"
    files = {
        path.relative_to(root.parents[2]).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(root.rglob("*.py"))
        if "__pycache__" not in path.parts
    }
    assert gates.subprocess_problems(files) == []
    assert gates.subprocess_problems(files, allow=()) == []


def test_a_child_process_is_caught() -> None:
    sample = (
        "import subprocess\n"
        "from os import system\n"
        "import asyncio\n"
        "def f():\n"
        "    subprocess.run(['psql'])\n"
        "    system('psql')\n"
        "    asyncio.create_subprocess_exec('psql')\n"
    )
    found = gates.subprocess_problems({"src/kazsocial/modules/storage/adapters/postgres.py": sample})
    assert found == [
        "src/kazsocial/modules/storage/adapters/postgres.py:1 imports subprocess",
        "src/kazsocial/modules/storage/adapters/postgres.py:2 imports os.system",
        "src/kazsocial/modules/storage/adapters/postgres.py:7 calls asyncio.create_subprocess_exec",
    ]
    assert gates.subprocess_problems(
        {"src/kazsocial/modules/storage/adapters/postgres.py": sample},
        allow=("src/kazsocial/modules/storage/adapters/postgres.py",),
    ) == []


def test_no_print_or_breakpoint_outside_a_named_entry_point(sources) -> None:
    """A library never writes to the console. Only the named entry point may."""
    assert gates.debug_output_problems(sources) == []


def test_debug_output_gate_has_a_negative_control() -> None:
    found = gates.debug_output_problems({
        "kazsocial.modules.memory.services.recall": ('print("x")\nbreakpoint()\n', False),
        "kazsocial.kernel.other": ('import builtins\nbuiltins.print("y")\n', False),
        "kazsocial.testing.check": ('print("the report")\n', True),
    })
    assert found == [
        "kazsocial.kernel.other:2 calls print()",
        "kazsocial.modules.memory.services.recall:1 calls print()",
        "kazsocial.modules.memory.services.recall:2 calls breakpoint()",
    ]


# -- a request ends before a delivery is stale --------------------------------


def test_request_timeouts_end_before_a_delivery_is_stale(real_modules) -> None:
    """Declared adapter timeouts, and the pinned client, stay under the stale mark."""
    files = gates.request_timeout_files(real_modules)
    files.update(gates.timeout_files_under((ROOT / "examples", ROOT / "templates")))
    assert gates.request_window_problems(files) == []


def test_a_request_that_meets_the_stale_mark_is_caught() -> None:
    sample = "def send():\n    request_exceeds_delivery(timeout_s)\n    timeout_s = 60\n"
    found = gates.request_window_problems({"adapters/slow.py": sample})
    assert found == ["adapters/slow.py:3 timeout 60 meets the stale mark 60"]
    assert gates.request_window_problems({"adapters/open.py": "timeout_s = 10\n"}) == [
        "the pinned client does not refuse a request that meets the stale mark",
    ]


# -- rule 4: tables -----------------------------------------------------------

_SECURED = ("create table {t} (id uuid primary key, tenant_id uuid not null{extra});\n"
            "alter table {t} enable row level security;\n"
            "alter table {t} force row level security;\n"
            "create policy {t}_tenant on {t} using (true);\n")


def _secured(table: str, extra: str = "") -> str:
    return _SECURED.format(t=table, extra=extra)


def test_module_tables_are_owned_secured_and_linked_downwards(real_modules) -> None:
    assert gates.table_problems(real_modules, legacy_tables=legacy_tables()) == []


def test_legacy_migrations_do_not_reference_later_modules(real_modules) -> None:
    folder = SRC / "db" / "migrations"
    files = [(path.name, path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.sql"))]
    assert gates.legacy_upward_reference_problems(files, real_modules) == []


def test_a_legacy_reference_to_a_later_module_is_caught(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", layer=4, files={"migrations/0001_agent.sql": _secured("agent_runs")})
    sample_tree.add("storage", layer=1, files={"migrations/0001_s.sql": _secured("tenants")})
    sql = ("references agent_runs (tenant_id, id);\n"
           "references tenants (id);\n")
    assert gates.legacy_upward_reference_problems([("0012_x.sql", sql)], sample_tree.modules()) == [
        "0012_x.sql references agent_runs, a table of agent (layer 3 or above)",
    ]


def test_table_checker_catches_bad_tables(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", files={"migrations/0001_agent.sql": _secured("agent_runs")})
    sample_tree.add("conversations", layer=3, files={
        "migrations/0001_people.sql": _secured("conversations_people")})
    sample_tree.add("tenancy", layer=2, files={
        "migrations/0001_t.sql": _secured("tenancy_members") + _secured("memory_facts")})
    sample_tree.add("memory", requires=["conversations"], optional=["agent"],
                    extra='global_tables = ["memory_codes", "memory_absent"]\n', files={
        "migrations/0001_facts.sql": _secured(
            "memory_facts", ", person_id uuid references conversations_people (id)"
            ", run_id uuid references agent_runs (id), member uuid references tenancy_members (id)"
            ", t uuid references tenants (id), z uuid references nowhere_table (id)"),
        "migrations/0002_more.sql": "create table facts (id uuid primary key);\n"
                                    "create table memory_codes (id uuid, tenant_id uuid);\n"
                                    "create table memory_legacy (id uuid primary key);\n",
        "migrations/0004_late.sql": "",
        "migrations/notes.sql": "",
    })
    found = gates.table_problems(sample_tree.modules(), legacy_tables=frozenset({"tenants", "memory_legacy"}))
    for needle in (
        "memory: migration notes.sql is not named NNNN_name.sql",
        "memory: migrations are not numbered 0001, 0002 and so on",
        "memory: table facts does not start with memory_",
        "facts: no 'tenant_id uuid not null'",
        "facts: row level security not enabled",
        "facts: row level security not forced",
        "facts: no row security policy",
        "memory_codes: a global table has tenant_id",
        "memory: global table memory_absent is not created",
        "memory_facts references agent_runs, a table of agent, which memory does not require",
        "memory_facts references tenancy_members, a table of tenancy, which memory does not require",
        "memory_facts references nowhere_table, which no module or legacy migration creates",
        "table memory_facts is created by memory and tenancy",
        "table memory_legacy is also created by the legacy migrations",
        "tenancy: table memory_facts does not start with tenancy_",
    ):
        assert needle in found, needle
    assert not any("conversations_people" in p or "references tenants" in p for p in found)


def test_a_table_named_in_the_manifest_needs_no_prefix(sample_tree: SampleTree) -> None:
    sample_tree.add("jobs", layer=1, extra='table_prefixes = ["job_"]\ntable_names = ["jobs"]\n', files={
        "migrations/0001_jobs.sql": _secured("jobs") + _secured("job_attempts") + _secured("jobsx")})
    found = gates.table_problems(sample_tree.modules(), legacy_tables=frozenset())
    assert [p for p in found if "start with" in p] == ["jobs: table jobsx does not start with job_"]


def test_a_global_table_named_in_the_manifest_needs_no_prefix(sample_tree: SampleTree) -> None:
    sample_tree.add("storage", layer=1, extra='table_prefixes = ["tenant_"]\nglobal_tables = ["tenants"]\n',
                    files={"migrations/0001_storage.sql": "create table tenants (id uuid primary key);\n"
                                                          "create table tenantless (id uuid primary key);\n"})
    found = gates.table_problems(sample_tree.modules(), legacy_tables=frozenset())
    assert [p for p in found if "start with" in p] == [
        "storage: table tenantless does not start with tenant_"]


# -- rule 5: no SQL joins across modules ---------------------------------------

def test_no_module_reads_another_modules_tables(real_modules) -> None:
    assert gates.join_problems(real_modules) == []


def test_join_checker_catches_reads_of_other_modules_tables(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", files={"migrations/0001_agent.sql": _secured("agent_runs")})
    sample_tree.add("conversations", layer=3, files={
        "migrations/0001_people.sql": _secured("conversations_people")})
    sample_tree.add("memory", requires=["conversations"], files={
        "migrations/0001_facts.sql": _secured("memory_facts") +
        "create view memory_v as select f.id from memory_facts f join conversations_people p on true;\n",
        "adapters/__init__.py": '"""A."""\n',
        "adapters/store.py": '"""Reads facts from agent_runs, in prose only."""\n'
                             'SQL = "select id from AGENT_RUNS where x = 1"\n'
                             'OWN = "select * from memory_facts"\n',
    })
    found = gates.join_problems(sample_tree.modules())
    assert found == [
        "memory: adapters/store.py reads agent_runs, a table of agent",
        "memory: migrations/0001_facts.sql reads conversations_people, a table of conversations",
    ]


def test_sql_uses_only_required_modules(real_modules) -> None:
    assert gates.sql_dependency_problems(real_modules) == []


def test_sql_dependency_checker_catches_an_upward_call_and_trigger(sample_tree: SampleTree) -> None:
    """The shape 19fc794 had: a lower module calls a higher module by name."""
    sample_tree.add("networks.x", layer=6, requires=["conversations"], files={
        "migrations/0001_x.sql":
            "create table x_posts (id uuid primary key);\n"
            "create function kazsocial_x_delete_post() returns void language sql as $$ select 1 $$;\n",
    })
    sample_tree.add("conversations", layer=3, requires=["storage"], files={
        "migrations/0001_conversations.sql":
            "create table conv_network_deletions (id uuid primary key);\n"
            "select kazsocial_x_delete_post();\n"
            "create trigger conv_x after insert on x_posts "
            "for each row execute function kazsocial_x_delete_post();\n",
    })
    found = gates.sql_dependency_problems(sample_tree.modules())
    assert found == [
        "conversations: migrations calls kazsocial_x_delete_post, a function of networks.x",
        "conversations: migrations places a trigger on x_posts, a table of networks.x",
    ]


# -- rule 6: every record matches its table ------------------------------------

RECORDS = '''"""Ports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID


class Status(StrEnum):
    CURRENT = "current"
    ENDED = "ended"
    FORGOTTEN = "forgotten"


class Kind(StrEnum):
    A = "a"


@dataclass(frozen=True, slots=True)
class PersonRef:
    value: str


@dataclass(frozen=True, slots=True)
class Fact:
    """A fact about a person (``memory_facts``)."""

    __columns__: ClassVar[dict[str, object]] = {"note": "remark", "owner": ("owner_kind", "owner_hash"),
                                                "origin": ("origin_kind", "origin_hash")}

    id: UUID
    value: str
    person: PersonRef
    owner: PersonRef
    origin: PersonRef
    status: Status
    kind: Kind | None
    said_at: datetime
    note: str = ""


@dataclass(frozen=True, slots=True)
class Good:
    """``memory_good``: a record that matches its table."""

    id: UUID
    status: Status
    exclude: str = ""


@dataclass(frozen=True, slots=True)
class Foreign:
    """``agent_runs``: someone else's table."""

    id: UUID


@dataclass(frozen=True, slots=True)
class Lost:
    """``memory_lost``: no migration creates it."""

    id: UUID


@dataclass(frozen=True, slots=True)
class NotARecord:
    """A value type.

    Only a line after the first mentions ``agent_runs``, so this is no record.
    """

    id: UUID
'''

RECORD_SQL = (
    "create table memory_facts (id uuid primary key, value text, person_id uuid, remark text,\n"
    "    owner_kind text, owner_hash bytea, origin_kind text,\n"
    "    status text not null check (status in ('current', 'ended')), kind text);\n"
    "create table memory_good (id uuid primary key, exclude text[],\n"
    "    status text not null, check (status in ('current', 'ended', 'forgotten')));\n"
)


def test_module_records_match_their_tables(real_modules) -> None:
    assert gates.record_problems(real_modules) == []


def test_a_record_without_the_table_annotation_is_refused(sample_tree: SampleTree) -> None:
    """A table named in prose, in quotation marks, or only by a column map is not annotated."""
    ports = '''
from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID


@dataclass(frozen=True, slots=True)
class NamedBare:
    """memory_facts: the table is named, and not annotated."""

    id: UUID


@dataclass(frozen=True, slots=True)
class Quoted:
    """'memory_good': quotation marks are not the annotation."""

    id: UUID


@dataclass(frozen=True, slots=True)
class Mapped:
    """A record that maps columns and names no table."""

    __columns__: ClassVar[dict[str, str]] = {"note": "remark"}
    id: UUID
    note: str = ""


@dataclass(frozen=True, slots=True)
class Value:
    """A value type. It names no table."""

    id: UUID
'''
    sample_tree.add(
        "memory", ports=ports,
        files={"migrations/0001_facts.sql": "create table memory_facts (id uuid primary key);\n"},
    )
    found = gates.record_problems(sample_tree.modules())
    assert found == [
        "memory: Mapped maps columns and names no table",
        "memory: NamedBare names memory_facts without the table annotation",
        "memory: Quoted names memory_good without the table annotation",
    ]


def test_record_checker_catches_fields_and_enums_that_differ(sample_tree: SampleTree) -> None:
    sample_tree.add("agent", files={"migrations/0001_agent.sql": _secured("agent_runs")})
    sample_tree.add("memory", ports=RECORDS, files={"migrations/0001_facts.sql": RECORD_SQL})
    found = gates.record_problems(sample_tree.modules())
    assert found == [
        "memory: Fact.kind is an enum, but memory_facts.kind has no check of its values",
        "memory: Fact.origin has no column origin_hash in memory_facts",
        "memory: Fact.said_at has no column in memory_facts",
        "memory: Fact.status and memory_facts.status differ: only in Python ['forgotten'], only in SQL []",
        "memory: Foreign names agent_runs, which memory does not create",
        "memory: Lost names memory_lost, which no module creates",
    ]


# -- rule 7: declarations -----------------------------------------------------

def test_module_declarations_are_owned_and_unique(real_modules) -> None:
    legacy = {RegistryKind.OPTIONS: frozenset(o.id for o in area_options())}
    assert registry_problems(real_modules, legacy) == []


def test_every_action_kind_has_exactly_one_option(real_modules) -> None:
    """The option's action field is the binding. A missing or second one fails."""
    assert action_option_problems(build_registries(real_modules)) == []


# -- rule 10: frozen contracts ------------------------------------------------

def test_frozen_contracts_change_only_by_decision(real_modules) -> None:
    assert gates.contract_problems(real_modules, DECISIONS) == []


def test_a_docstring_does_not_change_a_contract() -> None:
    a = '"""One."""\nclass P:\n    """Doc."""\n    def f(self) -> int: ...\n'
    b = '"""Two."""\nclass P:\n    """Other doc."""\n\n    def f(self) -> int:  # note\n        ...\n'
    c = '"""One."""\nclass P:\n    """Doc."""\n    def f(self) -> str: ...\n'
    assert gates.contract_fingerprint(a) == gates.contract_fingerprint(b)
    assert gates.contract_fingerprint(a) != gates.contract_fingerprint(c)


def test_the_packaged_decisions_match_the_document() -> None:
    """The wheel carries the decided numbers, and the document agrees."""
    from kazsocial.kernel.decisions import DECIDED, DECISIONS_VERSION

    assert DECISIONS_VERSION >= 1
    assert DECIDED == gates.decided_numbers(DECISIONS)


def test_decided_numbers_are_read_from_the_decisions_table() -> None:
    text = ("| # | Decision | Proposal | Status |\n|---|---|---|---|\n"
            "| 1 | Name | x | Open |\n| 9 | Client | y | **Decided**, 10 Dec 2026 |\n"
            "| 10 | Modules | z | **Decided**, 11 Dec 2026 |\n| 11 | Later | w | Proposed |\n")
    assert gates.decided_numbers(text) == frozenset({9, 10})
    assert {9, 10, 11, 12} <= gates.decided_numbers(DECISIONS)


def test_contract_checker_catches_unrecorded_changes(sample_tree: SampleTree) -> None:
    ports = '"""Ports."""\nclass P:\n    def f(self) -> int: ...\n'
    fp = gates.contract_fingerprint(ports)
    frozen = 'contract = "frozen"\ncontract_fingerprint = "{fp}"\ncontract_decision = {n}\n'
    sample_tree.add("good", ports=ports, extra=frozen.format(fp=fp, n=10))
    sample_tree.add("changed", ports=ports.replace("int", "str"), extra=frozen.format(fp=fp, n=10))
    sample_tree.add("undecided", ports=ports, extra=frozen.format(fp=fp, n=99))
    sample_tree.add("draft", ports=ports)
    found = gates.contract_problems(sample_tree.modules(), "| 10 | M | p | **Decided**, 11 Dec 2026 |\n")
    changed = gates.contract_fingerprint(ports.replace("int", "str"))
    assert found == [
        f"changed: its frozen ports changed; record the fingerprint {changed} "
        "and the decision that allows it",
        "undecided: decision 99 is not Decided in docs/04-decisions.md or the module's decisions.md",
    ]


# -- permits ------------------------------------------------------------------

def test_only_the_governor_makes_permits(sources) -> None:
    assert gates.permit_problems(sources) == []


def test_permit_checker_catches_permits_made_elsewhere() -> None:
    found = gates.permit_problems({
        "kazsocial.modules.memory.services.x": (
            "from kazsocial.kernel.permit import Permit\np = Permit(1, 2)\n", False),
        "kazsocial.modules.flows.services.y": ("import kazsocial.kernel.permit as kp\nq = kp.Permit()\n",
            False),
        "kazsocial.modules.governor.services.issue": ("r = Permit()\n", False),
        "kazsocial.kernel.permit": ("class Permit:\n    pass\n", False),
    })
    assert found == ["kazsocial.modules.flows.services.y:2 creates a Permit; only governor may",
                     "kazsocial.modules.memory.services.x:2 creates a Permit; only governor may"]


def test_a_module_cannot_import_the_check_permit_factory() -> None:
    found = gates.permit_problems({
        "kazsocial.modules.memory.services.x": (
            "from kazsocial.testing.permits import _permit_for_check\n"
            "p = _permit_for_check()\n",
            False,
        ),
        "kazsocial.modules.governor.services.issue": (
            "import importlib\n"
            "importlib.import_module('kazsocial.testing.permits')\n",
            False,
        ),
    })
    assert found == [
        "kazsocial.modules.governor.services.issue:2 obtains a Permit from the check factory; only governor "
            "may",
        "kazsocial.modules.memory.services.x:1 obtains a Permit from the check factory; only governor may",
        "kazsocial.modules.memory.services.x:2 obtains a Permit from the check factory; only governor may",
    ]


def test_a_helper_that_builds_a_permit_fails() -> None:
    aliased = gates.permit_problems({
        "kazsocial.modules.flows.services.y": (
            "from kazsocial.kernel.permit import Permit as Leave\n"
            "def _issue():\n"
            "    return Leave()\n"
            "p = _issue()\n",
            False,
        ),
    })
    passed = gates.permit_problems({
        "kazsocial.modules.flows.services.y": (
            "def issue(build):\n"
            "    return build()\n"
            "p = issue(Permit)\n",
            False,
        ),
    })
    assert aliased == ["kazsocial.modules.flows.services.y:3 creates a Permit; only governor may"]
    assert passed == ["kazsocial.modules.flows.services.y:3 creates a Permit; only governor may"]


def test_no_public_function_outside_the_governor_returns_a_permit() -> None:
    found = gates.permit_problems({
        "kazsocial.options.sample": (
            "from kazsocial.kernel.permit import Permit\n"
            "def _mint():\n"
            "    return Permit()\n"
            "def issue():\n"
            "    return _mint()\n",
            False,
        ),
        "kazsocial.testing.permits": (
            "from kazsocial.kernel.permit import Permit\n"
            "def _permit_for_check():\n"
            "    return Permit()\n",
            False,
        ),
        "kazsocial.testing.permits.public": (
            "from kazsocial.kernel.permit import Permit\n"
            "def permit_for_check():\n"
            "    return Permit()\n",
            False,
        ),
    })
    assert found == [
        "kazsocial.options.sample:3 creates a Permit; only governor may",
        "kazsocial.options.sample:4 a public function returns a new Permit; only governor may",
        "kazsocial.testing.permits.public:2 a public function returns a new Permit; only governor may",
        "kazsocial.testing.permits.public:3 creates a Permit; only governor may",
    ]


def test_a_record_sees_a_column_and_a_check_added_later() -> None:
    """A migration's alter table is part of the table the record is checked against."""
    bodies = gates.effective_table_bodies(
        "create table sample (id uuid primary key, status text not null "
        "check (status in ('a')));\n"
        "alter table sample add column note text, add attempts integer not null default 0;\n"
        "alter table sample drop constraint sample_status_check;\n"
        "alter table sample add constraint sample_status_check check (status in ('a', 'b'));\n"
    )
    assert "note text" in bodies["sample"]
    assert "attempts integer not null default 0" in bodies["sample"]
    assert "('a', 'b')" in bodies["sample"]


def _layer_module(folder: Path, module_id: str, layer: int, source: str, kinds: str = "") -> object:
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest

    folder.mkdir(parents=True)
    (folder / "adapters").mkdir()
    (folder / "adapters" / "client.py").write_text(source, encoding="utf-8")
    if kinds:
        (folder / "kinds.py").write_text(kinds, encoding="utf-8")
    manifest = ModuleManifest(
        id=module_id, version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=layer, kernel="0.1.0",
    )
    return ModuleInfo(manifest, "sample_mod", folder, builtin=False)


def test_a_platform_is_its_port_or_its_declaration_not_its_id(tmp_path: Path) -> None:
    """``bluesky`` and ``acme.social`` on layer 7 are platforms. The id's spelling is not.

    A module named ``bluesky.network`` that declares nothing and implements no
    port is not a platform, on any layer.
    """
    bluesky = _layer_module(
        tmp_path / "bluesky", "bluesky", 7, "class Client(NetworkPort):\n    pass\n",
    )
    social = _layer_module(
        tmp_path / "social", "acme.social", 7, "class Client(Adapter, ChannelPort):\n    pass\n",
    )
    named = _layer_module(tmp_path / "named", "bluesky.network", 7, "VALUE = 1\n")
    declared = _layer_module(
        tmp_path / "declared", "harbour", 7, "VALUE = 1\n",
        kinds="NETWORKS = ()\n",
    )
    on_layer = _layer_module(
        tmp_path / "ready", "place.network", 6, "class Client(NetworkPort):\n    pass\n",
    )
    found = gates.platform_layer_problems([bluesky, social, named, declared, on_layer])
    text = "\n".join(str(item) for item in found)
    assert "bluesky:" in text and "network" in text
    assert "acme.social:" in text and "channel" in text
    assert "harbour:" in text and "network" in text
    assert "bluesky.network" not in text
    assert "place.network" not in text


def test_an_outward_action_needs_a_binding_and_an_approval_does_not(tmp_path: Path) -> None:
    """sample.publish is outward even without the word approval. A governor gate is not."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.kernel.options import Option
    from kazsocial.kernel.registry import (
        Declaration, Registered, Registries, RegistryKind, unbound_action_sentences,
    )

    title = Bilingual("Act", "فعل")
    publish = Option(
        "sample.publish", "sample", title, "py:sample.kinds:PUBLIC_ACTIONS",
        action="sample.publish",
    )
    gate = Option(
        "desk.gate", "conversations", title, "py:conversations.kinds:ACTION_KINDS",
        action="conversations.publish",
    )
    entries = (
        Registered(RegistryKind.NETWORKS, "sample.network", "sample.network",
                   Declaration("sample.network", title)),
        Registered(RegistryKind.OPTIONS, "sample.publish", "sample.network", publish),
        Registered(RegistryKind.PUBLIC_ACTIONS, "sample.publish", "sample.network",
                   Declaration("sample.publish", title)),
        Registered(RegistryKind.ACTION_KINDS, "sample.publish", "sample.network",
                   Declaration("sample.publish", title)),
        Registered(RegistryKind.OPTIONS, "desk.gate", "conversations", gate),
        Registered(RegistryKind.ACTION_KINDS, "conversations.publish", "conversations",
                   Declaration("conversations.publish", title)),
    )
    module = ModuleInfo(
        ModuleManifest(
            id="sample.network", version="0.0.0", title=title, layer=6, kernel="0.1.0",
        ),
        "missing_pkg", tmp_path, builtin=False,
    )
    found = unbound_action_sentences(
        ["sample.publish", "desk.gate"], [module], Registries(entries),
    )
    assert any("sample.publish" in item for item in found), found
    assert not any("desk.gate" in item for item in found), found


def test_hand_written_cryptography_is_refused(tmp_path: Path) -> None:
    """Each negative control is refused by the rule the merge note names.

    The positive controls, and the security adapters, are not.
    """
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import ModuleInfo, find_modules
    from kazsocial.kernel.manifest import ModuleManifest
    from kazsocial.testing.check import explain

    order = (
        "7237005577332262213973186563042994240857116359379907606001950938285454250989"
    )
    files = {
        "mac.py": (
            "import hmac\nimport hashlib\n"
            "def mac(key, body):\n"
            "    return hmac.new(key, body, hashlib.sha512).digest()\n"
        ),
        "named.py": 'import hashlib\ndigest = hashlib.new("sha512", b"message").digest()\n',
        "mod.py": "shared = pow(base, secret, modulus)\n",
        "field.py": "FIELD = 2 ** 255 - 19\n",
        "order.py": f"ORDER = {order}\n",
        "ed25519.py": (
            "def verify(public, message, signature):\n"
            "    n = int.from_bytes(signature, 'little')\n"
            "    return (point * n) % FIELD\n"
        ),
        "ok.py": (
            "import hashlib, hmac, secrets, base64\n"
            "def digest(text, key, raw, expected, given):\n"
            "    hashlib.sha256(text.encode()).hexdigest()\n"
            "    hmac.compare_digest(expected, given)\n"
            "    hmac.new(key, raw, hashlib.sha256)\n"
            "    hmac.new(key, raw, 'sha256')\n"
            "    secrets.token_hex(16)\n"
            "    base64.b64encode(raw)\n"
            "    pow(2, 10)\n"
            "    small = (1 << 10) - 1\n"
            "    int.from_bytes(raw, 'big')\n"
            "    return small\n"
        ),
        "alias.py": "import hashlib as h\nh.sha512(b'message')\n",
        "imported.py": "from hashlib import sha512\nsha512(b'message')\n",
        "digest_import.py": "from hmac import digest\ndigest(b'key', b'message', 'sha256')\n",
        "named_mac.py": "import hmac\nhmac.new(b'key', b'message', 'sha512')\n",
        "shift.py": "FIELD = (1 << 255) - 19\n",
    }
    folder = tmp_path / "sample_crypto"
    folder.mkdir()
    for name, source in files.items():
        (folder / name).write_text(source, encoding="utf-8")
    title = Bilingual("Crypto", "تشفير")
    module = ModuleInfo(
        ModuleManifest(id="sample.crypto", version="0.0.0", title=title, layer=4, kernel="0.1.0"),
        "sample_crypto", folder, builtin=False,
    )
    found = gates.crypto_problems([module])
    text = "\n".join(found)
    assert "sample_crypto.mac:" in text and "hashlib.sha512" in text
    assert "sample_crypto.named:" in text and "hashlib.new" in text
    assert "sample_crypto.mod:" in text and "pow with a modulus" in text
    assert "sample_crypto.field:" in text and "power 255" in text
    assert "sample_crypto.order:" in text and "wider than 64 bits" in text
    assert "sample_crypto.ed25519:" in text and "verify implements a primitive" in text
    assert "sample_crypto.alias:" in text and "hashlib.sha512" in text
    assert "sample_crypto.imported:" in text and "hashlib.sha512" in text
    assert "sample_crypto.digest_import:" in text and "hmac.digest" in text
    assert "sample_crypto.named_mac:" in text and "sha512" in text
    assert "sample_crypto.shift:" in text and "shift 255" in text
    assert "sample_crypto.ok:" not in text
    hidden = tmp_path / "tests" / "sample_hidden"
    hidden.mkdir(parents=True)
    (hidden / "mod.py").write_text("shared = pow(base, secret, modulus)\n", encoding="utf-8")
    (hidden / "tests").mkdir()
    (hidden / "tests" / "vector.py").write_text(
        "shared = pow(base, secret, modulus)\n", encoding="utf-8",
    )
    parked = ModuleInfo(
        ModuleManifest(id="sample.hidden", version="0.0.0", title=title, layer=4, kernel="0.1.0"),
        "sample_hidden", hidden, builtin=False,
    )
    hidden_found = "\n".join(gates.crypto_problems([parked]))
    assert "sample_hidden.mod:" in hidden_found, hidden_found
    assert "sample_hidden.tests" not in hidden_found
    home = tmp_path / "adapters"
    home.mkdir()
    (home / "signing.py").write_text("shared = pow(base, secret, modulus)\n", encoding="utf-8")
    adapters = ModuleInfo(
        ModuleManifest(id="security.adapters", version="0.0.0", title=title, layer=1, kernel="0.1.0"),
        "kazsocial.modules.security.adapters", home, builtin=False,
    )
    assert gates.crypto_problems([adapters]) == []
    assert gates.crypto_problems(find_modules()) == []
    explained = explain(found[0])
    assert explained.code == "hand_written_cryptography"
    assert explained.ar
    assert explained.do_en and explained.do_ar
