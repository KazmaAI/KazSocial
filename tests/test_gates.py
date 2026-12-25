"""The gates that hold KazSocial together: catalogue, code, schema and layering.

Each gate runs on the real repository and on a deliberately broken sample
(its negative control), so a gate that stops seeing problems fails too.
"""

from __future__ import annotations

from abc import abstractmethod
from pathlib import Path

import pytest

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.storage.services.migrations import schema_sql
from kazsocial.options import anchors, gates
from kazsocial.testing.permits import _permit_for_check
from kazsocial.options.catalog_doc import render
from kazsocial.options.model import Area, Option, Status
from kazsocial.options.registry import AREA_MODULES, all_options, by_id
from kazsocial.kernel.base import Adapter, Port, pure, tenantless

ROOT = gates.REPO_ROOT
SRC = gates.PACKAGE_ROOT
B = Bilingual("Sample", "عينة")


@pytest.fixture(scope="module")
def modules():
    return gates.import_all("kazsocial")


@pytest.fixture(scope="module")
def sources() -> dict[str, tuple[str, bool]]:
    return {gates.module_name(p): (p.read_text(encoding="utf-8"), p.name == "__init__.py")
            for p in gates.python_files(SRC)}


# -- the catalogue ----------------------------------------------------------

def test_catalogue_has_no_problems() -> None:
    assert anchors.problems(all_options()) == []


def test_catalogue_checker_catches_broken_options() -> None:
    bad = (
        Option("Bad Id", Area.CORE, B, "py:kazsocial.kernel.ids:new_id"),
        Option("core.dup", Area.CORE, B, "py:kazsocial.kernel.ids:new_id"),
        Option("core.dup", Area.CORE, B, "py:kazsocial.kernel.ids:new_id"),
        Option("core.missing", Area.CORE, B, "py:kazsocial.kernel.ids:nothing_here"),
        Option("core.table", Area.CORE, B, "table:no_such_table"),
        Option("core.xop", Area.CORE, B, "xop:noSuchOperation"),
        Option("core.kind", Area.CORE, B, "file:README.md"),
        Option("core.req", Area.CORE, B, "py:kazsocial.kernel.ids:new_id", requires=("core.absent",)),
    )
    found = anchors.problems(bad, tables=frozenset(), xops=frozenset())
    for needle in ("Bad Id", "declared twice", "core.missing", "no_such_table", "noSuchOperation",
                   "anchor kind 'file'", "core.absent"):
        assert any(needle in p for p in found), needle


def test_every_area_module_is_listed() -> None:
    assert gates.unlisted_area_modules(SRC / "options" / "areas", AREA_MODULES) == []
    for name in AREA_MODULES:
        assert (SRC / "options" / "areas" / f"{name.rsplit('.', 1)[1]}.py").exists(), name


def test_unlisted_area_module_is_caught(tmp_path: Path) -> None:
    (tmp_path / "extra.py").write_text("OPTIONS = ()\n", encoding="utf-8")
    assert gates.unlisted_area_modules(tmp_path, ()) == ["extra"]


def test_every_area_has_options() -> None:
    assert gates.empty_areas(all_options()) == []


def test_empty_area_is_caught() -> None:
    assert "tenancy" in gates.empty_areas([Option("core.x", Area.CORE, B, "py:kazsocial.kernel.ids:new_id")])


def test_catalogue_document_is_current() -> None:
    doc = ROOT / "docs" / "05-options-catalog.md"
    assert doc.read_text(encoding="utf-8") == render(all_options()), "run scripts/gen_catalog.py --write"


# -- ports and adapters -----------------------------------------------------

class _SyncPort(Port):
    @abstractmethod
    def bad_sync(self, ctx: Context) -> None: ...

    @abstractmethod
    async def bad_no_ctx(self, value: int) -> None: ...

    @tenantless
    @abstractmethod
    async def fine_tenantless(self, body: bytes) -> None: ...


class _ReturningStub(Adapter, _SyncPort):
    option_id = "core.sample"

    def bad_sync(self, ctx: Context) -> None:
        return None

    async def bad_no_ctx(self, value: int) -> None:
        self._not_wired()

    async def fine_tenantless(self, body: bytes) -> None:
        raise RuntimeError("boom")


def test_a_module_level_stub_is_async_and_not_none() -> None:
    assert gates.loose_stub_problems() == []


def test_a_synchronous_stub_outside_a_port_is_caught() -> None:
    source = "def publish(ctx):\n    not_wired('x')\n"
    found = gates.loose_stub_problems_in(source, "sample.py")
    assert any("synchronous stub outside a port" in item for item in found)
    async_none = "async def publish(ctx) -> None:\n    not_wired('x')\n"
    found = gates.loose_stub_problems_in(async_none, "sample.py")
    assert any("returns None" in item for item in found)


def test_port_methods_are_async_and_take_ctx(modules) -> None:
    assert gates.port_method_problems(gates.port_classes(modules)) == []


def test_port_method_checker_catches_bad_methods() -> None:
    found = gates.port_method_problems([_SyncPort])
    assert any("bad_sync: not async" in p for p in found)
    assert any("bad_no_ctx: first parameter" in p for p in found)
    assert not any("fine_tenantless" in p for p in found)


def test_every_port_has_an_adapter(modules) -> None:
    assert gates.ports_without_adapter(gates.port_classes(modules), gates.adapter_classes(modules)) == []


def test_port_without_adapter_is_caught() -> None:
    assert gates.ports_without_adapter([_SyncPort], []) == ["_SyncPort"]


def test_every_adapter_is_its_own_option(modules) -> None:
    assert gates.adapter_registration_problems(gates.adapter_classes(modules), by_id()) == []


def test_unregistered_adapter_is_caught() -> None:
    found = gates.adapter_registration_problems([_ReturningStub], {})
    assert found and "core.sample is not declared" in found[0]


def test_every_stub_raises_not_wired_with_its_id(modules) -> None:
    assert gates.stub_problems(gates.adapter_classes(modules), by_id(), _permit_for_check) == []


def test_a_built_in_wired_verifier_is_proved(monkeypatch) -> None:
    """Telegram is wired and built in. The signed-webhook proof still runs."""
    from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel

    seen: list[str] = []
    original = gates._signed_webhook_problems

    def spy(loop, method, where, cls):
        seen.append(where)
        return original(loop, method, where, cls)

    monkeypatch.setattr(gates, "_signed_webhook_problems", spy)
    found = gates.stub_problems([TelegramChannel], by_id(), _permit_for_check)
    assert seen, found
    assert not any("verify_webhook" in item for item in found), found


def test_a_pure_method_answers_and_a_send_before_not_wired_is_caught() -> None:
    """A pure method is not asked to raise. An outward call must not send first."""

    class SamplePort(Port):
        @pure
        @abstractmethod
        async def verify_webhook(self, headers, body):
            """A signature check."""

        @abstractmethod
        async def publish(self, ctx):
            """An outward call."""

    class Sample(Adapter, SamplePort):
        option_id = "core.sample"

        async def verify_webhook(self, headers, body):
            del headers, body
            self._not_wired()

        async def publish(self, ctx):
            await self.config["http"].request(ctx, object())
            self._not_wired()

    opt = Option("core.sample", Area.CORE, B, f"py:{__name__}:Sample", Status.STUB)
    found = gates.stub_problems([Sample], {"core.sample": opt})
    assert any("pure method raised NotWired" in item for item in found)
    assert any("sent before raising NotWired" in item for item in found)


def test_a_guarded_send_before_not_wired_is_caught() -> None:
    """The same shape as the example adapters: None raises, a client then sends."""

    class Outward(Port):
        @abstractmethod
        async def publish(self, ctx, permit, account_id, content):
            """An outward call."""

        @abstractmethod
        async def send_message(self, ctx, connection, chat_id, message):
            """An outward call."""

    class Early(Adapter, Outward):
        option_id = "core.sample"

        async def publish(self, ctx, permit, account_id, content):
            del permit, account_id
            if ctx is None or content is None:
                self._not_wired()
            client = self.config.get("http")
            if client is None:
                self._not_wired()
            await client.request(ctx, object())
            self._not_wired()

        async def send_message(self, ctx, connection, chat_id, message):
            del connection, chat_id
            if ctx is None or message is None:
                self._not_wired()
            client = self.config.get("http")
            if client is None:
                self._not_wired()
            await client.request(ctx, object())
            self._not_wired()

    opt = Option("core.sample", Area.CORE, B, f"py:{__name__}:Early", Status.STUB)
    found = gates.stub_problems([Early], {"core.sample": opt})
    assert any("publish: sent before raising NotWired" in item for item in found)
    assert any("send_message: sent before raising NotWired" in item for item in found)


def test_a_stub_that_returns_once_the_send_is_reachable_is_caught() -> None:
    """A stub that returns only when the client and the address are present."""

    class Poll(Port):
        @abstractmethod
        async def fetch_new(self, ctx, account_id, cursor):
            """An outward call."""

    class Returns(Adapter, Poll):
        option_id = "core.sample"

        async def fetch_new(self, ctx, account_id, cursor):
            del cursor
            if ctx is None or account_id is None:
                self._not_wired()
            client = self.config.get("http")
            if client is None or not self.config.get("base_url"):
                self._not_wired()
            await client.request(ctx, object())
            return "fetched"

    stub = Option("core.sample", Area.CORE, B, f"py:{__name__}:Returns", Status.STUB)
    found = gates.stub_problems([Returns], {"core.sample": stub})
    assert any("returned instead of raising NotWired" in item for item in found)
    wired = Option(
        "core.sample.fetch_new", Area.CORE, B,
        f"py:{Returns.__module__}:{Returns.__qualname__}.fetch_new", Status.WIRED,
    )
    allowed = gates.stub_problems([Returns], {"core.sample": stub, wired.id: wired})
    assert not any("fetch_new" in item for item in allowed)


def _service_returns() -> int:
    return 1


def _service_raises() -> None:
    from kazsocial.kernel.errors import not_wired
    not_wired("sample.stub")


def test_a_module_level_service_that_runs_while_stub_is_caught() -> None:
    """A stub function that returns is reported. One that calls not_wired is not.

    ``stub_problems`` builds adapter classes and calls port methods. It does
    not see a service function. This check reads the function and does not
    call it. The list is empty. A new name in it fails this test.
    ``profiles.load``, ``profiles.validate`` and ``profiles.apply`` are wired,
    as are ``add_module`` and ``remove_module``.
    """
    where = f"py:{__name__}:"
    returns = Option("sample.returns", Area.CORE, B, where + "_service_returns", Status.STUB)
    raises = Option("sample.raises", Area.CORE, B, where + "_service_raises", Status.STUB)
    wired = Option("sample.wired", Area.CORE, B, where + "_service_returns", Status.WIRED)
    assert gates.running_stub_problems([returns]) == ["sample.returns"]
    assert gates.running_stub_problems([raises]) == []
    assert gates.running_stub_problems([wired]) == []
    assert gates.running_stub_problems(all_options()) == []


def test_stub_that_does_not_raise_is_caught() -> None:
    opt = Option("core.sample", Area.CORE, B, f"py:{__name__}:_ReturningStub", Status.STUB)
    found = gates.stub_problems([_ReturningStub], {"core.sample": opt})
    assert any("bad_sync: returned" in p for p in found)
    assert any("fine_tenantless: raised RuntimeError" in p for p in found)
    assert not any("bad_no_ctx" in p for p in found)


# -- source rules -----------------------------------------------------------

def test_layering(sources) -> None:
    assert gates.layering_problems(sources) == []


def test_layering_checker_catches_forbidden_imports() -> None:
    found = gates.layering_problems({
        "kazsocial.services.sample": (
            "from kazsocial.modules.channels.adapters.teams import TeamsChannel\n", False),
        "kazsocial.adapters.x.sample": (
            "from kazsocial.modules.channels.adapters import x\nfrom . import y\n", False),
        "kazsocial.kernel.sample": ("import kazsocial.modules.storage.ports\n", False),
        "kazsocial.newpkg.sample": ("", False),
    })
    assert any("services.sample:1 imports kazsocial.modules.channels.adapters.teams" in p for p in found)
    assert any("adapters.x.sample:1 imports kazsocial.modules.channels.adapters" in p for p in found)
    assert not any("adapters.x.sample:2" in p for p in found)
    assert any("kernel.sample:1 imports kazsocial.modules.storage.ports" in p for p in found)
    assert any("newpkg.sample: its package has no layer" in p for p in found)


def test_no_third_party_import_at_module_top(sources) -> None:
    assert gates.third_party_top_imports(sources) == []


def test_third_party_checker_catches_top_import() -> None:
    found = gates.third_party_top_imports({
        "kazsocial.x.a": ("import httpx\n\ndef f():\n    import psycopg\n", False),
        "kazsocial.x.b": ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import httpx\n", False),
    })
    assert found == ["kazsocial.x.a:1 imports httpx at module top"]


def test_an_import_does_not_hide_a_name_from_another_place(tmp_path: Path, sources) -> None:
    """A made-up file shows the check, then the real tree must be clean."""
    made = tmp_path / "made_up.py"
    made.write_text(
        "from one.place import REPLY\n"
        "from one.place import REPLY\n"
        "from another.place import REPLY\n"
        "\n"
        "def inside():\n"
        "    from third.place import REPLY\n"
        "\n"
        "if False:\n"
        "    from left.side import MARK\n"
        "else:\n"
        "    from right.side import MARK\n",
        encoding="utf-8",
    )
    caught = gates.shadowed_import_problems({"made_up": (made.read_text(encoding="utf-8"), False)})
    assert caught == ["made_up:3 REPLY hides one.place.REPLY imported at 2"]
    assert gates.shadowed_import_problems(sources) == []


def test_outside_packages_only_in_adapters_and_sdks_only_in_their_home(sources) -> None:
    assert gates.outside_package_problems(sources) == []


def test_outside_package_checker_catches_misplaced_imports() -> None:
    found = gates.outside_package_problems({
        "kazsocial.modules.networks.x.services.publishing": ("async def f():\n    import xdk\n", False),
        "kazsocial.modules.channels.adapters.teams": (
            "async def f():\n    import xdk.client\n    import httpx\n", False),
        "kazsocial.modules.networks.x.adapters.client_xdk": ("async def f():\n    import xdk\n", False),
        "kazsocial.modules.networks.x.ports": ("import json\n", False),
    })
    assert found == [
        "kazsocial.modules.channels.adapters.teams:2 imports xdk.client: "
        "only kazsocial.modules.networks.x.adapters may use it",
        "kazsocial.modules.channels.adapters.teams:3 imports httpx: "
        "only kazsocial.modules.security.adapters may use it",
        "kazsocial.modules.networks.x.services.publishing:2 imports xdk: outside packages only in adapters",
    ]


def test_no_module_outside_security_adapters_opens_a_socket(sources) -> None:
    assert gates.socket_problems(sources) == []


def test_socket_checker_catches_a_connection_outside_security_adapters() -> None:
    opened = "import asyncio\n\nasync def f():\n    await asyncio.open_connection('127.0.0.1', 9)\n"
    found = gates.socket_problems({
        "kazsocial.modules.channels.telegram.adapters.telegram": ("import urllib.request\n", False),
        "kazsocial.modules.models.adapters.extra": ("import socket\nimport http.client\n", False),
        "kazsocial.modules.models.adapters.ollama": (opened, False),
        "kazsocial.modules.security.adapters.http": (opened, False),
    })
    assert found == [
        "kazsocial.modules.channels.telegram.adapters.telegram:1 imports urllib.request",
        "kazsocial.modules.models.adapters.extra:1 imports socket",
        "kazsocial.modules.models.adapters.extra:2 imports http.client",
        "kazsocial.modules.models.adapters.ollama:4 calls asyncio.open_connection",
    ]


def test_every_file_has_docstring_and_future_import() -> None:
    files = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
             for p in gates.python_files(SRC, ROOT / "tests", ROOT / "scripts")}
    assert gates.header_problems(files) == []
    assert gates.long_lines(files) == []


def test_header_checker_catches_missing_parts() -> None:
    found = gates.header_problems({"a.py": "import os\n", "b.py": '"""Doc."""\nimport os\n'})
    assert found == ["a.py: no module docstring", "a.py: no 'from __future__ import annotations'",
                     "b.py: no 'from __future__ import annotations'"]
    assert gates.long_lines({"c.py": "x" * 111}) == ["c.py:1"]


# -- the schema -------------------------------------------------------------

def _schema() -> str:
    """Every migration, legacy and of the modules, in the order they run."""
    return schema_sql()


def test_schema_tenant_tables_are_row_secured() -> None:
    assert gates.schema_problems(_schema()) == []


def test_schema_checker_catches_unsecured_tables() -> None:
    sql = ("create table tenants (id uuid primary key);\n"
           "create table users (id uuid primary key, tenant_id uuid);\n"
           "create table leaky (id uuid primary key);\n"
           "create table half (id uuid primary key, tenant_id uuid not null);\n"
           "alter table half enable row level security;\n")
    found = gates.schema_problems(sql, frozenset({"tenants", "users", "sessions"}))
    for needle in ("global table sessions is missing", "users: a global table has tenant_id",
                   "leaky: no 'tenant_id uuid not null'", "half: row level security not forced",
                   "half: no row security policy"):
        assert needle in found, needle


def test_every_rule_table_a_guard_reads_is_protected() -> None:
    """A new table a rule guard reads needs insert, update, delete and truncate."""
    assert gates.rule_table_gaps(_schema()) == []


def test_rule_table_checker_catches_a_table_without_truncate() -> None:
    sql = (
        "create table unprotected (id uuid primary key);\n"
        "create function kazsocial_require_rules() returns void as $$ begin end $$;\n"
        "create function kazsocial_sample() returns void as $$\n"
        "begin perform kazsocial_require_rules(); perform 1 from unprotected; end $$;\n"
        "create trigger unprotected_touch before update on unprotected\n"
        "    for each row execute function kazsocial_touch_updated_at();\n"
    )
    found = gates.rule_table_gaps(sql)
    for event in ("insert", "delete", "truncate"):
        assert f"unprotected: no {event} trigger" in found


def test_schema_matches_the_documented_data_model() -> None:
    doc = (ROOT / "docs" / "06-architecture.md").read_text(encoding="utf-8")
    documented = gates.documented_tables(doc)
    created = set(gates.table_bodies(_schema()))
    assert sorted(documented - created) == [], "documented but not created"
    assert sorted(created - documented) == [], "created but not documented in docs/06-architecture.md"


def test_documented_tables_parser_reads_rows_and_globals() -> None:
    doc = ("## Data model\n\n**Global tables** (no `tenant_id`): `tenants`,\n`users`.\n\n"
           "| Group | Tables |\n|---|---|\n| A | `one` (note `not_this`), `two` |\n\n"
           "Text `nope`.\n\n## Next\n")
    assert gates.documented_tables(doc) == {"tenants", "users", "one", "not_this", "two"}
