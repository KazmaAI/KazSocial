"""Round 6b: the module check and the test runner.

Each repair has a correct module that passes and a wrong one that is refused.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import importlib.util
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import SampleTree

from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo, find_builtin
from kazsocial.kernel.manifest import ModuleManifest
from kazsocial.options import gates as option_gates
from kazsocial.options.model import Option, Status

ROOT = Path(__file__).resolve().parents[1]
_HERE = __name__


def run(work):
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(work)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _desk_channel(monkeypatch):
    """The channel starter's adapter class, a stub in every method."""
    monkeypatch.syspath_prepend(str(ROOT / "templates" / "channel"))
    from kazsocial_desk_channel.adapters.channel import DeskChannel

    return DeskChannel


def _checked(cls, *wired: str) -> list:
    """``stub_problems`` for *cls* with only the named methods wired."""
    anchor = f"py:{cls.__module__}:{cls.__qualname__}"
    options = {cls.option_id: Option(
        cls.option_id, "channels", Bilingual("Desk", "مكتب"), anchor)}
    for name in wired:
        options[f"desk.{name}"] = Option(
            f"desk.{name}", "channels", Bilingual(name, "طريقة"), f"{anchor}.{name}",
            status=Status.WIRED)
    return option_gates.stub_problems([cls], options)


def _fixtures(monkeypatch, **values) -> None:
    monkeypatch.setitem(sys.modules, f"{_HERE}.fixtures", SimpleNamespace(**values))


# -- modules-0: the check gives a channel a real connection ---------------------

def _sender(base, name: str):
    class Sender(base):
        async def send_card(self, ctx, connection, chat_id, card):
            from kazsocial.modules.channels.ports import SentMessage
            from kazsocial.modules.security.ports import parse_secret_uri

            ref = parse_secret_uri(connection.secret_refs[name])
            token = (await self.config["secrets"].resolve(ctx, ref)).reveal()
            await self.config["http"].request(ctx, (token, chat_id, card.title))
            return SentMessage("made-up", chat_id)

    return Sender


def test_a_channel_that_needs_its_bot_token_passes(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    for name in ("bot_token", "webhook_secret"):
        assert _checked(_sender(base, name), "send_card") == []


def test_another_reference_name_is_said_and_can_be_supplied(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    found = _checked(_sender(base, "app_token"), "send_card")
    said = "\n".join(found)
    assert "app_token" in said and "CONNECTION" in said, found
    _fixtures(monkeypatch, CONNECTION={"secret_refs": ["app_token"]})
    assert _checked(_sender(base, "app_token"), "send_card") == []


def test_a_wrong_connection_fixture_is_said(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    _fixtures(monkeypatch, CONNECTION={"secret_refs": "app_token"})
    found = _checked(_sender(base, "bot_token"), "send_card")
    assert any("fixtures.CONNECTION" in item for item in found), found


# -- modules-12: the stand-in database counts rows ------------------------------

def _claiming(base, table: str):
    class Claiming(base):
        async def send_message(self, ctx, connection, chat_id, message):
            from kazsocial.kernel.errors import RefusedBeforeEffect
            from kazsocial.modules.channels.ports import SentMessage

            async def claim(session):
                one = await session.execute(f"update {table} set used = true where id = %s", (1,))
                many = await session.execute_many(f"insert into {table} (id) values (%s)",
                                                  [(1,), (2,)])
                return one, many

            if await self.config["database"].transaction(ctx, claim) != (1, 2):
                raise RefusedBeforeEffect("Taken.", reason="taken")
            return SentMessage("made-up", chat_id)

    return Claiming


def test_an_adapter_that_reads_the_row_count_passes(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    _fixtures(monkeypatch, ROWS={"desk_tokens": {"id": "made-up"}})
    assert _checked(_claiming(base, "desk_tokens"), "send_message") == []


def test_a_row_count_for_an_undeclared_table_is_none(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    _fixtures(monkeypatch, ROWS={"desk_tokens": {"id": "made-up"}})
    found = _checked(_claiming(base, "desk_other"), "send_message")
    assert any("RefusedBeforeEffect" in item for item in found), found


# -- modules-4: what parse_webhook returns ---------------------------------------

_BODY = b'{"id": "made-up-1"}'
_SIGNED = hmac.new(b"desk-secret", _BODY, hashlib.sha256).hexdigest()


def _parsing(base, make):
    class Parsing(base):
        async def verify_webhook(self, headers, body, secret):
            if not secret or secret.startswith("secret://"):
                return False
            mine = hmac.new(secret.encode(), bytes(body), hashlib.sha256).hexdigest()
            return hmac.compare_digest(mine, str(headers.get("x-desk-signature") or ""))

        async def parse_webhook(self, headers, body):
            if bytes(body) != _BODY:
                return ()
            return make()

    return Parsing


def _message(**changes):
    from datetime import datetime, timezone

    from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind

    values = dict(
        kind=MessageKind.BUTTON_PRESS, chat_id="chat", chat_type=ChatType.DIRECT,
        sender_id="sender", external_id="made-up-1", received_at=datetime.now(timezone.utc),
        button_payload="approve:x", callback_ref="press-1",
    )
    values.update(changes)
    return IncomingMessage(**values)


def _signed_fixtures(monkeypatch, **extra) -> None:
    _fixtures(monkeypatch, SIGNED_WEBHOOK={
        "secret": "desk-secret", "body": _BODY, "headers": {"x-desk-signature": _SIGNED},
        "no_timestamp": "https://docs.example.test/webhooks", **extra,
    })


def test_a_channel_that_returns_incoming_messages_passes(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)
    _signed_fixtures(monkeypatch, external_id="made-up-1")
    assert _checked(_parsing(base, lambda: (_message(),)), "verify_webhook") == []


@pytest.mark.parametrize(("make", "said"), [
    (lambda: (SimpleNamespace(external_id="made-up-1"),), "SimpleNamespace"),
    (lambda: (_message(kind="button_press"),), "kind"),
    (lambda: (_message(sender_id=7),), "sender_id"),
    (lambda: [_message()], "list"),
    (lambda: (), "no message"),
])
@pytest.mark.parametrize("named", [True, False])
def test_a_channel_that_returns_something_else_is_refused(monkeypatch, make, said, named) -> None:
    base = _desk_channel(monkeypatch)
    _signed_fixtures(monkeypatch, **({"external_id": "made-up-1"} if named else {}))
    found = _checked(_parsing(base, make), "verify_webhook")
    assert any("parse_webhook" in item and said in item for item in found), found


# -- modules-5 and modules-6: every column that can hold words ------------------

#: name, column definition, the value a deletion leaves.
_COPIES = (
    ("words", "text[] not null default '{}'", "'{}'"),
    ("payload", "jsonb not null default '{}'", "'{}'"),
    ("raw", "json", "null"),
    ("blob", "bytea not null default ''", "''"),
    ("blobs", "bytea[] not null default '{}'", "'{}'"),
    ("short", "varchar(3) not null default ''", "''"),
    ("shorts", "varchar(2)[] not null default '{}'", "'{}'"),
    ("fixed", "char(8) not null default ''", "''"),
    ("markup", "xml", "null"),
    ("search", "tsvector not null default ''", "''"),
    ("notes", "jsonb[]", "null"),
)
_NO_WORDS = "scores int4[] not null default '{}', address inet, seen timestamptz[], ids uuid[]"
_TENANT = "00000000-0000-7000-8000-0000000000c1"
_ACCOUNT = "00000000-0000-7000-8000-0000000000c4"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c3"


def _copy_table(columns, forgotten: str = "") -> str:
    cleared = ", ".join(f"{name} = {blank}" for name, _d, blank in columns if name != forgotten)
    kept = "".join(f"NEW.{name} = {blank}; " for name, _d, blank in columns if name != forgotten)
    made = "".join(f"    {name} {definition},\n" for name, definition, _b in columns)
    return f"""
create table kx_copy (
    id uuid primary key,
    tenant_id uuid not null,
    account_id uuid not null,
    external_id text not null,
{made}    {_NO_WORDS}
);
create function kx_copy_gone() returns trigger language plpgsql as $$
begin
    if NEW.lifted_at is null and NEW.subject = 'content' then
        update kx_copy set {cleared} where tenant_id = NEW.tenant_id
            and account_id = NEW.account_id and external_id = NEW.external_id;
    end if;
    return NEW;
end $$;
create trigger kx_copy_gone after insert or update of kind, lifted_at
    on conv_network_deletions for each row execute function kx_copy_gone();
create function kx_copy_refuse() returns trigger language plpgsql as $$
begin
    if exists (select 1 from conv_network_deletions d where d.tenant_id = NEW.tenant_id
        and d.account_id = NEW.account_id and d.external_id = NEW.external_id
        and d.lifted_at is null and d.subject = 'content') then
        {kept}
    end if;
    return NEW;
end $$;
create trigger kx_copy_refuse before insert or update on kx_copy
    for each row execute function kx_copy_refuse();
insert into tenants (id, slug, name_en, name_ar) values ('{_TENANT}', 'copy', 'Copy', 'نسخة');
insert into workspaces (id, tenant_id, slug, name_en, name_ar)
    values ('{_WORKSPACE}', '{_TENANT}', 'main', 'Main', 'رئيسي');
insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, connected_at)
    values ('{_ACCOUNT}', '{_TENANT}', '{_WORKSPACE}', 'kx.copy', 'ext', 'copy', now());
insert into kx_copy (id, tenant_id, account_id, external_id)
    values ('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');
"""


def _prove(tmp_path: Path, sql: str, rows=None) -> tuple[list, tuple]:
    from kazsocial.modules.storage.services.migrations import schema_sql
    from kazsocial.testing.deletion import content_tables, prove_deletion
    from test_schema_postgres import apply_sql, fresh_schema

    def database(statement: str) -> str:
        try:
            return apply_sql(statement)
        except AssertionError as exc:
            raise RuntimeError(str(exc)) from exc

    fresh_schema()
    apply_sql(schema_sql())
    apply_sql(sql)
    module = ModuleInfo(ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), "sample_network", tmp_path, builtin=False)
    tables = ("kx_copy",)
    held = content_tables(database, module, tables)
    return prove_deletion(
        database, module, _TENANT, _ACCOUNT, tables=tables, rows=rows or {},
    ), held[0][1] if held else ()


def test_every_column_type_that_holds_words_is_proved(tmp_path: Path) -> None:
    found, held = _prove(tmp_path, _copy_table(_COPIES))
    assert sorted(held) == sorted(name for name, _d, _b in _COPIES), held
    assert found == [], found


@pytest.mark.parametrize("forgotten", [name for name, _d, _b in _COPIES])
def test_a_forgotten_column_of_any_type_is_refused(tmp_path: Path, forgotten: str) -> None:
    found, _held = _prove(tmp_path, _copy_table(_COPIES, forgotten))
    assert any(f"kx_copy.{forgotten}" in item and "did not clear" in item for item in found), found


def test_a_generated_column_is_read_and_never_written(tmp_path: Path) -> None:
    columns = (("body", "text not null default ''", "''"),)
    sql = _copy_table(columns)
    made = "alter table kx_copy add column {} text generated always as ({}) stored;"
    found, _held = _prove(tmp_path, sql + made.format("lowered", "lower(body)"))
    assert found == [], found
    found, _held = _prove(tmp_path, sql + made.format("label", "external_id || body"))
    assert any("kx_copy.label" in item for item in found), found


def test_a_column_the_check_cannot_write_is_named_and_can_be_supplied(tmp_path: Path) -> None:
    columns = (("pair", "kx_pair", "null"),)
    sql = "drop type if exists kx_pair cascade; create type kx_pair as (a text, b text);"
    found, _held = _prove(tmp_path, sql + _copy_table(columns))
    assert any("kx_copy.pair" in item and "fixtures.ROWS" in item for item in found), found
    found, _held = _prove(
        tmp_path, sql + _copy_table(columns), {"kx_copy": {"pair": "(back,front)"}})
    assert found == [], found


# -- modules-7, and modules-5/6 through the whole check -------------------------

def _wharf(tmp_path: Path, extra_sql: str) -> subprocess.CompletedProcess:
    """A copy of the network starter with more columns and a shared lookup table."""
    copy = tmp_path / "wharf-network"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), "network", "wharf",
         "--title-ar", "رصيف", "--into", str(copy)],
        check=True, capture_output=True, cwd=ROOT,
    )
    package = copy / "kazsocial_wharf_network"
    # The columns are added to the hand-written triggers, which 0002 replaces.
    (package / "migrations" / "0002_keep_copy.sql").unlink()
    sql = package / "migrations" / "0001_notes.sql"
    text = sql.read_text(encoding="utf-8")
    assert "    body text not null default '',\n" in text and "NEW.body <> ''" in text
    text = text.replace(
        "    body text not null default '',\n",
        "    body text not null default '',\n    words text[] not null default '{}',\n"
        "    payload jsonb not null default '{}',\n    code varchar(3) not null,\n")
    text = text.replace("set body = '',", "set body = '', words = '{}', payload = '{}', code = '',")
    text = text.replace(
        "NEW.body <> ''",
        "(NEW.body <> '' or NEW.words <> '{}' or NEW.payload <> '{}'::jsonb or NEW.code <> '')")
    text += "create table wharf_kinds (code text primary key, label text not null);\n" + extra_sql
    sql.write_text(text, encoding="utf-8")
    manifest = package / "module.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + '\nglobal_tables = ["wharf_kinds"]\n',
        encoding="utf-8")
    info = tmp_path / "site" / "kazsocial_wharf_network-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: kazsocial-wharf-network\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(
        "[kazsocial.modules]\nwharf.network = kazsocial_wharf_network\n", encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1",
           "PYTHONPATH": os.pathsep.join([str(info.parent), str(copy)])}
    return subprocess.run(
        [sys.executable, "-m", "kazsocial.testing", "wharf.network"], cwd=ROOT, env=env,
        capture_output=True, check=False, timeout=900, text=True, encoding="utf-8",
        errors="replace",
    )


def test_a_module_with_a_global_table_and_typed_content_passes(tmp_path: Path) -> None:
    done = _wharf(tmp_path, "")
    out = done.stdout + done.stderr
    assert done.returncode == 0 and "No problems." in out, out[-5000:]
    assert "wharf_kinds" in out and "Deletion behaviour proved." in out, out[-5000:]


def test_a_global_table_the_runtime_could_write_is_refused(tmp_path: Path) -> None:
    done = _wharf(tmp_path, "grant insert on wharf_kinds to public;\n")
    out = done.stdout + done.stderr
    assert done.returncode == 1 and "wharf_kinds: a global table can be written" in out, out[-5000:]


# -- modules-15: another module's fault is a notice -----------------------------

def _one_bad_layer():
    return tuple(
        replace(item, manifest=replace(item.manifest, layer=5))
        if item.id == "networks.x" else item
        for item in find_builtin()
    )


def test_another_modules_fault_does_not_refuse_this_one() -> None:
    from kazsocial.testing.support import others_faults, shared_problems

    modules = _one_bad_layer()
    good = next(item for item in modules if item.id == "networks.whatsapp")
    bad = next(item for item in modules if item.id == "networks.x")
    assert not [item for item in shared_problems(good, modules) if "networks.x:" in item]
    assert [item for item in shared_problems(bad, modules) if item.startswith("networks.x:")]
    assert [item for item in others_faults((good,), modules) if "networks.x:" in item]
    assert not others_faults((bad,), modules)


# -- modules-16: a network's id ends in .network --------------------------------

def _network_named(tmp_path: Path, monkeypatch, package: str, network: str):
    monkeypatch.syspath_prepend(str(tmp_path))
    tree = SampleTree(tmp_path, package)
    tree.add(network, layer=6, files={"kinds.py": (
        "from kazsocial.kernel.i18n import Bilingual as B\n"
        "from kazsocial.kernel.registry import Declaration\n"
        f"NETWORKS = (Declaration('{network}', B('River', 'نهر')),)\n"
    )})
    return tree.modules()


def _suffix(found) -> list:
    return [item for item in found if getattr(item, "code", "") == "network_id_suffix"]


@pytest.mark.parametrize(("network", "refused"), [
    ("river.network", False), ("river.social", True),
])
def test_a_network_id_ends_in_network(tmp_path: Path, monkeypatch, network, refused) -> None:
    from kazsocial.kernel.gates import readiness_problems
    from kazsocial.testing.support import shared_problems

    modules = _network_named(tmp_path, monkeypatch, f"kx_r6b_{network[6:]}", network)
    assert bool(_suffix(readiness_problems(modules))) is refused
    everything = tuple(find_builtin()) + modules
    assert bool(_suffix(shared_problems(modules[0], everything))) is refused


def test_start_refuses_a_network_named_otherwise(tmp_path: Path, monkeypatch) -> None:
    from kazsocial import start
    from kazsocial.kernel import loader
    from kazsocial.modules.profiles.services.profiles import StartRefused

    modules = tuple(find_builtin()) + _network_named(
        tmp_path, monkeypatch, "kx_r6b_start", "river.social")
    monkeypatch.setattr(loader, "find_modules", lambda *a, **k: modules)
    with pytest.raises(StartRefused) as refused:
        run(start(None, None))
    assert ".network" in str(refused.value) and "river.social" in str(refused.value.__cause__)


# -- modules-17: the runner notices a file that was skipped whole ---------------

def _runner(tmp_path: Path, monkeypatch, second: str):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_one.py").write_text("def test_one():\n    pass\n", encoding="utf-8")
    (tests / "test_two.py").write_text(second, encoding="utf-8")
    runner = _load("kx_r6b_run_tests", ROOT / "scripts" / "run_tests.py")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    return runner


def test_the_runner_collects_a_whole_tree(tmp_path: Path, monkeypatch) -> None:
    runner = _runner(tmp_path, monkeypatch, (
        "import pytest\n\nclass TestTwo:\n    @pytest.mark.parametrize('a', ['x::[y'])\n"
        "    def test_two(self, a):\n        pass\n"))
    assert len(runner.collect()) == 2


@pytest.mark.parametrize("second", [
    "import pytest\npytest.skip('no', allow_module_level=True)\n\ndef test_two():\n    pass\n",
    "import pytest\npytest.importorskip('kx_not_installed')\n\ndef test_two():\n    pass\n",
    "def check_two():\n    pass\n",
    "def test_two():\n    pass\n\ntest_two.__test__ = False\n\ndef test_three():\n    pass\n",
])
def test_the_runner_stops_when_written_tests_are_not_collected(
    tmp_path: Path, monkeypatch, second: str,
) -> None:
    runner = _runner(tmp_path, monkeypatch, second)
    with pytest.raises(SystemExit) as stopped:
        runner.collect()
    assert "test_two.py" in str(stopped.value)


# -- the review of the repairs: generated columns in the placed row ---------------

_GENERATED = (
    "alter table {t} add column search tsvector not null"
    " generated always as (to_tsvector('simple', body)) stored;\n"
    "alter table {t} add column lowered text not null generated always as (lower(body)) stored;\n"
    "alter table {t} add column seq bigint not null generated always as identity;\n"
)


def _copied(tmp_path: Path, kind: str, extra_sql: str, rows: str = "") -> subprocess.CompletedProcess:
    """A copy of a starter with more SQL, run through the whole check."""
    copy = tmp_path / f"wharf-{kind}"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), kind, "wharf",
         "--title-ar", "رصيف", "--into", str(copy)],
        check=True, capture_output=True, cwd=ROOT,
    )
    package = copy / f"kazsocial_wharf_{kind}"
    sql = sorted((package / "migrations").glob("*.sql"))[-1]
    sql.write_text(sql.read_text(encoding="utf-8") + extra_sql, encoding="utf-8")
    if rows:
        fixtures = package / "fixtures.py"
        fixtures.write_text(
            fixtures.read_text(encoding="utf-8") + f"\nROWS = {rows}\n", encoding="utf-8")
    name = "wharf.network" if kind == "network" else "wharfch.channel"
    info = tmp_path / "site" / f"kazsocial_wharf_{kind}-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: kazsocial-wharf-{kind}\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(
        f"[kazsocial.modules]\n{name} = kazsocial_wharf_{kind}\n", encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1",
           "PYTHONPATH": os.pathsep.join([str(info.parent), str(copy)])}
    return subprocess.run(
        [sys.executable, "-m", "kazsocial.testing", name], cwd=ROOT, env=env,
        capture_output=True, check=False, timeout=900, text=True, encoding="utf-8",
        errors="replace",
    )


def test_a_network_with_required_generated_columns_passes(tmp_path: Path) -> None:
    done = _copied(tmp_path, "network", _GENERATED.format(t="wharf_notes") + (
        "alter table wharf_notes alter column external_id type varchar(32);\n"
        "alter table wharf_notes add unique (tenant_id, account_id, external_id);\n"))
    out = done.stdout + done.stderr
    assert done.returncode == 0 and "Deletion behaviour proved." in out, out[-5000:]


def test_a_channel_with_required_generated_columns_passes(tmp_path: Path) -> None:
    done = _copied(tmp_path, "channel", _GENERATED.format(t="wharfch_chats"))
    out = done.stdout + done.stderr
    assert done.returncode == 0 and "No problems." in out, out[-5000:]


def test_a_rows_value_for_a_generated_column_is_refused_by_name(tmp_path: Path) -> None:
    done = _copied(tmp_path, "channel", _GENERATED.format(t="wharfch_chats"),
                   '{"wharfch_chats": {"lowered": "made-up"}}')
    out = done.stdout + done.stderr
    assert done.returncode == 1, out[-5000:]
    assert "wharfch_chats.lowered is generated" in out, out[-5000:]


def test_a_quoted_column_is_refused_by_the_whole_check(tmp_path: Path) -> None:
    done = _copied(tmp_path, "network",
                   "alter table wharf_notes add column \"reply-text\" text not null default '';\n")
    out = done.stdout + done.stderr
    assert done.returncode == 1 and "wharf_notes.reply-text" in out, out[-5000:]
    assert "lower-case" in out, out[-5000:]


# -- the review: what the deletion proof writes ----------------------------------

_ONE = (("body", "text not null default ''", "''"),)


def test_a_rows_value_on_a_unique_column_is_not_written_twice(tmp_path: Path) -> None:
    sql = _copy_table((("permalink", "text", "null"),)) + (
        "create unique index on kx_copy (tenant_id, account_id, permalink);")
    found, _held = _prove(tmp_path, sql, {"kx_copy": {"permalink": "made-up-link"}})
    assert found == [], found


def test_a_unique_column_with_one_possible_value_is_named(tmp_path: Path) -> None:
    sql = _copy_table((("code", "text check (code is null or code like 'x%')", "null"),)) + (
        "create unique index on kx_copy (tenant_id, account_id, code);")
    found, _held = _prove(tmp_path, sql, {"kx_copy": {"code": "x-made-up"}})
    assert any("kx_copy.code" in item and "unique" in item for item in found), found


def test_a_quoted_column_is_named_and_never_passed_over(tmp_path: Path) -> None:
    sql = _copy_table((("flag", "int4", "null"),)) + (
        "alter table kx_copy add column \"reply-text\" text not null default '';")
    found, held = _prove(tmp_path, sql)
    assert held == ("reply-text",), held
    assert any("kx_copy.reply-text" in item and "lower-case" in item for item in found), found


def test_an_empty_generated_column_names_its_source(tmp_path: Path) -> None:
    sql = _copy_table((("payload", "jsonb", "null"),)) + (
        "alter table kx_copy add column title text"
        " generated always as (payload ->> 'text') stored;")
    found, _held = _prove(tmp_path, sql)
    said = "\n".join(found)
    assert "kx_copy.title" in said and "value for payload" in said, found
    found, _held = _prove(tmp_path, sql, {"kx_copy": {"payload": '{"text": "made-up"}'}})
    assert found == [], found


def test_a_generated_column_of_an_id_is_not_a_copy(tmp_path: Path) -> None:
    sql = _copy_table(_ONE) + (
        "alter table kx_copy add column draft_id uuid;\n"
        "alter table kx_copy add column draft_key text"
        " generated always as (coalesce(draft_id::text, '')) stored;")
    found, held = _prove(tmp_path, sql)
    assert found == [] and held == ("body",), (found, held)


@pytest.mark.parametrize(("declared", "value"), [
    ("varchar(32)", None),
    ("uuid", "00000000-0000-7000-8000-0000000000e1"),
])
def test_an_external_id_that_takes_no_made_up_id(tmp_path: Path, declared: str, value) -> None:
    sql = _copy_table(_ONE)
    if value is not None:
        # The trigger and the seed follow the column's type.
        sql = sql.replace("external_id text not null", "external_id uuid not null")
        sql = sql.replace("d.external_id = NEW.external_id", "d.external_id = NEW.external_id::text")
        sql = sql.replace("and external_id = NEW.external_id", "and external_id::text = NEW.external_id")
        sql = sql.replace("'seed'", f"'{value}'")
    else:
        sql = sql.replace("external_id text not null", "external_id varchar(32) not null")
    found, _held = _prove(tmp_path, sql)
    if value is None:
        assert found == [], found
    else:
        assert any("kx_copy.external_id" in item and "text" in item for item in found), found
        assert not any("fixtures.ROWS" in item for item in found), found


@pytest.mark.parametrize("base", ["text", "varchar(8)"])
def test_a_set_closed_by_a_domain_is_not_a_copy(tmp_path: Path, base: str) -> None:
    sql = _copy_table(_ONE) + (
        f"create domain kx_state as {base} check (value in ('open', 'closed'));\n"
        "alter table kx_copy add column state kx_state not null default 'open';")
    found, held = _prove(tmp_path, sql)
    assert found == [] and held == ("body",), (found, held)


# -- the review: definer writes to a global table --------------------------------

_BODIES = {
    "begin_atomic": "create function kx_w() returns void language sql security definer "
                    "begin atomic insert into kx_lookup (code) values ('a'); end;",
    "truncate": "create function kx_w() returns void language sql security definer "
                "as 'truncate kx_lookup';",
    "truncate_list": "create function kx_w() returns void language sql security definer "
                     "as 'truncate table kx_more, kx_lookup';",
    "merge": "create function kx_w() returns void language plpgsql security definer as $f$ "
             "begin merge into kx_lookup l using (select 'a' as code) s on l.code = s.code "
             "when not matched then insert (code) values (s.code); end $f$;",
    "quoted": "create function kx_w() returns void language sql security definer "
              "as 'insert into \"kx_lookup\" (code) values (''a'')';",
    "qualified": "create function kx_w() returns void language sql security definer "
                 "as 'update only \"public\".\"kx_lookup\" set code = code';",
    "other_schema": "create schema kx_other; create function kx_other.kx_w() returns void "
                    "language sql security definer as 'delete from public.kx_lookup';",
}


def _shared(monkeypatch, function: str) -> list:
    from kazsocial.testing import check as module_check
    from test_schema_postgres import apply_sql, fresh_schema

    def database(_name: str, statement: str) -> str:
        try:
            return apply_sql(statement)
        except AssertionError as exc:
            raise RuntimeError(str(exc)) from exc

    fresh_schema()
    apply_sql("drop schema if exists kx_other cascade;")
    apply_sql(
        f"do $$ begin if not exists (select 1 from pg_roles where rolname = "
        f"'{module_check._ROLE}') then create role {module_check._ROLE} nosuperuser; end if; "
        "end $$; create table kx_lookup (code text); create table kx_more (code text); "
        + function)
    monkeypatch.setattr(module_check, "_psql", database)
    monkeypatch.setitem(module_check._state, "tables", {"sample.network": {"kx_lookup"}})
    module = SimpleNamespace(
        id="sample.network", manifest=SimpleNamespace(global_tables=("kx_lookup",)))
    try:
        return module_check._shared_tables(module)
    finally:
        apply_sql("drop schema if exists kx_other cascade;")


@pytest.mark.parametrize("name", list(_BODIES))
def test_a_definer_function_that_writes_a_global_table_is_seen(monkeypatch, name: str) -> None:
    found = _shared(monkeypatch, _BODIES[name])
    assert any("kx_lookup: a global table can be written" in item.en for item in found), found


def test_a_definer_function_that_only_reads_passes(monkeypatch) -> None:
    assert _shared(monkeypatch, (
        "create function kx_w() returns bigint language sql security definer "
        "as 'select count(*) from kx_lookup';")) == []


# -- the review: the connection hint without a KeyError ----------------------------

def test_a_refusal_for_a_missing_reference_names_the_fixture(monkeypatch) -> None:
    base = _desk_channel(monkeypatch)

    class Refusing(base):
        async def send_card(self, ctx, connection, chat_id, card):
            from kazsocial.kernel.errors import RefusedBeforeEffect

            if not connection.secret_refs.get("app_token"):
                raise RefusedBeforeEffect("No token.", reason="no_token")

    said = "\n".join(_checked(Refusing, "send_card"))
    assert "RefusedBeforeEffect" in said and "fixtures.CONNECTION" in said, said
