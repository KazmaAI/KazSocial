"""The runtime builds adapters from installed modules and does not name a platform."""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, NotWired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import RegistryKind, registries_at_start
from kazsocial.modules.effects.ports import journal_reconciliation
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.registry import build_registry
from kazsocial.options.registry import all_options

ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE_NAME = re.compile(r"(?<![A-Za-z0-9_])(bluesky|slack)(?![A-Za-z0-9_])", re.IGNORECASE)
_CORE = (
    ROOT / "src" / "kazsocial" / "modules" / "runtime",
    ROOT / "src" / "kazsocial" / "modules" / "flows",
    ROOT / "src" / "kazsocial" / "modules" / "governor",
    ROOT / "src" / "kazsocial" / "modules" / "effects",
    ROOT / "src" / "kazsocial" / "modules" / "channels" / "services",
    ROOT / "src" / "kazsocial" / "kernel",
)


def example_names_in_the_core() -> list[str]:
    """bluesky or slack names in the runtime path. The rest of src/kazsocial is not this list.

    The built-in catalogue already declares a Slack channel stub, in
    channels/options.py, channels/slack, ui/features.py, security/ports.py,
    options/areas/people.py and options/gates.py. "src/kazsocial contains no
    slack name" is false. Weakening that sentence into a pass would hide
    a core edit. This list is the runtime module, flows, governor, effects,
    channels/services, the kernel and kazsocial/__init__.py. A hit is an
    identifier, a string or SQL. A docstring is included: those files must
    not name the examples at all.
    """
    found = []
    files = [ROOT / "src" / "kazsocial" / "__init__.py"]
    for folder in _CORE:
        files.extend(path for path in folder.rglob("*") if path.suffix in {".py", ".sql"})
    for path in files:
        text = path.read_text(encoding="utf-8")
        for match in _EXAMPLE_NAME.finditer(text):
            found.append(f"{path.relative_to(ROOT)}:{match.group(0)}")
    return found


def example_option_collisions() -> list[str]:
    """Example option ids that are already a built-in id."""
    builtin = {item.id for item in all_options()}
    collisions = []
    for folder, package in (
        (ROOT / "examples" / "bluesky", "kazsocial_bluesky_network"),
        (ROOT / "examples" / "slack", "kazsocial_slack_channel"),
    ):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
        module = __import__(f"{package}.options", fromlist=["OPTIONS"])
        for option in module.OPTIONS:
            if option.id in builtin:
                collisions.append(option.id)
    return collisions


def test_the_registry_binds_a_network_and_a_channel() -> None:
    """Installed modules become adapters. The reply action names a port method."""
    modules = find_modules()
    registries = registries_at_start(modules)
    registry = build_registry(modules, registries, {})
    network = registry.network("x.network")
    channel = registry.channel("channel.telegram")
    assert network.option_id == "x.network"
    assert channel.option_id == "channel.telegram"
    assert registry.binding("x.network", "conversations.reply") == ("reply", "in_reply_to")
    assert registry.binding("x.network", "conversations.send_private") == ("send_private", "person")
    assert registry.intake("x.network") == "polling"


def test_reconciliation_maps_done_refused_and_unknown() -> None:
    """One map: done happened, refused did not, unknown still cannot tell."""
    effect_id = new_id()
    done = journal_reconciliation(
        EffectResult(Outcome.DONE, effect_id, external_id="post-1"), checked_by="unit",
    )
    refused = journal_reconciliation(EffectResult(Outcome.REFUSED, effect_id), checked_by="unit")
    unknown = journal_reconciliation(EffectResult(Outcome.UNKNOWN, effect_id), checked_by="unit")
    assert done.happened is True and done.external_id == "post-1"
    assert refused.happened is False
    assert unknown.happened is None


def test_the_core_path_does_not_name_bluesky_or_slack() -> None:
    """The built-in catalogue already declares a Slack channel stub, so
    "src/kazsocial contains no slack name" is false and must not be weakened
    into a pass.

    This asserts the runtime module, flows, governor, effects,
    channels/services, the kernel and kazsocial/__init__.py contain no bluesky
    or slack name, as an identifier, a string or SQL. The examples' option
    ids do not collide with any built-in id.
    """
    assert example_names_in_the_core() == []
    assert example_option_collisions() == []


def test_binding_uses_an_outside_modules_own_package(tmp_path, monkeypatch) -> None:
    """A module that is not under kazsocial.modules still names its port method."""
    package = "kx_out_bind"
    folder = tmp_path / package
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    (folder / "kinds.py").write_text(
        "ACTION_METHODS = (('conversations.reply', 'reply', 'in_reply_to'),)\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    module = SimpleNamespace(id="outbind.network", package=package)

    class Registries:
        def get(self, kind, entry_id):
            assert kind is RegistryKind.NETWORKS
            assert entry_id == "outbind.network"
            return SimpleNamespace(module="outbind.network")

    missing = FlowService(None, registries=Registries())  # type: ignore[arg-type]
    with pytest.raises(ConfigError):
        missing._binding("outbind.network", "conversations.reply")
    bound = FlowService(None, registries=Registries(), modules=(module,))  # type: ignore[arg-type]
    assert bound._binding("outbind.network", "conversations.reply") == ("reply", "in_reply_to")


def test_stream_intake_is_unwired() -> None:
    """Stream is declared and raises NotWired. It does not open a connection."""

    class Accounts:
        async def get_account(self, ctx, account_id):
            del ctx, account_id

            class Account:
                network = "sample.network"
                id = "account"

            return Account()

    class Streams:
        def intake(self, network_id):
            del network_id
            return "stream"

        def network(self, network_id):
            del network_id
            raise AssertionError("stream intake must not ask for an adapter")

    host = Host(Streams(), Accounts(), None)
    with pytest.raises(NotWired) as caught:
        asyncio.run(host.poll(None, "account"))
    assert caught.value.option_id == "runtime.intake.stream"
