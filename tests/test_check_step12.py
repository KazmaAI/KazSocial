"""Negative controls for the step 12 check. No Docker."""

from __future__ import annotations

import socket
from abc import abstractmethod

import pytest

from kazmax.kernel.base import Adapter, Port
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.options import Option, Status
from kazmax.options.gates import stub_problems
from kazmax.testing.check import ContainerExists, ensure_new_container, modules_under_check
from kazmax.modules.security.adapters.isolate import OutsideSocket, guard
from test_module_template import _copy, _load


def test_a_named_check_keeps_every_plugin_for_comparison() -> None:
    class _Module:
        def __init__(self, module_id: str) -> None:
            self.id = module_id

    plugins = (_Module("brook.network"), _Module("creek.network"))
    selected, compared = modules_under_check(plugins, ["creek.network"])  # type: ignore[arg-type]
    assert [item.id for item in selected] == ["creek.network"]
    assert [item.id for item in compared] == ["brook.network", "creek.network"]


def test_an_existing_container_name_is_not_removed() -> None:
    removed: list[str] = []
    with pytest.raises(ContainerExists, match="does not remove"):
        ensure_new_container("kazmax-module-check-taken", lambda _name: True)
    assert removed == []


def test_a_socket_to_another_address_is_refused() -> None:
    with guard():
        opened = socket.socket()
        try:
            with pytest.raises(OutsideSocket) as caught:
                opened.connect(("8.8.8.8", 9))
        finally:
            opened.close()
    assert caught.value.host == "8.8.8.8"


def test_loopback_passes_the_guard() -> None:
    """127.0.0.1 is allowed. Nothing is sent off the machine."""
    with guard():
        opened = socket.socket()
        try:
            with pytest.raises(OSError) as caught:
                opened.connect(("127.0.0.1", 1))
        finally:
            opened.close()
    assert not isinstance(caught.value, OutsideSocket)


def test_the_check_reports_an_outside_socket() -> None:
    class Probe(Port):
        @abstractmethod
        async def publish(self, ctx):
            """An outward call."""

    class Bad(Adapter, Probe):
        option_id = "core.sample"

        async def publish(self, ctx):
            del ctx
            socket.create_connection(("8.8.8.8", 9))

    opt = Option(
        "core.sample", "core", Bilingual("Sample", "عينة"),
        f"py:{Bad.__module__}:{Bad.__qualname__}", Status.STUB,
    )
    with guard():
        found = stub_problems([Bad], {"core.sample": opt})
    assert any("opened a socket to 8.8.8.8" in item for item in found), found


def test_a_literal_staff_code_is_refused(tmp_path) -> None:
    from kazmax.testing.channel import problems as channel_problems

    dest = tmp_path / "channel"
    _copy(dest, "channel", "brook")
    sim = dest / "kazmax_brook_channel" / "simulator.py"
    text = sim.read_text(encoding="utf-8")
    text = text.replace("code = uuid.uuid4().hex", 'code = "one-time"', 1)
    sim.write_text(text, encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.channel", "kazmax_brook_channel")
    found = channel_problems(module, installed)
    assert any("literal code" in item for item in found), found


def test_a_card_without_a_version_is_refused(tmp_path) -> None:
    from kazmax.testing.channel import problems as channel_problems

    dest = tmp_path / "channel"
    _copy(dest, "channel", "brook")
    sim = dest / "kazmax_brook_channel" / "simulator.py"
    text = sim.read_text(encoding="utf-8")
    text = text.replace(
        "def send_card(self, text: str, draft_id: str, version: str) -> None:",
        "def send_card(self, text: str) -> None:",
        1,
    )
    sim.write_text(text, encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.channel", "kazmax_brook_channel")
    found = channel_problems(module, installed)
    assert any("not bound to a draft" in item for item in found), found



