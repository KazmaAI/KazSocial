"""An outside module passes the same check as a kazmax.modules entry point.

Each negative breaks one claim of that check.
"""

from __future__ import annotations

import importlib
import inspect
import sys
import textwrap
from pathlib import Path

import pytest

from kazmax.kernel.errors import ConfigError
from kazmax.kernel.loader import find_builtin, find_plugins
from kazmax.modules.channels.ports import ChannelPort
from kazmax.modules.conversations.ports import NetworkPort
from kazmax.testing.channel import problems as channel_problems
from kazmax.testing.network import problems as network_problems


class _Entry:
    def __init__(self, name: str, value: str) -> None:
        self.name = name
        self.value = value


_PURE_BODY = {
    "accept_challenge": "return None",
    "capabilities": "return NetworkCapabilities(network=NetworkId('sample.network'))",
    "check": "return (FloorVerdict('sample.floor.rule', False),)",
    "floors": "return (FloorVerdict('sample.floor.rule', False),)",
    "handshake": "return None",
    "parse_webhook": "return ()",
    "receive": "return ()",
    "verify_webhook": "return False",
}


def _methods(port: type, *, drop: str = "", extra: str = "", silent: str = "") -> str:
    lines = []
    for name in sorted(port.__abstractmethods__):
        if name == drop:
            continue
        params = [p.name for p in inspect.signature(getattr(port, name)).parameters.values()]
        if name == extra:
            params.append("extra")
        lines.append(f"    async def {name}({', '.join(params)}):")
        if name == silent:
            lines.append("        return None")
        elif name in _PURE_BODY:
            lines.append("        " + _PURE_BODY[name])
        else:
            lines.append("        not_wired(self.option_id)")
    return "\n".join(lines)


def _network(root: Path, package: str, **breakage: object) -> None:
    folder = root / package
    (folder / "adapters").mkdir(parents=True)
    (folder / "migrations").mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "adapters" / "__init__.py").write_text("", encoding="utf-8")
    title_ar = "عينة" if not breakage.get("arabic") else "Sample"
    floor_id = "other.floor" if breakage.get("prefix") else "sample.floor.rule"
    floors = "" if breakage.get("no_floor") else (
        f'FLOORS = (Declaration("{floor_id}", B("One rule", "قاعدة واحدة"), "A stated rule."),)\n'
    )
    kind = "sample.private_note"
    if breakage.get("private"):
        kind = "sample.not_declared"
    (folder / "module.toml").write_text(textwrap.dedent(f"""\
        id = "sample.network"
        version = "0.1.0"
        title_en = "Sample"
        title_ar = "{title_ar}"
        layer = 6
        kernel = ">=0.1,<1"
        requires = ["storage", "conversations"]
        prefixes = ["sample."]
        table_prefixes = ["sample_"]
    """), encoding="utf-8")
    (folder / "options.py").write_text(textwrap.dedent("""\
        from kazmax.kernel.i18n import Bilingual as B
        from kazmax.kernel.options import Option
        OPTIONS = (
            Option("sample.network", "sample.network", B("Sample", "عينة"),
                   "py:PKG.adapters.network:SampleNetwork"),
            Option("sample.floor.rule", "sample.network", B("One rule", "قاعدة واحدة"),
                   "py:PKG.kinds:FLOORS"),
        )
    """.replace("PKG", package)), encoding="utf-8")
    (folder / "kinds.py").write_text(textwrap.dedent(f"""\
        from kazmax.kernel.context import Context
        from kazmax.kernel.errors import not_wired
        from kazmax.kernel.i18n import Bilingual as B
        from kazmax.kernel.registry import Declaration
        async def on_network_deletion(ctx: Context, network: str, account: str,
                                external_id: str, kind: str, when: str):
            del ctx, network, account, external_id, kind, when
            not_wired("sample.deletion")
        NETWORKS = (Declaration("sample.network", B("Sample", "عينة")),)
        INTERACTION_KINDS = (Declaration("sample.private_note", B("A note", "ملاحظة")),)
        INTAKE = "polling"
        {floors}
    """), encoding="utf-8")
    forbidden = "import kazmax.modules.networks.x.ports\n" if breakage.get("imports") else ""
    methods = _methods(
        NetworkPort,
        drop="publish" if breakage.get("missing") else "",
        extra="publish" if breakage.get("signature") else "",
        silent="publish" if breakage.get("silent") else "",
    )
    (folder / "adapters" / "network.py").write_text(
        "from kazmax.kernel.base import Adapter\n"
        "from kazmax.kernel.errors import not_wired\n"
        "from kazmax.modules.conversations.ports import (\n"
        "    FloorVerdict, NetworkCapabilities, NetworkId, NetworkPort,\n"
        ")\n"
        + forbidden
        + "class SampleNetwork(Adapter, NetworkPort):\n"
        + "    option_id = \"sample.network\"\n"
        + methods + "\n",
        encoding="utf-8",
    )
    tenant = "" if breakage.get("tenant") else (
        "    tenant_id uuid not null references tenants (id),\n"
    )
    account_fk = "" if breakage.get("tenant") else (
        "    foreign key (tenant_id, account_id)"
        " references conv_accounts (tenant_id, id),\n"
    )
    if breakage.get("trigger"):
        trigger = ""
    elif breakage.get("lifted"):
        trigger = textwrap.dedent("""\
            create function kazmax_sample_on_network_deletion()
                returns trigger language plpgsql as $$ begin return NEW; end; $$;
            create trigger sample_network_deletions
                after insert or update of lifted_at on conv_network_deletions
                for each row execute function kazmax_sample_on_network_deletion();
        """)
    else:
        trigger = textwrap.dedent("""\
            create function kazmax_sample_on_network_deletion()
                returns trigger language plpgsql as $$
            begin
                if TG_OP = 'UPDATE' and (NEW.lifted_at is not null
                   or OLD.lifted_at is null) then
                    return NEW;
                end if;
                update sample_notes
                    set body = '', cleared_at = now()
                    where tenant_id = NEW.tenant_id and account_id = NEW.account_id;
                return NEW;
            end $$;
            create trigger sample_network_deletions
                after insert or update of kind, lifted_at on conv_network_deletions
                for each row execute function kazmax_sample_on_network_deletion();
        """)
    (folder / "migrations" / "0001_sample.sql").write_text(
        "create table sample_notes (\n"
        "    id uuid primary key,\n"
        + tenant
        + "    account_id uuid not null,\n"
        + "    body text not null default '',\n"
        + "    cleared_at timestamptz,\n"
        + account_fk
        + "    unique (tenant_id, id)\n"
        + ");\n"
        + "alter table sample_notes enable row level security;\n"
        + "alter table sample_notes force row level security;\n"
        + "create policy sample_notes_tenant on sample_notes using "
        + "(tenant_id = current_setting('kazmax.tenant_id')::uuid) with check "
        + "(tenant_id = current_setting('kazmax.tenant_id')::uuid);\n"
        + f"insert into conv_private_kinds (id, kind) values "
        + f"('00000000-0000-7000-8000-0000000000e1', '{kind}');\n"
        + trigger,
        encoding="utf-8",
    )
    if breakage.get("record"):
        (folder / "ports.py").write_text(textwrap.dedent("""\
            from dataclasses import dataclass
            @dataclass
            class Note:
                \"\"\"``sample_notes``: a note.\"\"\"
                missing: str
        """), encoding="utf-8")


def _load(root: Path, package: str, module_id: str):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    importlib.invalidate_caches()
    found = find_plugins([_Entry(module_id, package)])
    return found[0], tuple(find_builtin()) + found


def test_a_reused_private_kind_uuid_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_uuid")
    sql = tmp_path / "kx_conf_uuid" / "migrations" / "0001_sample.sql"
    text = sql.read_text(encoding="utf-8")
    sql.write_text(
        text.replace(
            "00000000-0000-7000-8000-0000000000e1",
            "00000000-0000-7000-8000-0000000000c1",
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_uuid", "sample.network")
    found = network_problems(module, installed)
    assert any("private kind uuid" in item and "conversations" in item for item in found), found


def test_intake_must_be_polling_stream_or_webhook(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_intake")
    kinds = tmp_path / "kx_conf_intake" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8").replace('INTAKE = "polling"', 'INTAKE = "mail"'),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_intake", "sample.network")
    found = network_problems(module, installed)
    assert any("intake must be" in item for item in found), found


def test_an_outside_network_and_channel_pass(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_net")
    module, installed = _load(tmp_path, "kx_conf_net", "sample.network")
    assert network_problems(module, installed) == []
    _channel(tmp_path, "kx_conf_chan")
    channel, installed = _load(tmp_path, "kx_conf_chan", "sample.channel")
    assert channel_problems(channel, installed) == []


def _channel(root: Path, package: str) -> None:
    folder = root / package
    (folder / "adapters").mkdir(parents=True)
    (folder / "migrations").mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "adapters" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "module.toml").write_text(textwrap.dedent("""\
        id = "sample.channel"
        version = "0.1.0"
        title_en = "Sample channel"
        title_ar = "قناة عينة"
        layer = 6
        kernel = ">=0.1,<1"
        requires = ["storage", "channels"]
        prefixes = ["sample."]
        table_prefixes = ["sample_"]
    """), encoding="utf-8")
    (folder / "options.py").write_text(textwrap.dedent(f"""\
        from kazmax.kernel.i18n import Bilingual as B
        from kazmax.kernel.options import Option
        OPTIONS = (
            Option("sample.channel", "sample.channel", B("Sample channel", "قناة عينة"),
                   "py:{package}.adapters.channel:SampleChannel"),
        )
    """), encoding="utf-8")
    methods = _methods(ChannelPort)
    (folder / "adapters" / "channel.py").write_text(
        "from kazmax.kernel.base import Adapter\n"
        "from kazmax.kernel.errors import not_wired\n"
        "from kazmax.modules.channels.ports import ChannelPort\n"
        "class SampleChannel(Adapter, ChannelPort):\n"
        "    option_id = \"sample.channel\"\n"
        + methods + "\n",
        encoding="utf-8",
    )
    (folder / "migrations" / "0001_sample.sql").write_text(
        "create table sample_chats (\n"
        "    id uuid primary key,\n"
        "    tenant_id uuid not null references tenants (id),\n"
        "    body text not null default '',\n"
        "    unique (tenant_id, id)\n"
        ");\n"
        "alter table sample_chats enable row level security;\n"
        "alter table sample_chats force row level security;\n"
        "create policy sample_chats_tenant on sample_chats using "
        "(tenant_id = current_setting('kazmax.tenant_id')::uuid) with check "
        "(tenant_id = current_setting('kazmax.tenant_id')::uuid);\n",
        encoding="utf-8",
    )


def test_an_outside_module_loads_beside_the_built_in_modules(tmp_path: Path) -> None:
    """The same loader and migration order install an outside network and channel.

    The network names storage because its table references tenants, and
    conversations because it references conv_accounts. Tenancy is already
    required by conversations, so the manifest does not name it again.
    """
    from kazmax.modules.storage.services.migrations import discover
    from tests.test_schema_postgres import _FIXTURE, _script, apply_sql, fresh_schema

    _network(tmp_path, "kx_live_net")
    _channel(tmp_path, "kx_live_chan")
    if str(tmp_path) not in sys.path:
        sys.path.insert(0, str(tmp_path))
    importlib.invalidate_caches()
    found = find_plugins([
        _Entry("sample.network", "kx_live_net"),
        _Entry("sample.channel", "kx_live_chan"),
    ])
    installed = tuple(find_builtin()) + tuple(found)
    files = discover(modules=installed)
    sources = {item.source for item in files}
    assert "sample.network" in sources and "sample.channel" in sources
    fresh_schema()
    for migration in files:
        apply_sql(migration.path.read_text(encoding="utf-8"))
    apply_sql("drop role if exists kx_rls_probe;")
    apply_sql("create role kx_rls_probe nosuperuser nobypassrls;")
    try:
        account = "00000000-0000-7000-8000-0000000006a0"
        note = "00000000-0000-7000-8000-0000000006a1"
        talk = "00000000-0000-7000-8000-0000000006a2"
        deletion = "00000000-0000-7000-8000-0000000006a3"
        chat = "00000000-0000-7000-8000-0000000006a4"
        tenant = "00000000-0000-7000-8000-000000000010"
        other = "00000000-0000-7000-8000-000000000099"
        result = _script(_FIXTURE + f"""
            insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                       handle, connected_at)
                values ('{account}', '{tenant}', '00000000-0000-7000-8000-000000000011',
                        'sample.network', 'outside', 'out', now());
            insert into sample_notes (id, tenant_id, account_id, body)
                values ('{note}', '{tenant}', '{account}', 'kept');
            insert into sample_chats (id, tenant_id, body)
                values ('{chat}', '{tenant}', 'chat');
            insert into conv_interactions (id, tenant_id, account_id, network, kind,
                                           external_id, visibility, occurred_at, received_at)
                values ('{talk}', '{tenant}', '{account}', 'sample.network',
                        'sample.private_note', 'out-note', 'private', now(), now());
            insert into conv_network_deletions (id, tenant_id, account_id, external_id,
                                                subject, kind, network_at)
                values ('{deletion}', '{tenant}', '{account}', 'out-post', 'content',
                        'deleted', now());
            grant usage on schema public to kx_rls_probe;
            grant select on sample_notes, sample_chats to kx_rls_probe;
            set role kx_rls_probe;
            select set_config('kazmax.tenant_id', '{other}', true);
            do $$
            begin
                if (select count(*) from sample_notes) <> 0 then
                    raise exception 'notes-leaked';
                end if;
                if (select count(*) from sample_chats) <> 0 then
                    raise exception 'chats-leaked';
                end if;
            end $$;
            select set_config('kazmax.tenant_id', '{tenant}', true);
            do $$
            begin
                if (select count(*) from sample_notes) <> 1 then
                    raise exception 'notes-hidden';
                end if;
                if (select count(*) from sample_chats) <> 1 then
                    raise exception 'chats-hidden';
                end if;
            end $$;
            reset role;
            select case
                when (select body from sample_notes where id = '{note}') <> ''
                    then 'trigger-missed'
                when (select cleared_at from sample_notes where id = '{note}') is null
                    then 'trigger-missed'
                when (select count(*) from conv_interactions where id = '{talk}') <> 1
                    then 'interaction-missing'
                else 'ok' end;
        """)
        assert result == "ok"
    finally:
        apply_sql("drop role if exists kx_rls_probe;")


def test_each_claimed_check_has_a_negative(tmp_path: Path) -> None:
    cases = (
        ("arabic", "different Arabic"),
        ("prefix", "not under its prefixes"),
        ("no_floor", "no floors"),
        ("missing", "missing port method"),
        ("signature", "wrong port signature"),
        ("tenant", "no 'tenant_id uuid not null'"),
        ("trigger", "no SQL trigger on conv_network_deletions"),
        ("lifted", "deletion trigger does not fire on kind"),
        ("private", "is not an interaction kind"),
        ("record", "has no column"),
        ("imports", "imports kazmax.modules.networks.x.ports"),
        ("silent", "returned instead of raising NotWired"),
    )
    for name, needle in cases:
        package = "neg_" + name
        _network(tmp_path, package, **{name: True})
        if name == "arabic":
            with pytest.raises(ConfigError, match="Arabic"):
                _load(tmp_path, package, "sample.network")
            continue
        module, installed = _load(tmp_path, package, "sample.network")
        found = network_problems(module, installed)
        assert any(needle in item for item in found), (name, found)
