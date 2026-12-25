"""X adapters: each is one option, builds with no arguments, and every port method says NotWired."""

from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
import socket
import textwrap
from collections.abc import Coroutine
from typing import Any
from uuid import uuid4

import pytest

import kazsocial.modules.networks.x.adapters as x_adapters
import kazsocial.modules.networks.x.ports as x_ports
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.options import Status
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.networks.x.options import OPTIONS
from kazsocial.kernel.base import Adapter, Port, is_tenantless

#: Every X adapter, by option id. A new adapter is added here and in the area file.
EXPECTED = {
    "x.api.client.xdk", "x.auth.oauth1", "x.auth.oauth2_pkce", "x.auth.app_bearer",
    "x.api.streams.v2",
    "x.api.webhooks.account_activity", "x.api.compliance.batch", "x.api.quota.ledger_postgres",
    "x.api.rate_limit.local", "x.api.rate_limit.shared", "x.api.capability.probe",
    "x.api.capability.declared", "x.api.chat.e2ee", "x.account.records.postgres",
    "x.workflow.records.postgres", "x.api.records.postgres", "x.sim.fake_x", "x.sim.replay",
    "x.sim.record", "x.sim.shadow", "x.sim.memory_records", "x.network",
}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("X tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _modules() -> list[Any]:
    return [importlib.import_module(f"{x_adapters.__name__}.{m.name}")
            for m in pkgutil.iter_modules(x_adapters.__path__)]


def _adapters() -> list[type[Adapter]]:
    out = []
    for module in _modules():
        for obj in vars(module).values():
            if inspect.isclass(obj) and issubclass(obj, Adapter) and obj.__module__ == module.__name__:
                out.append(obj)
    return out


def _ports() -> list[type[Port]]:
    return [obj for obj in vars(x_ports).values()
            if inspect.isclass(obj) and issubclass(obj, Port) and obj is not Port]


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="test")


def _call_with_placeholders(func: Any) -> Coroutine[Any, Any, Any]:
    """Call *func* with a context for ``ctx`` and None for every other required argument."""
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for name, param in inspect.signature(func).parameters.items():
        if param.default is not inspect.Parameter.empty:
            continue
        value = _ctx() if name == "ctx" else None
        if param.kind is inspect.Parameter.KEYWORD_ONLY:
            kwargs[name] = value
        else:
            args.append(value)
    return func(*args, **kwargs)


def _raised(coro: Coroutine[Any, Any, Any]) -> BaseException | None:
    """Run a stub coroutine's first step without an event loop; what it raised."""
    try:
        coro.send(None)
    except BaseException as exc:  # noqa: BLE001 - the test inspects what was raised
        return exc
    finally:
        coro.close()
    return None


def test_the_x_adapters_are_exactly_the_expected_ones() -> None:
    assert {cls.option_id for cls in _adapters()} == EXPECTED
    assert len(_adapters()) == len(EXPECTED), "two adapters share one option"


@pytest.mark.parametrize("cls", _adapters(), ids=lambda c: c.__name__)
def test_adapter_builds_with_no_arguments(cls: type[Adapter]) -> None:
    adapter = cls()
    assert adapter.config == {}
    # The client keeps its own pool, so it has a constructor. Every other stub does not.
    if cls.__name__ != "XdkApiClient":
        assert "__init__" not in vars(cls), "a stub keeps Adapter's own constructor"


_WIRED = {opt.id for opt in OPTIONS if opt.status is Status.WIRED}


@pytest.mark.parametrize(
    "cls", [c for c in _adapters() if c.option_id not in _WIRED], ids=lambda c: c.__name__,
)
def test_every_port_method_raises_not_wired_with_the_option_id(cls: type[Adapter]) -> None:
    adapter = cls()
    ports = [base for base in cls.__mro__ if issubclass(base, Port) and base is not Port]
    assert ports, f"{cls.__name__} implements no port"
    checked = 0
    for port in ports:
        for name in sorted(port.__abstractmethods__):
            method = getattr(adapter, name)
            assert inspect.iscoroutinefunction(method), f"{cls.__name__}.{name} is not async"
            assert is_tenantless(method) == is_tenantless(getattr(port, name)), f"{cls.__name__}.{name}"
            exc = _raised(_call_with_placeholders(method))
            assert isinstance(exc, NotWired), f"{cls.__name__}.{name} raised {exc!r}"
            assert exc.option_id == cls.option_id
            checked += 1
    assert checked > 0


def test_every_x_port_has_an_adapter() -> None:
    implemented = {base for cls in _adapters() for base in cls.__mro__}
    assert [p.__name__ for p in _ports() if p not in implemented] == []


def test_every_adapter_option_is_anchored_to_its_class() -> None:
    anchors = {opt.id: opt.anchor for opt in OPTIONS}
    for cls in _adapters():
        assert anchors.get(cls.option_id) == f"py:{cls.__module__}:{cls.__qualname__}", cls.__name__


#: Methods that run while ``x.api.client.xdk`` stays a stub. Every other method
#: of that class is still exactly ``self._not_wired()``.
_XDK_RUNNING = frozenset({
    "call", "close", "create_post", "reply_to_post", "delete_post", "get_post", "get_posts",
    "mentions", "dm_events", "send_dm", "get_user", "get_user_by_username", "me", "usage",
    "xdk_client",
})


def _stub_body(node: ast.AST) -> bool:
    body = getattr(node, "body", [])
    return (len(body) == 1 and isinstance(body[0], ast.Expr)
            and ast.unparse(body[0]) == "self._not_wired()")


def _impure_stubs(source: str, wired: set[str] | None = None) -> list[str]:
    """Methods of a module-level class whose body is anything but ``self._not_wired()``.

    A class nested in a method, such as the check's recording client, is not an
    adapter stub. ``XdkApiClient`` may run the methods named in ``_XDK_RUNNING``
    while its class option stays a stub.
    """
    out = []
    wired = wired or set()
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        # A private helper with no base is not an adapter stub.
        if node.name.startswith("_") and not node.bases:
            continue
        option_id = ""
        for item in node.body:
            if isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name) and target.id == "option_id" and isinstance(
                            item.value, ast.Constant):
                        option_id = str(item.value.value)
        if option_id in wired:
            continue
        allowed = _XDK_RUNNING if node.name == "XdkApiClient" else frozenset()
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name.startswith("_") and node.name == "XdkApiClient":
                    continue
                if item.name in allowed:
                    continue
                if not _stub_body(item):
                    out.append(f"{node.name}.{item.name}")
    return out


def test_the_xdk_client_runs_only_the_named_methods() -> None:
    """The class option stays a stub. These methods run; the rest do not."""
    import kazsocial.modules.networks.x.adapters.client_xdk as client_xdk

    running: set[str] = set()
    for node in ast.parse(inspect.getsource(client_xdk)).body:
        if not isinstance(node, ast.ClassDef) or node.name != "XdkApiClient":
            continue
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not _stub_body(item):
                if not item.name.startswith("_"):
                    running.add(item.name)
    assert running == _XDK_RUNNING


def test_adapter_stub_bodies_only_raise_not_wired() -> None:
    for module in _modules():
        assert _impure_stubs(inspect.getsource(module), _WIRED) == [], module.__name__


def test_impure_stub_check_catches_a_real_body() -> None:
    # Negative control: a stub that does work, or returns, is found.
    source = textwrap.dedent('''
        class A(Adapter, XApiPort):
            async def call(self, ctx):
                self._not_wired()

            async def me(self, ctx):
                return None

            async def get_user(self, ctx):
                print("x")
                self._not_wired()
    ''')
    assert _impure_stubs(source) == ["A.me", "A.get_user"]


def test_adapters_import_only_the_core_and_ports() -> None:
    for module in _modules():
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("kazsocial"):
                module_port = node.module.startswith("kazsocial.modules.") and node.module.endswith(".ports")
                assert node.module.startswith(("kazsocial.kernel", "kazsocial.ports")) or module_port, (
                    module.__name__, node.module)
            if isinstance(node, ast.Import):
                assert all(not a.name.startswith("kazsocial.adapters") for a in node.names), module.__name__
