"""Negative controls for the step 12 check. No Docker."""

from __future__ import annotations

import asyncio
import socket
import uuid
from abc import abstractmethod
from pathlib import Path

import pytest

from kazsocial.kernel.base import Adapter, Port
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.manifest import ModuleManifest
from kazsocial.kernel.options import Option, Status
from kazsocial.options.gates import stub_problems
from kazsocial.testing.check import (
    ContainerExists, Explained, _module_fixtures, ensure_new_container, modules_under_check,
)
from kazsocial.modules.security.adapters.isolate import OutsideSocket, guard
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
        ensure_new_container("kazsocial-module-check-taken", lambda _name: True)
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
    from kazsocial.testing.channel import problems as channel_problems

    dest = tmp_path / "channel"
    _copy(dest, "channel", "brook")
    sim = dest / "kazsocial_brook_channel" / "simulator.py"
    text = sim.read_text(encoding="utf-8")
    text = text.replace("code = uuid.uuid4().hex", 'code = "one-time"', 1)
    sim.write_text(text, encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brookch.channel", "kazsocial_brook_channel")
    found = channel_problems(module, installed)
    assert any("literal code" in item for item in found), found


def test_a_card_without_a_version_is_refused(tmp_path) -> None:
    from kazsocial.testing.channel import problems as channel_problems

    dest = tmp_path / "channel"
    _copy(dest, "channel", "brook")
    sim = dest / "kazsocial_brook_channel" / "simulator.py"
    text = sim.read_text(encoding="utf-8")
    text = text.replace(
        "self, text: str, draft_id: str, version: str, buttons: tuple[str, ...] = (),",
        "self, text: str,",
        1,
    )
    sim.write_text(text, encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brookch.channel", "kazsocial_brook_channel")
    found = channel_problems(module, installed)
    assert any("not bound to a draft" in item for item in found), found


def _loops() -> tuple[type[asyncio.AbstractEventLoop], ...]:
    kinds: list[type[asyncio.AbstractEventLoop]] = [asyncio.SelectorEventLoop]
    proactor = getattr(asyncio, "ProactorEventLoop", None)
    if proactor is not None:
        kinds.insert(0, proactor)
    return tuple(kinds)


def _run(loop_type: type[asyncio.AbstractEventLoop], coro: object) -> None:
    loop = loop_type()
    try:
        loop.run_until_complete(coro)  # type: ignore[arg-type]
    finally:
        loop.close()


async def _open(host: str) -> None:
    """Raise the guard's refusal at once. A timeout means the guard missed the path."""
    try:
        await asyncio.wait_for(asyncio.open_connection(host, 80), timeout=2)
    except TimeoutError:
        pytest.fail(f"{host} was not refused")
    pytest.fail(f"{host} connected")


@pytest.mark.parametrize("loop_type", _loops())
def test_asyncio_refuses_an_address_that_reaches_no_one(loop_type) -> None:
    with guard():
        with pytest.raises(OutsideSocket) as caught:
            _run(loop_type, _open("192.0.2.1"))
    assert caught.value.host == "192.0.2.1"


@pytest.mark.parametrize("loop_type", _loops())
def test_asyncio_refuses_a_host_name_before_dns(loop_type) -> None:
    seen: list[object] = []
    real = socket.getaddrinfo

    def spy(host: object, *args: object, **kwargs: object) -> list[object]:
        seen.append(host)
        return real(host, *args, **kwargs)  # type: ignore[arg-type]

    socket.getaddrinfo = spy  # type: ignore[assignment]
    try:
        with guard():
            with pytest.raises(OutsideSocket) as caught:
                _run(loop_type, _open("example.invalid"))
    finally:
        socket.getaddrinfo = real
    assert caught.value.host == "example.invalid"
    assert "example.invalid" not in seen


def test_name_lookup_of_another_host_is_refused() -> None:
    seen: list[object] = []
    real_addr = socket.getaddrinfo
    real_name = socket.gethostbyname

    def spy_addr(host: object, *args: object, **kwargs: object) -> list[object]:
        seen.append(host)
        return real_addr(host, *args, **kwargs)  # type: ignore[arg-type]

    def spy_name(host: object) -> str:
        seen.append(host)
        return real_name(host)  # type: ignore[arg-type]

    socket.getaddrinfo = spy_addr  # type: ignore[assignment]
    socket.gethostbyname = spy_name  # type: ignore[assignment]
    try:
        with guard():
            with pytest.raises(OutsideSocket) as looked:
                socket.getaddrinfo("example.invalid", 80)
            with pytest.raises(OutsideSocket) as named:
                socket.gethostbyname("example.invalid")
            found = socket.getaddrinfo("127.0.0.1", 1)
    finally:
        socket.getaddrinfo = real_addr
        socket.gethostbyname = real_name
    assert looked.value.host == "example.invalid"
    assert named.value.host == "example.invalid"
    assert "example.invalid" not in seen
    assert found[0][4][0] == "127.0.0.1"


def test_a_plain_socket_to_test_net_is_refused() -> None:
    with guard():
        opened = socket.socket()
        try:
            with pytest.raises(OutsideSocket) as caught:
                opened.connect(("192.0.2.1", 80))
        finally:
            opened.close()
    assert caught.value.host == "192.0.2.1"


@pytest.mark.parametrize("loop_type", _loops())
def test_httpx_refuses_an_address_that_reaches_no_one(loop_type) -> None:
    import httpx

    async def fetch() -> None:
        try:
            async with httpx.AsyncClient(timeout=2) as client:
                await asyncio.wait_for(client.get("http://192.0.2.1/"), timeout=2)
        except TimeoutError:
            pytest.fail("httpx was not refused")
        pytest.fail("httpx connected")

    with guard():
        with pytest.raises(OutsideSocket) as caught:
            _run(loop_type, fetch())
    assert caught.value.host == "192.0.2.1"


@pytest.mark.parametrize("loop_type", _loops())
def test_asyncio_loopback_still_connects(loop_type) -> None:
    async def once(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    async def attempt() -> None:
        server = await asyncio.start_server(once, "127.0.0.1", 0)
        sockets = server.sockets
        assert sockets is not None
        port = sockets[0].getsockname()[1]
        try:
            _reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            await writer.wait_closed()
        finally:
            server.close()
            await server.wait_closed()

    with guard():
        _run(loop_type, attempt())


_TABLES = {"sample_notes": ("id", "tenant_id", "body", "state")}


def _fixture_module(tmp_path: Path, monkeypatch, source: str | None) -> ModuleInfo:
    package = f"kx_rows_{uuid.uuid4().hex[:10]}"
    folder = tmp_path / package
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    if source is not None:
        (folder / "fixtures.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    manifest = ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    )
    return ModuleInfo(manifest, package, folder, builtin=False)


def test_no_fixtures_file_supplies_no_values(tmp_path: Path, monkeypatch) -> None:
    module = _fixture_module(tmp_path, monkeypatch, None)
    assert _module_fixtures(module, _TABLES) == {}


def test_a_declared_fixture_value_is_kept(tmp_path: Path, monkeypatch) -> None:
    module = _fixture_module(
        tmp_path, monkeypatch, 'ROWS = {"sample_notes": {"state": "alpha"}}\n')
    assert _module_fixtures(module, _TABLES) == {"sample_notes": {"state": "alpha"}}


@pytest.mark.parametrize("source", [
    'ROWS = ["sample_notes"]\n',
    'ROWS = {"sample_notes": ["body"]}\n',
    'ROWS = {"other_notes": {"body": "x"}}\n',
    'ROWS = {"sample_notes": {"nope": "x"}}\n',
])
def test_a_malformed_rows_is_refused(tmp_path: Path, monkeypatch, source: str) -> None:
    module = _fixture_module(tmp_path, monkeypatch, source)
    found = _module_fixtures(module, _TABLES)
    assert isinstance(found, Explained)
    assert found.en
    assert found.ar


def test_an_import_error_inside_fixtures_is_a_failure(tmp_path: Path, monkeypatch) -> None:
    """A missing name in fixtures.py is not 'no fixtures'."""
    module = _fixture_module(tmp_path, monkeypatch, "import kx_no_such_dependency\n")
    found = _module_fixtures(module, _TABLES)
    assert isinstance(found, Explained)
    assert "kx_no_such_dependency" in found.en
