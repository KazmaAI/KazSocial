"""An outside module passes the same check as a kazsocial.modules entry point.

Each negative breaks one claim of that check.
"""

from __future__ import annotations

import importlib
import inspect
import sys
import textwrap
from pathlib import Path

import pytest

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.loader import find_builtin, find_plugins
from kazsocial.modules.channels.ports import ChannelPort
from kazsocial.modules.conversations.ports import NetworkPort
from kazsocial.testing.channel import problems as channel_problems
from kazsocial.testing.network import problems as network_problems


class _Entry:
    def __init__(self, name: str, value: str) -> None:
        self.name = name
        self.value = value


_PURE_BODY = {
    "accept_challenge": "return None",
    "capabilities": (
        "return NetworkCapabilities(network=NetworkId('sample.network'), "
        "extras={'intake': 'polling'})"
    ),
    "check": "return (FloorVerdict('sample.floor.rule', False),)",
    "floors": (
        "from ..kinds import FLOORS\n"
        "        return tuple(NetworkFloor(item.id, item.title, ('sample.publish',)) "
        "for item in FLOORS)"
    ),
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
        params = []
        for p in inspect.signature(getattr(port, name)).parameters.values():
            if p.default is inspect.Parameter.empty:
                params.append(p.name)
            else:
                params.append(f"{p.name}={p.default!r}")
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
        from kazsocial.kernel.i18n import Bilingual as B
        from kazsocial.kernel.options import Option
        OPTIONS = (
            Option("sample.network", "sample.network", B("Sample", "عينة"),
                   "py:PKG.adapters.network:SampleNetwork"),
            Option("sample.floor.rule", "sample.network", B("One rule", "قاعدة واحدة"),
                   "py:PKG.kinds:FLOORS"),
        )
    """.replace("PKG", package)), encoding="utf-8")
    (folder / "kinds.py").write_text(textwrap.dedent(f"""\
        from kazsocial.kernel.context import Context
        from kazsocial.kernel.errors import not_wired
        from kazsocial.kernel.i18n import Bilingual as B
        from kazsocial.kernel.registry import Declaration
        async def on_network_deletion(ctx: Context, network: str, account: str,
                                external_id: str, kind: str, when: str):
            del ctx, network, account, external_id, kind, when
            not_wired("sample.deletion")
        NETWORKS = (Declaration("sample.network", B("Sample", "عينة")),)
        INTERACTION_KINDS = (Declaration("sample.private_note", B("A note", "ملاحظة")),)
        INTAKE = "{'webhook' if breakage.get('webhook') else 'polling'}"
        {floors}
    """), encoding="utf-8")
    forbidden = "import kazsocial.modules.networks.x.ports\n" if breakage.get("imports") else ""
    methods = _methods(
        NetworkPort,
        drop="publish" if breakage.get("missing") else "",
        extra="publish" if breakage.get("signature") else "",
        silent="publish" if breakage.get("silent") else "",
    )
    (folder / "adapters" / "network.py").write_text(
        "from kazsocial.kernel.base import Adapter\n"
        "from kazsocial.kernel.errors import not_wired\n"
        "from kazsocial.modules.conversations.ports import (\n"
        "    FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,\n"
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
            create function kazsocial_sample_on_network_deletion()
                returns trigger language plpgsql as $$ begin return NEW; end; $$;
            create trigger sample_network_deletions
                after insert or update of lifted_at on conv_network_deletions
                for each row execute function kazsocial_sample_on_network_deletion();
        """)
    else:
        trigger = textwrap.dedent("""\
            create function kazsocial_sample_on_network_deletion()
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
                for each row execute function kazsocial_sample_on_network_deletion();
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
        + "(tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check "
        + "(tenant_id = current_setting('kazsocial.tenant_id')::uuid);\n"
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


def test_a_plugin_that_claims_another_modules_action_is_refused(tmp_path: Path) -> None:
    """A network option that claims ``conversations.reply`` is a collision.

    The diagnostic names the owner and the claimant. The network check keeps
    it, and the same acceptance refuses to build the registries at start.
    """
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.registry import build_registries

    _network(tmp_path, "kx_claim_reply")
    options = tmp_path / "kx_claim_reply" / "options.py"
    text = options.read_text(encoding="utf-8")
    closing = ")\n"
    if not text.endswith(closing):
        raise AssertionError(text)
    options.write_text(
        text[: -len(closing)]
        + "    Option(\"sample.reply\", \"sample.network\", B(\"Reply\", \"رد\"),\n"
        + "           \"py:kx_claim_reply.adapters.network:SampleNetwork\",\n"
        + "           action=\"conversations.reply\"),\n"
        + closing,
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_claim_reply", "sample.network")
    found = network_problems(module, installed)
    assert any(
        "conversations.reply" in item
        and "owner=conversations" in item
        and "claimant=conversations,sample.network" in item
        for item in found
    ), found
    with pytest.raises(ConfigError) as caught:
        build_registries(installed)
    message = str(caught.value)
    assert "owner=conversations" in message and "claimant=conversations,sample.network" in message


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
        from kazsocial.kernel.i18n import Bilingual as B
        from kazsocial.kernel.options import Option
        OPTIONS = (
            Option("sample.channel", "sample.channel", B("Sample channel", "قناة عينة"),
                   "py:{package}.adapters.channel:SampleChannel"),
        )
    """), encoding="utf-8")
    methods = _methods(ChannelPort)
    (folder / "adapters" / "channel.py").write_text(
        "from kazsocial.kernel.base import Adapter\n"
        "from kazsocial.kernel.errors import not_wired\n"
        "from kazsocial.modules.channels.ports import ChannelPort\n"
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
        "(tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check "
        "(tenant_id = current_setting('kazsocial.tenant_id')::uuid);\n",
        encoding="utf-8",
    )
    (folder / "simulator.py").write_text(textwrap.dedent("""\
        class SampleSimulator:
            def __init__(self) -> None:
                self._codes: dict[str, str] = {}

            def send_card(self, text, draft_id, version, buttons=()):
                del text, buttons
                if not draft_id or not version:
                    raise ValueError("blank")

            def issue_code(self, member: str) -> str:
                code = "code-" + member
                self._codes[code] = member
                return code

            def redeem(self, code: str) -> str:
                return self._codes.pop(code)
    """), encoding="utf-8")


def test_an_outside_module_loads_beside_the_built_in_modules(tmp_path: Path) -> None:
    """The same loader and migration order install an outside network and channel.

    The network names storage because its table references tenants, and
    conversations because it references conv_accounts. Tenancy is already
    required by conversations, so the manifest does not name it again.
    """
    from kazsocial.modules.storage.services.migrations import discover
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
            select set_config('kazsocial.tenant_id', '{other}', true);
            do $$
            begin
                if (select count(*) from sample_notes) <> 0 then
                    raise exception 'notes-leaked';
                end if;
                if (select count(*) from sample_chats) <> 0 then
                    raise exception 'chats-leaked';
                end if;
            end $$;
            select set_config('kazsocial.tenant_id', '{tenant}', true);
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
        ("imports", "imports kazsocial.modules.networks.x.ports"),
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


def test_capabilities_intake_must_match_intake(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_caps")
    adapter = tmp_path / "kx_conf_caps" / "adapters" / "network.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(
            "{'intake': 'polling'}", "{'intake': 'stream'}", 1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_caps", "sample.network")
    found = network_problems(module, installed)
    assert any("does not match INTAKE" in item for item in found), found


def test_a_higher_layer_and_a_kernel_range_are_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_layer")
    manifest = tmp_path / "kx_conf_layer" / "module.toml"
    text = manifest.read_text(encoding="utf-8")
    text = text.replace("layer = 6", "layer = 4", 1)
    text = text.replace(
        'requires = ["storage", "conversations"]',
        'requires = ["storage", "conversations", "runtime"]',
        1,
    )
    manifest.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_layer", "sample.network")
    found = network_problems(module, installed)
    assert any("higher layer" in item for item in found), found

    manifest.write_text(
        text.replace('kernel = ">=0.1,<1"', 'kernel = ">=9"', 1),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_layer", "sample.network")
    found = network_problems(module, installed)
    assert any("needs kernel" in item for item in found), found


def test_a_frozen_fingerprint_and_a_missing_anchor_are_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_frozen")
    (tmp_path / "kx_conf_frozen" / "ports.py").write_text("VALUE = 1\n", encoding="utf-8")
    manifest = tmp_path / "kx_conf_frozen" / "module.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + 'contract = "frozen"\n'
        + 'contract_fingerprint = "0000000000000000000000000000000000000000000000000000000000000000"\n'
        + "contract_decision = 9\n",
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_frozen", "sample.network")
    found = network_problems(module, installed)
    assert any("frozen ports" in item for item in found), found

    options = tmp_path / "kx_conf_frozen" / "options.py"
    options.write_text(
        options.read_text(encoding="utf-8").replace(
            "py:kx_conf_frozen.adapters.network:SampleNetwork",
            "py:kx_conf_frozen.missing:Missing",
            1,
        ),
        encoding="utf-8",
    )
    for key in list(sys.modules):
        if key == "kx_conf_frozen" or key.startswith("kx_conf_frozen."):
            del sys.modules[key]
    importlib.invalidate_caches()
    module, installed = _load(tmp_path, "kx_conf_frozen", "sample.network")
    found = network_problems(module, installed)
    assert any("does not resolve" in item for item in found), found


def test_an_empty_receive_must_be_an_empty_tuple(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_recv")
    adapter = tmp_path / "kx_conf_recv" / "adapters" / "network.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace("return ()", "return ('made-up',)", 1),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_recv", "sample.network")
    found = network_problems(module, installed)
    assert any("did not return an empty tuple" in item for item in found), found


def test_a_synchronous_port_method_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_conf_sync")
    adapter = tmp_path / "kx_conf_sync" / "adapters" / "network.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace("async def publish(", "def publish(", 1),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_sync", "sample.network")
    found = network_problems(module, installed)
    assert any("is not async" in item for item in found), found


def test_a_channel_declares_no_network_kind_or_floor(tmp_path: Path) -> None:
    _channel(tmp_path, "kx_conf_staff")
    (tmp_path / "kx_conf_staff" / "kinds.py").write_text(textwrap.dedent("""\
        from kazsocial.kernel.i18n import Bilingual as B
        from kazsocial.kernel.registry import Declaration
        NETWORKS = (Declaration("sample.network", B("Sample", "عينة")),)
        INTERACTION_KINDS = (Declaration("sample.mention", B("A mention", "إشارة")),)
        FLOORS = (Declaration("sample.floor.rule", B("One rule", "قاعدة"), "A rule."),)
    """), encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_staff", "sample.channel")
    found = channel_problems(module, installed)
    assert any("declares a network id" in item for item in found), found
    assert any("declares an interaction kind" in item for item in found), found
    assert any("declares a floor" in item for item in found), found


def test_a_channel_that_also_implements_network_port_is_refused(tmp_path: Path) -> None:
    from kazsocial.testing.check import _kind

    _channel(tmp_path, "kx_conf_both")
    adapter = tmp_path / "kx_conf_both" / "adapters" / "channel.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.modules.channels.ports import ChannelPort\n",
        "from kazsocial.modules.channels.ports import ChannelPort\n"
        "from kazsocial.modules.conversations.ports import NetworkPort\n",
    )
    text = text.replace("(Adapter, ChannelPort)", "(Adapter, ChannelPort, NetworkPort)")
    adapter.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_both", "sample.channel")
    assert _kind(module) == "channel"
    found = channel_problems(module, installed)
    assert any("implements NetworkPort" in item for item in found), found


def _actions(root: Path, package: str, *, role: str = "in_reply_to", method: str = "reply",
             action: str = "conversations.reply", twice: bool = False) -> None:
    """Declare one action binding on the outside network."""
    kinds = root / package / "kinds.py"
    rows = f"('{action}', '{method}', '{role}'),"
    if twice:
        rows += "\n    " + rows
    kinds.write_text(
        kinds.read_text(encoding="utf-8") + "\nACTION_METHODS = (\n    " + rows + "\n)\n",
        encoding="utf-8",
    )


def _wire(root: Path, package: str) -> None:
    """Mark the network option wired, so a return is not a stub failure."""
    options = root / package / "options.py"
    text = options.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.kernel.options import Option\n",
        "from kazsocial.kernel.options import Option, Status\n",
    )
    text = text.replace(
        '"py:' + package + '.adapters.network:SampleNetwork"),',
        '"py:' + package + '.adapters.network:SampleNetwork", status=Status.WIRED),',
    )
    options.write_text(text, encoding="utf-8")


def _bodies(root: Path, package: str, fetch: str, reply: str) -> None:
    adapter = root / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def fetch_new(self, ctx, account_id, cursor):\n        not_wired(self.option_id)",
        "    async def fetch_new(self, ctx, account_id, cursor):\n" + fetch,
    )
    text = text.replace(
        "    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):\n"
        "        not_wired(self.option_id)",
        "    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):\n"
        + reply,
    )
    adapter.write_text(text, encoding="utf-8")


_OWN = """
class OwnPage:
    def __init__(self) -> None:
        self.items = ()
        self.cursor = ""
        self.outcome = "done"

class OwnCall:
    def __init__(self) -> None:
        self.outcome = "done"
        self.external_id = "1"
        self.detail = ""
"""

_PORT_FETCH = """        from kazsocial.modules.conversations.ports import FetchResult
        return FetchResult(())
"""

_PORT_REPLY = """        from datetime import datetime, timezone
        from uuid import uuid4
        from kazsocial.kernel.effects import EffectResult, Outcome
        if not permit.allows(
            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),
            datetime.now(timezone.utc),
        ):
            raise RuntimeError("the permit does not cover this call")
        return EffectResult(Outcome.DONE, uuid4())
"""

_OWN_FETCH = "        return OwnPage()\n"
_OWN_REPLY = "        return OwnCall()\n"


def test_a_malformed_action_role_is_refused(tmp_path: Path) -> None:
    """A role build_registry rejects must not leave the check clean."""
    _network(tmp_path, "kx_bind_role")
    _actions(tmp_path, "kx_bind_role", role="sideways")
    module, installed = _load(tmp_path, "kx_bind_role", "sample.network")
    found = network_problems(module, installed)
    assert any("ACTION_METHODS" in item for item in found), found


def test_a_network_id_without_its_adapter_is_refused(tmp_path: Path) -> None:
    """The runtime looks the adapter up by the network id, not a different option id."""
    _network(tmp_path, "kx_bind_id")
    kinds = tmp_path / "kx_bind_id" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8").replace(
            'Declaration("sample.network"', 'Declaration("sample.service"', 1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_bind_id", "sample.network")
    found = network_problems(module, installed)
    assert any("no adapter is reachable" in item for item in found), found


def test_an_action_bound_twice_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_bind_twice")
    _actions(tmp_path, "kx_bind_twice", twice=True)
    module, installed = _load(tmp_path, "kx_bind_twice", "sample.network")
    found = network_problems(module, installed)
    assert any("bound twice" in item for item in found), found


def test_an_advertised_action_without_a_binding_is_refused(tmp_path: Path) -> None:
    """An empty ACTION_METHODS does not cover an action the module declares."""
    _network(tmp_path, "kx_bind_empty")
    kinds = tmp_path / "kx_bind_empty" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nACTION_KINDS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n"
        + "PUBLIC_ACTIONS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n"
        + "ACTION_METHODS = ()\n",
        encoding="utf-8",
    )
    options = tmp_path / "kx_bind_empty" / "options.py"
    options.write_text(
        options.read_text(encoding="utf-8").replace(
            ")\n",
            "    Option(\"sample.publish\", \"sample.network\", B(\"Publish\", \"نشر\"),\n"
            "           \"py:kx_bind_empty.adapters.network:SampleNetwork\",\n"
            "           action=\"sample.publish\"),\n)\n",
            1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_bind_empty", "sample.network")
    found = network_problems(module, installed)
    assert any("sample.publish" in item and "no binding" in item for item in found), found


def test_a_reply_bound_to_a_person_is_refused(tmp_path: Path) -> None:
    """person and in_reply_to take the same number of arguments. They are not the same role.

    person passes a person id. reply's parameter is the post id.
    """
    _network(tmp_path, "kx_bind_person")
    _actions(tmp_path, "kx_bind_person", role="person")
    module, installed = _load(tmp_path, "kx_bind_person", "sample.network")
    found = network_problems(module, installed)
    assert any(
        "reply" in item and "does not match role" in item and "person" in item
        for item in found
    ), found


def test_a_publish_bound_to_an_external_id_is_refused(tmp_path: Path) -> None:
    """external and new take the same number of arguments. publish receives content, not an id."""
    _network(tmp_path, "kx_bind_external")
    kinds = tmp_path / "kx_bind_external" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nACTION_KINDS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n"
        + "PUBLIC_ACTIONS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n",
        encoding="utf-8",
    )
    options = tmp_path / "kx_bind_external" / "options.py"
    options.write_text(
        options.read_text(encoding="utf-8").replace(
            ")\n",
            "    Option(\"sample.publish\", \"sample.network\", B(\"Publish\", \"نشر\"),\n"
            "           \"py:kx_bind_external.adapters.network:SampleNetwork\",\n"
            "           action=\"sample.publish\"),\n)\n",
            1,
        ),
        encoding="utf-8",
    )
    _actions(tmp_path, "kx_bind_external", action="sample.publish", method="publish", role="external")
    module, installed = _load(tmp_path, "kx_bind_external", "sample.network")
    found = network_problems(module, installed)
    assert any(
        "publish" in item and "does not match role" in item and "external" in item
        for item in found
    ), found


@pytest.mark.parametrize("role", ["person", "conversation"])
def test_a_private_send_may_address_the_person_or_the_thread(tmp_path: Path, role: str) -> None:
    """The guide lets an adapter bind either role: X and Bluesky address a person."""
    name = f"kx_bind_private_{role}"
    _network(tmp_path, name)
    _actions(tmp_path, name, action="conversations.send_private", method="send_private", role=role)
    module, installed = _load(tmp_path, name, "sample.network")
    found = network_problems(module, installed)
    assert not any("does not match role" in item for item in found), found


@pytest.mark.parametrize(
    ("status", "anchor", "refused"),
    [
        ("STUB", "kinds:ACTION_KINDS", False),
        ("WIRED", "kinds:ACTION_KINDS", True),
        ("STUB", "adapters.network:SampleNetwork", True),
    ],
)
def test_only_an_action_declared_for_later_may_lack_a_binding(
    tmp_path: Path, status: str, anchor: str, refused: bool,
) -> None:
    """A stub anchored at its declaration offers no method yet. The others do."""
    name = f"kx_later_{status.lower()}_{anchor.split('.')[0].split(':')[0]}"
    _network(tmp_path, name)
    kinds = tmp_path / name / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nACTION_KINDS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n"
        + "PUBLIC_ACTIONS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n"
        + "ACTION_METHODS = ()\n",
        encoding="utf-8",
    )
    options = tmp_path / name / "options.py"
    options.write_text(
        "from kazsocial.kernel.options import Status\n"
        + options.read_text(encoding="utf-8").replace(
            ")\n",
            "    Option(\"sample.publish\", \"sample.network\", B(\"Publish\", \"نشر\"),\n"
            f"           \"py:{name}.{anchor}\", status=Status.{status},\n"
            "           action=\"sample.publish\"),\n)\n",
            1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, name, "sample.network")
    found = network_problems(module, installed)
    assert any("sample.publish has no binding" in item for item in found) is refused, found


def test_a_role_that_does_not_match_the_method_is_refused(tmp_path: Path) -> None:
    """in_reply_to passes the interaction id. publish does not take it."""
    _network(tmp_path, "kx_bind_sig")
    _actions(tmp_path, "kx_bind_sig", method="publish")
    module, installed = _load(tmp_path, "kx_bind_sig", "sample.network")
    found = network_problems(module, installed)
    assert any("does not match role" in item for item in found), found


def test_an_action_method_that_is_not_on_the_adapter_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_bind_missing")
    _actions(tmp_path, "kx_bind_missing", method="not_a_method")
    module, installed = _load(tmp_path, "kx_bind_missing", "sample.network")
    found = network_problems(module, installed)
    assert any("is not on the adapter" in item for item in found), found


def test_an_unknown_action_id_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_bind_action")
    _actions(tmp_path, "kx_bind_action", action="sample.not_an_action")
    module, installed = _load(tmp_path, "kx_bind_action", "sample.network")
    found = network_problems(module, installed)
    assert any("is not an action kind" in item for item in found), found


def test_capabilities_for_another_network_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_bind_caps")
    adapter = tmp_path / "kx_bind_caps" / "adapters" / "network.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(
            "NetworkId('sample.network')", "NetworkId('sample.other')", 1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_bind_caps", "sample.network")
    found = network_problems(module, installed)
    assert any("capabilities names" in item for item in found), found


def test_a_module_that_returns_its_own_result_type_is_refused(tmp_path: Path) -> None:
    """Mastodon returned MastodonPage and MastodonCall. The port types are required."""
    _network(tmp_path, "kx_bind_own")
    _wire(tmp_path, "kx_bind_own")
    _actions(tmp_path, "kx_bind_own")
    adapter = tmp_path / "kx_bind_own" / "adapters" / "network.py"
    adapter.write_text(adapter.read_text(encoding="utf-8").replace(
        "class SampleNetwork", _OWN + "class SampleNetwork", 1,
    ))
    _bodies(tmp_path, "kx_bind_own", _OWN_FETCH, _OWN_REPLY)
    module, installed = _load(tmp_path, "kx_bind_own", "sample.network")
    found = network_problems(module, installed)
    assert any("not FetchResult" in item for item in found), found
    assert any("not EffectResult" in item for item in found), found


def test_a_module_keyed_on_the_check_probe_is_refused(tmp_path: Path) -> None:
    """A module that answers the port type only for _Arg, or for one canned text, fails.

    The check calls with real port values, twice, and neither call is that probe.
    """
    _network(tmp_path, "kx_bind_probe")
    _wire(tmp_path, "kx_bind_probe")
    _actions(tmp_path, "kx_bind_probe")
    fetch = """        probe = type(ctx).__name__ == "_Arg" or cursor == "made-up"
        if probe:
            from kazsocial.modules.conversations.ports import FetchResult
            return FetchResult(())
        return OwnPage()
"""
    reply = """        text = getattr(content, "text", "")
        probe = type(content).__name__ == "_Arg" or text in {"made-up", "Hello from the harbour."}
        if probe:
            from uuid import uuid4
            from kazsocial.kernel.effects import EffectResult, Outcome
            return EffectResult(Outcome.DONE, uuid4())
        return OwnCall()
"""
    adapter = tmp_path / "kx_bind_probe" / "adapters" / "network.py"
    adapter.write_text(adapter.read_text(encoding="utf-8").replace(
        "class SampleNetwork", _OWN + "class SampleNetwork", 1,
    ))
    _bodies(tmp_path, "kx_bind_probe", fetch, reply)
    module, installed = _load(tmp_path, "kx_bind_probe", "sample.network")
    found = network_problems(module, installed)
    assert any("not FetchResult" in item for item in found), found
    assert any("not EffectResult" in item for item in found), found


def test_a_wired_method_that_raises_not_wired_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_wired_stub")
    _wire(tmp_path, "kx_wired_stub")
    module, installed = _load(tmp_path, "kx_wired_stub", "sample.network")
    found = network_problems(module, installed)
    assert any("a wired method raised NotWired" in item for item in found), found


def test_a_wired_reply_that_raises_for_its_own_action_is_refused(tmp_path: Path) -> None:
    """The probe calls reply as conversations.reply. The module's own action still has to finish.

    A method that is not wired may raise NotWired. This reply is wired, and it
    raises only when the permit names sample.reply.
    """
    package = "kx_wired_action"
    _network(tmp_path, package)
    _actions(tmp_path, package, action="sample.reply")
    kinds = tmp_path / package / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + '\nACTION_KINDS = (Declaration("sample.reply", B("Reply", "رد")),)\n'
        + 'PUBLIC_ACTIONS = (Declaration("sample.reply", B("Reply", "رد")),)\n',
        encoding="utf-8",
    )
    options = tmp_path / package / "options.py"
    text = options.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.kernel.options import Option\n",
        "from kazsocial.kernel.options import Option, Status\n",
    )
    text = text.replace(
        ")\n",
        "    Option(\"sample.reply\", \"sample.network\", B(\"Reply\", \"رد\"),\n"
        f"           \"py:{package}.adapters.network:SampleNetwork.reply\",\n"
        "           status=Status.WIRED, action=\"sample.reply\"),\n)\n",
        1,
    )
    options.write_text(text, encoding="utf-8")
    reply = (
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        if getattr(permit, \"action\", \"\") == \"sample.reply\":\n"
        "            raise RuntimeError(\"broke\")\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )
    # fetch_new stays unwired, so NotWired is still a complete answer for it.
    _bodies(tmp_path, package, "        not_wired(self.option_id)\n", reply)
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any(
        "sample.reply" in item and "reply" in item and "RuntimeError" in item
        for item in found
    ), found


def test_a_wired_card_that_returns_nothing_is_refused(tmp_path: Path) -> None:
    """A wired send_card has to return the port's sent message, with an external id."""
    package = "kx_wired_card"
    _channel(tmp_path, package)
    options = tmp_path / package / "options.py"
    text = options.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.kernel.options import Option\n",
        "from kazsocial.kernel.options import Option, Status\n",
    )
    text = text.replace(
        ")\n",
        "    Option(\"sample.send_card\", \"sample.channel\", B(\"Card\", \"بطاقة\"),\n"
        f"           \"py:{package}.adapters.channel:SampleChannel.send_card\",\n"
        "           status=Status.WIRED),\n)\n",
        1,
    )
    options.write_text(text, encoding="utf-8")
    adapter = tmp_path / package / "adapters" / "channel.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(
            "    async def send_card(self, ctx, connection, chat_id, card):\n"
            "        not_wired(self.option_id)",
            "    async def send_card(self, ctx, connection, chat_id, card):\n"
            "        return None",
            1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, package, "sample.channel")
    found = channel_problems(module, installed)
    assert any("send_card" in item and "SentMessage" in item for item in found), found


def test_a_wired_card_without_an_external_id_is_refused(tmp_path: Path) -> None:
    """A sent card the caller can see carries a non-empty external id."""
    package = "kx_wired_card_id"
    _channel(tmp_path, package)
    options = tmp_path / package / "options.py"
    text = options.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.kernel.options import Option\n",
        "from kazsocial.kernel.options import Option, Status\n",
    )
    text = text.replace(
        ")\n",
        "    Option(\"sample.send_card\", \"sample.channel\", B(\"Card\", \"بطاقة\"),\n"
        f"           \"py:{package}.adapters.channel:SampleChannel.send_card\",\n"
        "           status=Status.WIRED),\n)\n",
        1,
    )
    options.write_text(text, encoding="utf-8")
    adapter = tmp_path / package / "adapters" / "channel.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(
            "    async def send_card(self, ctx, connection, chat_id, card):\n"
            "        not_wired(self.option_id)",
            "    async def send_card(self, ctx, connection, chat_id, card):\n"
            "        from kazsocial.modules.channels.ports import SentMessage\n"
            "        return SentMessage(external_id=\"\", chat_id=\"harbour-chat\")",
            1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, package, "sample.channel")
    found = channel_problems(module, installed)
    assert any("send_card" in item and "external id" in item for item in found), found


def test_a_network_with_no_copy_needs_no_deletion_handler(tmp_path: Path) -> None:
    """No text, json or bytea means there is nothing for a deletion handler to clear.

    A table that still has a text column is refused without the handler.
    """
    package = "kx_no_copy"
    _network(tmp_path, package)
    sql_path = tmp_path / package / "migrations" / "0001_sample.sql"
    sql = sql_path.read_text(encoding="utf-8")
    sql = sql.replace("body text not null default '',\n", "seq integer not null default 0,\n")
    sql = sql.split("create function kazsocial_sample_on_network_deletion")[0]
    sql_path.write_text(sql, encoding="utf-8")
    kinds = tmp_path / package / "kinds.py"
    kinds_text = kinds.read_text(encoding="utf-8")
    kinds.write_text(
        kinds_text.split("async def on_network_deletion")[0]
        + "NETWORKS" + kinds_text.split("NETWORKS", 1)[1],
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert not any("on_network_deletion" in item or "conv_network_deletions" in item for item in found), found

    package = "kx_has_copy"
    _network(tmp_path, package)
    kinds = tmp_path / package / "kinds.py"
    kinds_text = kinds.read_text(encoding="utf-8")
    kinds.write_text(
        kinds_text.split("async def on_network_deletion")[0]
        + "NETWORKS" + kinds_text.split("NETWORKS", 1)[1],
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("no on_network_deletion" in item for item in found), found


def test_a_bad_permit_is_tried_when_the_call_does_not_complete(tmp_path: Path) -> None:
    """The five bad permits run even when the covering call does not finish.

    A method that returns REFUSED for its own action and DONE for any other
    permit used to skip the bad permits, so the acceptance was never seen.
    """
    package = "kx_permit_open"
    _network(tmp_path, package)
    _wire_methods(tmp_path, package, ("publish",))
    options = tmp_path / package / "options.py"
    options.write_text(
        options.read_text(encoding="utf-8").replace(
            "status=Status.WIRED),",
            'status=Status.WIRED, action="sample.publish"),',
            1,
        ),
        encoding="utf-8",
    )
    _actions(tmp_path, package, role="new", method="publish", action="sample.publish")
    kinds = tmp_path / package / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nACTION_KINDS = (Declaration(\"sample.publish\", B(\"Publish\", \"نشر\")),)\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    old = (
        "    async def publish(self, ctx, permit, account_id, content):\n"
        "        not_wired(self.option_id)"
    )
    new = (
        "    async def publish(self, ctx, permit, account_id, content):\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        if getattr(permit, 'action', '') != 'sample.publish':\n"
        "            return EffectResult(Outcome.DONE, account_id, external_id='accepted')\n"
        "        return EffectResult(Outcome.REFUSED, account_id)\n"
    )
    assert old in text
    adapter.write_text(text.replace(old, new, 1), encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("does not complete" in item for item in found), found
    assert any("accepted a permit that does not cover the call" in item for item in found), found


def test_a_wired_method_that_raises_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_wired_err")
    _wire_methods(tmp_path, "kx_wired_err", ("fetch_new",))
    _bodies(tmp_path, "kx_wired_err", '        raise RuntimeError("broke")\n', _PORT_REPLY)
    module, installed = _load(tmp_path, "kx_wired_err", "sample.network")
    found = network_problems(module, installed)
    assert any("a wired method raised RuntimeError" in item for item in found), found


def test_a_wired_verifier_that_rejects_every_request_is_refused(tmp_path: Path) -> None:
    """A wired verifier has to accept a signature its own module can show."""
    package = "kx_webhook_never"
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("verify_webhook" in item and "signed" in item for item in found), found


def test_a_module_owned_signed_webhook_passes(tmp_path: Path) -> None:
    """The module's fixture is accepted, and a changed body, secret or time is not."""
    package = "kx_webhook_owned"
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    (tmp_path / package / "fixtures.py").write_text(
        "import hashlib\n"
        "import hmac\n"
        "import json\n"
        "from datetime import datetime, timezone\n"
        "\n"
        "from kazsocial.modules.conversations.ports import (\n"
        "    NetworkId, ReceivedInteraction, Visibility,\n"
        ")\n"
        "\n"
        "_SECRET = \"harbour-secret\"\n"
        "_BODY = b'{\"id\": \"made-up-1\", \"text\": \"hello\"}'\n"
        "_TIME = \"1700000000\"\n"
        "_MAC = hmac.new(\n"
        "    _SECRET.encode(), _TIME.encode() + b\".\" + _BODY, hashlib.sha256,\n"
        ").hexdigest()\n"
        "SIGNED_WEBHOOK = {\n"
        "    \"secret\": _SECRET,\n"
        "    \"body\": _BODY,\n"
        "    \"timestamp\": _TIME,\n"
        "    \"headers\": {\"x-signature\": _MAC, \"x-timestamp\": _TIME},\n"
        "    \"external_id\": \"made-up-1\",\n"
        "}\n"
        "\n"
        "def accept(config, headers, body) -> bool:\n"
        "    stamp = str((headers or {}).get(\"x-timestamp\") or \"\")\n"
        "    try:\n"
        "        seen = int(stamp)\n"
        "        now = int(config.get(\"now\") or 0)\n"
        "    except (TypeError, ValueError):\n"
        "        return False\n"
        "    if abs(now - seen) > 300:\n"
        "        return False\n"
        "    from kazsocial.modules.conversations.ports import webhook_secret\n"
        "    secret = webhook_secret(config)\n"
        "    mac = hmac.new(\n"
        "        secret.encode(), stamp.encode() + b\".\" + bytes(body), hashlib.sha256,\n"
        "    ).hexdigest()\n"
        "    offered = str((headers or {}).get(\"x-signature\") or \"\")\n"
        "    if len(mac) != len(offered):\n"
        "        return False\n"
        "    return hmac.compare_digest(mac, offered)\n"
        "\n"
        "def event(body: bytes) -> ReceivedInteraction:\n"
        "    payload = json.loads(body.decode())\n"
        "    return ReceivedInteraction(\n"
        "        network=NetworkId(\"sample.network\"),\n"
        "        external_account_id=\"harbour-account\",\n"
        "        kind=\"sample.private_note\",\n"
        "        external_id=str(payload[\"id\"]),\n"
        "        external_user_id=\"person-harbour\",\n"
        "        occurred_at=datetime.now(timezone.utc),\n"
        "        visibility=Visibility.PUBLIC,\n"
        "        text=str(payload.get(\"text\") or \"\"),\n"
        "    )\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def verify_webhook(self, headers, body):\n        return False",
        "    async def verify_webhook(self, headers, body):\n"
        "        from ..fixtures import accept\n"
        "        return accept(self.config, headers, body)",
        1,
    )
    text = text.replace(
        "    async def receive(self, headers, body):\n        return ()",
        "    async def receive(self, headers, body):\n"
        "        from ..fixtures import event\n"
        "        return (event(body),)",
        1,
    )
    adapter.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert not any("verify_webhook" in item for item in found), found


def test_a_missing_timestamp_is_not_a_silent_pass(tmp_path: Path) -> None:
    """No timestamp and no page is not a weaker verifier that the check ignores."""
    package = "kx_webhook_notime"
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    (tmp_path / package / "fixtures.py").write_text(
        "_SECRET = 'harbour-secret'\n"
        "_BODY = b'{\"id\": \"made-up-1\"}'\n"
        "SIGNED_WEBHOOK = {\n"
        "    \"secret\": _SECRET,\n"
        "    \"body\": _BODY,\n"
        "    \"headers\": {\"x-signature\": \"00\"},\n"
        "}\n",
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("sends none" in item for item in found), found


def test_a_platform_that_sends_no_timestamp_skips_the_stale_case(tmp_path: Path) -> None:
    """GitHub signs the body and sends no time. The page is the statement."""
    import hashlib
    import hmac

    package = "kx_webhook_github"
    secret = "harbour-secret"
    body = b'{"id": "made-up-1"}'
    mac = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    (tmp_path / package / "fixtures.py").write_text(
        "import hashlib\n"
        "import hmac\n"
        "\n"
        f"_SECRET = {secret!r}\n"
        f"_BODY = {body!r}\n"
        "SIGNED_WEBHOOK = {\n"
        "    \"secret\": _SECRET,\n"
        "    \"wrong_secret\": \"harbour-other\",\n"
        "    \"body\": _BODY,\n"
        f"    \"headers\": {{\"x-hub-signature-256\": \"sha256={mac}\"}},\n"
        "    \"no_timestamp\": \"https://docs.github.com/en/webhooks/"
        "using-webhooks/validating-webhook-deliveries\",\n"
        "}\n"
        "\n"
        "def accept(config, headers, body) -> bool:\n"
        "    from kazsocial.modules.conversations.ports import webhook_secret\n"
        "    key = webhook_secret(config).encode()\n"
        "    if not key:\n"
        "        return False\n"
        "    digest = hmac.new(key, bytes(body), hashlib.sha256).hexdigest()\n"
        "    offered = str((headers or {}).get(\"x-hub-signature-256\") or \"\")\n"
        "    if not offered.startswith(\"sha256=\"):\n"
        "        return False\n"
        "    offered = offered[len(\"sha256=\"):]\n"
        "    if len(digest) != len(offered):\n"
        "        return False\n"
        "    return hmac.compare_digest(digest, offered)\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def verify_webhook(self, headers, body):\n        return False",
        "    async def verify_webhook(self, headers, body):\n"
        "        from ..fixtures import accept\n"
        "        return accept(self.config, headers, body)",
        1,
    )
    adapter.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert not any("verify_webhook" in item for item in found), found


def test_a_hex_key_is_not_proved_by_a_secret_that_will_not_decode(tmp_path: Path) -> None:
    """secret + \"x\" is not hex. A verifier that only rejects bad hex still passes.

    The wrong secret has to be hex as well, so the check sees a signature miss.
    """
    package = "kx_webhook_hex"
    secret = "ab" * 16
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    (tmp_path / package / "fixtures.py").write_text(
        f"_SECRET = {secret!r}\n"
        "_BODY = b'{\"id\": \"made-up-1\"}'\n"
        "_TIME = \"1700000000\"\n"
        "SIGNED_WEBHOOK = {\n"
        "    \"secret\": _SECRET,\n"
        "    \"body\": _BODY,\n"
        "    \"timestamp\": _TIME,\n"
        "    \"headers\": {\"x-signature\": \"00\", \"x-timestamp\": _TIME},\n"
        "}\n"
        "\n"
        "def accept(config, headers, body) -> bool:\n"
        "    from kazsocial.modules.conversations.ports import webhook_secret\n"
        "    secret = webhook_secret(config)\n"
        "    try:\n"
        "        bytes.fromhex(secret)\n"
        "    except ValueError:\n"
        "        return False\n"
        "    if not isinstance(body, (bytes, bytearray)) or body.endswith(b\" \"):\n"
        "        return False\n"
        "    try:\n"
        "        seen = int(str((headers or {}).get(\"x-timestamp\") or \"\"))\n"
        "        now = int(config.get(\"now\") or 0)\n"
        "    except (TypeError, ValueError):\n"
        "        return False\n"
        "    return abs(now - seen) <= 300\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def verify_webhook(self, headers, body):\n        return False",
        "    async def verify_webhook(self, headers, body):\n"
        "        from ..fixtures import accept\n"
        "        return accept(self.config, headers, body)",
        1,
    )
    adapter.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("wrong secret" in item for item in found), found


def test_a_shared_token_that_ignores_the_body_must_say_so(tmp_path: Path) -> None:
    """A token compared in a header does not bind the body. Silence is not enough."""
    package = "kx_webhook_token"
    _network(tmp_path, package, webhook=True)
    _wire_methods(tmp_path, package, ("verify_webhook",))
    (tmp_path / package / "fixtures.py").write_text(
        "_SECRET = \"harbour-token\"\n"
        "SIGNED_WEBHOOK = {\n"
        "    \"secret\": _SECRET,\n"
        "    \"wrong_secret\": \"harbour-other\",\n"
        "    \"body\": b'{\"id\": \"made-up-1\"}',\n"
        "    \"headers\": {\"x-token\": _SECRET},\n"
        "    \"no_timestamp\": \"https://core.telegram.org/bots/api#setwebhook\",\n"
        "}\n"
        "\n"
        "def accept(config, headers, body) -> bool:\n"
        "    del body\n"
        "    offered = str((headers or {}).get(\"x-token\") or \"\")\n"
        "    from kazsocial.modules.conversations.ports import webhook_secret\n"
        "    secret = webhook_secret(config)\n"
        "    return bool(secret) and offered == secret\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def verify_webhook(self, headers, body):\n        return False",
        "    async def verify_webhook(self, headers, body):\n"
        "        from ..fixtures import accept\n"
        "        return accept(self.config, headers, body)",
        1,
    )
    adapter.write_text(text, encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("altered" in item for item in found), found


def test_a_verifier_that_accepts_any_body_is_refused(tmp_path: Path) -> None:
    _network(tmp_path, "kx_webhook_open")
    adapter = tmp_path / "kx_webhook_open" / "adapters" / "network.py"
    adapter.write_text(
        adapter.read_text(encoding="utf-8").replace(
            "    async def verify_webhook(self, headers, body):\n        return False",
            "    async def verify_webhook(self, headers, body):\n        return bool(body)",
            1,
        ),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_webhook_open", "sample.network")
    found = network_problems(module, installed)
    assert any("accepted a webhook that was not signed" in item for item in found), found


def test_a_staff_module_without_a_simulator_is_refused(tmp_path: Path) -> None:
    _channel(tmp_path, "kx_no_sim")
    (tmp_path / "kx_no_sim" / "simulator.py").unlink()
    module, installed = _load(tmp_path, "kx_no_sim", "sample.channel")
    found = channel_problems(module, installed)
    assert any("no staff simulator" in item for item in found), found


def _wire_methods(root: Path, package: str, names: tuple[str, ...]) -> None:
    """Mark those methods wired. The class option stays a stub."""
    options = root / package / "options.py"
    text = options.read_text(encoding="utf-8")
    text = text.replace(
        "from kazsocial.kernel.options import Option\n",
        "from kazsocial.kernel.options import Option, Status\n",
    )
    extra = []
    for name in names:
        extra.append(
            f'    Option("sample.{name}", "sample.network", B("Sample", "عينة"),\n'
            f'           "py:{package}.adapters.network:SampleNetwork.{name}",\n'
            f'           status=Status.WIRED),'
        )
    text = text.replace("\n)\n", "\n" + "\n".join(extra) + "\n)\n", 1)
    options.write_text(text, encoding="utf-8")


def test_a_reply_refused_by_a_stricter_setting_is_not_a_fault(tmp_path: Path) -> None:
    """At the strictest setting an adapter that keeps it refuses. At the default it must finish."""
    from kazsocial.testing.binding import network_runtime_problems

    reply = (
        "        from kazsocial.kernel.errors import RefusedBeforeEffect\n"
        "        limit = await self.config['settings'].value(ctx, 'sample.reply.max_chars')\n"
        "        if len(content.text) > limit:\n"
        "            raise RefusedBeforeEffect('Too long. طويل.', reason='reply_too_long')\n"
    )
    for package, default in (("kx_strict_ok", 500), ("kx_strict_bad", 1)):
        _network(tmp_path, package)
        _wire_methods(tmp_path, package, ("fetch_new", "reply"))
        _actions(tmp_path, package)
        _bodies(tmp_path, package, _PORT_FETCH, reply + _PORT_REPLY)
        (tmp_path / package / "settings.py").write_text(
            "from types import SimpleNamespace\n"
            "from kazsocial.kernel.i18n import Bilingual\n"
            f"SETTINGS = (SimpleNamespace(id='sample.reply.max_chars', default={default}, "
            "title=Bilingual('Limit', 'حد'), "
            "minimum=1, maximum=500),)\n", encoding="utf-8",
        )
        module, installed = _load(tmp_path, package, "sample.network")
        found = network_runtime_problems(module, installed)
        if default == 500:
            assert found == [], found
        else:
            assert any("raised RefusedBeforeEffect" in item for item in found), found


def _private_body(address: str) -> str:
    """A private send that finishes only for *address*, and refuses a bad permit."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        if not permit.allows(\n"
        "            ctx.tenant_id, 'conversations.send_private', 'sample.network', "
        "str(account_id),\n"
        "            datetime.now(timezone.utc),\n"
        "        ):\n"
        "            return EffectResult(Outcome.REFUSED, uuid4(), detail='permit refused')\n"
        f"        if conversation_external_id != {address!r}:\n"
        "            return EffectResult(Outcome.REFUSED, uuid4(), detail='no recipient')\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )


def _addressed(root: Path, package: str, *, role: str, body: str, address: str | None):
    """Problems of a private sender. *address* is ``fixtures.ADDRESS`` when set."""
    _network(root, package)
    _wire_methods(root, package, ("fetch_new", "send_private"))
    _actions(
        root, package, role=role, method="send_private", action="conversations.send_private",
    )
    _bodies(root, package, _PORT_FETCH, "        not_wired(self.option_id)\n")
    adapter = root / package / "adapters" / "network.py"
    old = (
        "    async def send_private(self, ctx, permit, account_id, conversation_external_id, "
        "content):\n"
        "        not_wired(self.option_id)"
    )
    text = adapter.read_text(encoding="utf-8")
    assert old in text
    adapter.write_text(
        text.replace(
            old,
            "    async def send_private(self, ctx, permit, account_id, "
            "conversation_external_id, content):\n" + body,
            1,
        ),
        encoding="utf-8",
    )
    if address is not None:
        (root / package / "fixtures.py").write_text(f"ADDRESS = {address!r}\n", encoding="utf-8")
    module, installed = _load(root, package, "sample.network")
    return network_problems(module, installed)


@pytest.mark.parametrize(
    ("role", "declared", "sent"),
    [
        ("person", False, "person-harbour"),
        ("conversation", False, "thread-harbour"),
        ("person", True, "SA.1000000000000000001"),
        ("conversation", True, "SA.1000000000000000001"),
    ],
)
def test_the_check_sends_a_declared_address_and_the_harbour_one_otherwise(
    tmp_path: Path, role: str, declared: bool, sent: str,
) -> None:
    """No declaration keeps today's address. One declaration is what is sent."""
    found = _addressed(
        tmp_path, f"kx_addr_{role[:4]}_{int(declared)}", role=role,
        body=_private_body(sent), address="SA.1000000000000000001" if declared else None,
    )
    assert found == [], found


def test_a_declared_address_does_not_excuse_a_send_that_sends_nothing(tmp_path: Path) -> None:
    """Declaring an address does not let a send that sends nothing pass."""
    body = (
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        return EffectResult(Outcome.REFUSED, uuid4(), detail='no recipient')\n"
    )
    found = _addressed(
        tmp_path, "kx_addr_silent", role="person", body=body,
        address="SA.1000000000000000001",
    )
    assert any(
        "send_private" in item and "does not complete" in item for item in found
    ), found


def test_a_real_port_result_passes_the_binding(tmp_path: Path) -> None:
    _network(tmp_path, "kx_bind_real")
    _wire_methods(tmp_path, "kx_bind_real", ("fetch_new", "reply"))
    _actions(tmp_path, "kx_bind_real")
    _bodies(tmp_path, "kx_bind_real", _PORT_FETCH, _PORT_REPLY)
    module, installed = _load(tmp_path, "kx_bind_real", "sample.network")
    found = network_problems(module, installed)
    assert found == [], found


def test_a_module_returning_refused_for_a_bad_permit_passes(tmp_path: Path) -> None:
    """Returning EffectResult(Outcome.REFUSED, ...) is a valid refusal."""
    _network(tmp_path, "kx_bind_refused")
    _wire_methods(tmp_path, "kx_bind_refused", ("fetch_new", "reply"))
    _actions(tmp_path, "kx_bind_refused")
    reply = """        from datetime import datetime, timezone
        from uuid import uuid4
        from kazsocial.kernel.effects import EffectResult, Outcome
        if not permit.allows(
            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),
            datetime.now(timezone.utc),
        ):
            return EffectResult(Outcome.REFUSED, uuid4(), detail="permit refused")
        return EffectResult(Outcome.DONE, uuid4())
"""
    _bodies(tmp_path, "kx_bind_refused", _PORT_FETCH, reply)
    module, installed = _load(tmp_path, "kx_bind_refused", "sample.network")
    found = network_problems(module, installed)
    assert found == [], found


@pytest.mark.parametrize(
    ("ignored", "label"),
    [
        ("action", "wrong action"),
        ("network", "wrong network"),
        ("account", "wrong account"),
        ("tenant", "wrong tenant"),
        ("expiry", "expired"),
    ],
)
def test_a_module_ignoring_one_permit_check_is_refused(
    tmp_path: Path, ignored: str, label: str,
) -> None:
    """Each of action, network, account, tenant and expiry must be checked."""
    package = f"kx_bind_ign_{ignored}"
    _network(tmp_path, package)
    _wire_methods(tmp_path, package, ("fetch_new", "reply"))
    _actions(tmp_path, package)
    checks = {
        "action": 'permit.action == "conversations.reply"',
        "network": 'permit.network == "sample.network"',
        "account": "permit.account == str(account_id)",
        "tenant": "permit.tenant_id == ctx.tenant_id",
        "expiry": "permit.issued_at <= now < permit.expires_at",
    }
    cond = " and ".join(expr for key, expr in checks.items() if key != ignored)
    reply = (
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        now = datetime.now(timezone.utc)\n"
        f"        if not ({cond}):\n"
        '            return EffectResult(Outcome.REFUSED, uuid4(), detail="permit refused")\n'
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )
    _bodies(tmp_path, package, _PORT_FETCH, reply)
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    expected = f"reply accepted a permit that does not cover the call ({label})"
    assert any(expected in item for item in found), found


def test_a_method_that_raises_every_time_is_not_reported_as_accepting_a_bad_permit(
    tmp_path: Path,
) -> None:
    """A broken method fails as a raising wired method, not as a permit refusal issue."""
    _network(tmp_path, "kx_bind_always_err")
    _wire_methods(tmp_path, "kx_bind_always_err", ("fetch_new", "reply"))
    _actions(tmp_path, "kx_bind_always_err")
    _bodies(tmp_path, "kx_bind_always_err", _PORT_FETCH, '        raise RuntimeError("broke")\n')
    module, installed = _load(tmp_path, "kx_bind_always_err", "sample.network")
    found = network_problems(module, installed)
    assert any("a wired method raised RuntimeError" in item for item in found), found
    assert not any("accepted a permit that does not cover the call" in item for item in found), found


@pytest.mark.parametrize(("outcome", "value"), [("refused", "REFUSED"), ("unknown", "UNKNOWN")])
def test_an_action_that_never_completes_is_refused(
    tmp_path: Path, outcome: str, value: str,
) -> None:
    """A covering call that never returns DONE is named, and the bad permits still run.

    A result other than REFUSED on a bad permit is an acceptance. REFUSED is
    not. The incomplete call is still named, in English and Arabic.
    """
    from kazsocial.testing.check import explain

    package = f"kx_bind_never_{outcome}"
    _network(tmp_path, package)
    _wire_methods(tmp_path, package, ("fetch_new", "reply"))
    _actions(tmp_path, package)
    reply = (
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        f"        return EffectResult(Outcome.{value}, uuid4())\n"
    )
    _bodies(tmp_path, package, _PORT_FETCH, reply)
    module, installed = _load(tmp_path, package, "sample.network")
    found = network_problems(module, installed)
    assert any("does not complete against the check's stand-in client" in item
               for item in found), found
    accepted = any("accepted a permit" in item for item in found)
    if value == "REFUSED":
        assert not accepted, found
    else:
        assert accepted, found
    from kazsocial.kernel.diagnostics import note

    text = f"sample.network: reply does not complete against its own simulator ({outcome})"
    item = explain(note("does_not_complete_against_its_own_simulator", text))
    assert item.code == "does_not_complete_against_its_own_simulator"
    assert item.ar != "لا يطابق هذا العقد. راجع السطر الإنجليزي."
    assert item.do_ar


def test_a_channel_declares_its_own_capabilities(tmp_path: Path) -> None:
    """A channel package fills its capabilities; the central map is only a fallback."""
    from kazsocial.kernel.registry import build_registries
    from kazsocial.modules.channels.ports import Capability
    from kazsocial.modules.channels.services.desk import channel_capabilities

    _channel(tmp_path, "kx_conf_caps_channel")
    (tmp_path / "kx_conf_caps_channel" / "kinds.py").write_text(textwrap.dedent("""\
        from kazsocial.kernel.i18n import Bilingual as B
        from kazsocial.modules.channels.ports import Capability, ChannelCapability

        CHANNEL_CAPABILITIES = (
            ChannelCapability(
                "sample.capability.buttons", B("Buttons", "أزرار"), Capability.BUTTONS,
            ),
        )
    """), encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_caps_channel", "sample.channel")
    registries = build_registries(installed)
    assert registry_entry(registries, "sample.capability.buttons") == "sample.channel"
    assert Capability.BUTTONS in channel_capabilities(
        "sample.channel", registries, "sample.channel",
    )
    assert Capability.BUTTONS in channel_capabilities("channel.telegram")


def registry_entry(registries, entry_id: str) -> str:
    from kazsocial.kernel.registry import RegistryKind

    return registries.get(RegistryKind.CHANNEL_CAPABILITIES, entry_id).module


def test_a_required_argument_where_the_port_has_a_default_is_refused(tmp_path: Path) -> None:
    """The port defaults the argument. Requiring it breaks the port's callers."""
    _channel(tmp_path, "kx_conf_default")
    adapter = tmp_path / "kx_conf_default" / "adapters" / "channel.py"
    text = adapter.read_text(encoding="utf-8")
    line = next(row for row in text.splitlines() if row.startswith("    async def acknowledge("))
    assert "text=None" in line, line
    adapter.write_text(
        text.replace(line, line.replace("text=None", "text"), 1), encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_default", "sample.channel")
    found = channel_problems(module, installed)
    assert any("wrong port signature" in item for item in found), found


def test_a_changed_default_is_a_different_call_shape() -> None:
    """The same names with a different default accept a different call."""
    import abc

    from kazsocial.testing.support import port_method_problems

    class Port(abc.ABC):
        @abc.abstractmethod
        async def send(self, ctx, text="hello"):
            raise NotImplementedError

    class Adapter(Port):
        async def send(self, ctx, text="other"):
            return None

    found = port_method_problems(Adapter, Port)
    assert any("wrong port signature" in item for item in found), found


def test_a_keyword_only_parameter_is_a_different_call_shape() -> None:
    """A caller that passes the argument by position must still be accepted."""
    import abc

    from kazsocial.testing.support import port_method_problems

    class Port(abc.ABC):
        @abc.abstractmethod
        async def send(self, ctx, text):
            raise NotImplementedError

    class Adapter(Port):
        async def send(self, ctx, *, text):
            return None

    found = port_method_problems(Adapter, Port)
    assert any("wrong port signature" in item for item in found), found


def test_a_network_at_layer_7_is_refused(tmp_path: Path) -> None:
    """A network lives on layer 6. Layer 7 is the runtime."""
    _network(tmp_path, "kx_conf_layer")
    toml = tmp_path / "kx_conf_layer" / "module.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace("layer = 6", "layer = 7", 1), encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_layer", "sample.network")
    found = network_problems(module, installed)
    assert any("layer 6" in item and "sample.network" in item for item in found), found


def test_the_check_refuses_a_request_that_meets_the_stale_mark(tmp_path: Path) -> None:
    """The check uses the same request-window rule as startup."""
    _network(tmp_path, "kx_conf_window")
    adapter = tmp_path / "kx_conf_window" / "adapters" / "network.py"
    adapter.write_text(adapter.read_text(encoding="utf-8") + "\ntimeout_s = 60\n", encoding="utf-8")
    module, installed = _load(tmp_path, "kx_conf_window", "sample.network")
    found = network_problems(module, installed)
    assert any("stale mark" in item for item in found), found


def test_every_problem_of_a_broken_module_has_its_own_arabic(tmp_path: Path) -> None:
    """The Arabic diagnostic is a statement and a remedy, never the English line.

    The fallback «راجع السطر الإنجليزي» is not an answer. A problem the check
    can name has its own Arabic sentence and what to do.
    """
    from kazsocial.testing.check import explain

    _network(tmp_path, "kx_conf_arabic")
    kinds = tmp_path / "kx_conf_arabic" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nimport httpx\n"
        "from kazsocial.kernel.permit import Permit\n"
        "\n"
        "def _made():\n"
        "    return Permit()\n",
        encoding="utf-8",
    )
    adapter = tmp_path / "kx_conf_arabic" / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    old = "return tuple(NetworkFloor(item.id, item.title, ('sample.publish',)) for item in FLOORS)"
    assert old in text
    adapter.write_text(
        text.replace(old, "return tuple(FloorVerdict(item.id, False) for item in FLOORS)", 1),
        encoding="utf-8",
    )
    module, installed = _load(tmp_path, "kx_conf_arabic", "sample.network")
    found = network_problems(module, installed)
    assert any("outside packages only in adapters" in item for item in found), found
    assert any("did not return NetworkFloor" in item for item in found), found
    for problem in found:
        item = explain(problem)
        assert item.ar != "لا يطابق هذا العقد. راجع السطر الإنجليزي.", problem
        assert item.do_ar, problem
