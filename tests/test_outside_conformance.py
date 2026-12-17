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
        requires = ["conversations"]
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
        def on_network_deletion(ctx: Context, network: str, account: str,
                                external_id: str, kind: str, when: str) -> None:
            del ctx, network, account, external_id, kind, when
            not_wired("sample.deletion")
        NETWORKS = (Declaration("sample.network", B("Sample", "عينة")),)
        INTERACTION_KINDS = (Declaration("sample.private_note", B("A note", "ملاحظة")),)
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
        "from kazmax.modules.conversations.ports import NetworkPort\n"
        + forbidden
        + "class SampleNetwork(Adapter, NetworkPort):\n"
        + "    option_id = \"sample.network\"\n"
        + methods + "\n",
        encoding="utf-8",
    )
    tenant = "" if breakage.get("tenant") else "    tenant_id uuid not null,\n"
    event = "update of lifted_at" if breakage.get("lifted") else "update"
    trigger = "" if breakage.get("trigger") else textwrap.dedent(f"""\
        create function kazmax_sample_on_network_deletion()
            returns trigger language plpgsql as $$ begin return NEW; end; $$;
        create trigger sample_network_deletions
            after insert or {event} on conv_network_deletions
            for each row execute function kazmax_sample_on_network_deletion();
    """)
    (folder / "migrations" / "0001_sample.sql").write_text(
        "create table sample_notes (\n"
        "    id uuid primary key,\n"
        + tenant
        + "    body text not null default ''\n"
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
        requires = ["channels"]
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
        "    tenant_id uuid not null,\n"
        "    body text not null default ''\n"
        ");\n"
        "alter table sample_chats enable row level security;\n"
        "alter table sample_chats force row level security;\n"
        "create policy sample_chats_tenant on sample_chats using "
        "(tenant_id = current_setting('kazmax.tenant_id')::uuid) with check "
        "(tenant_id = current_setting('kazmax.tenant_id')::uuid);\n",
        encoding="utf-8",
    )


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
