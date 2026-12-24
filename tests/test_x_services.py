"""X services: every public method is one option and raises NotWired with its id."""

from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
import socket
import typing
from collections.abc import Coroutine
from typing import Any
from uuid import uuid4

import pytest

import kazsocial.modules.networks.x.services as x_services
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.options import Status
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
from kazsocial.modules.networks.x.options import OPTIONS
from kazsocial.kernel.base import Port

_PREFIX = "py:kazsocial.modules.networks.x.services."


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("X tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _modules() -> list[Any]:
    return [importlib.import_module(f"{x_services.__name__}.{m.name}")
            for m in pkgutil.iter_modules(x_services.__path__)]


def _service_classes() -> list[type]:
    out = []
    for module in _modules():
        for obj in vars(module).values():
            if inspect.isclass(obj) and obj.__module__ == module.__name__:
                out.append(obj)
    return out


def _methods(cls: type) -> list[str]:
    return [name for name, fn in vars(cls).items()
            if inspect.iscoroutinefunction(fn) and not name.startswith("_")]


def _build(cls: type) -> object:
    params = [p for p in inspect.signature(cls).parameters]
    return cls(*[None] * len(params))


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="test")


def _call(func: Any) -> Coroutine[Any, Any, Any]:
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
    try:
        coro.send(None)
    except BaseException as exc:  # noqa: BLE001 - the test inspects what was raised
        return exc
    finally:
        coro.close()
    return None


def _service_options() -> dict[str, str]:
    """``{anchor target: option id}`` for every option anchored to an X service method."""
    return {opt.anchor[len(_PREFIX):]: opt.id for opt in OPTIONS if opt.anchor.startswith(_PREFIX)}


def test_there_are_services_with_methods() -> None:
    classes = _service_classes()
    assert len(classes) >= 20
    assert sum(len(_methods(c)) for c in classes) >= 200


@pytest.mark.parametrize("cls", _service_classes(), ids=lambda c: c.__name__)
def test_every_service_method_raises_not_wired_with_its_own_option(cls: type) -> None:
    by_target = _service_options()
    wired = {
        opt.anchor[len(_PREFIX):] for opt in OPTIONS
        if opt.status is Status.WIRED and opt.anchor.startswith(_PREFIX)
    }
    service = _build(cls)
    module = cls.__module__.rsplit(".", 1)[1]
    for name in _methods(cls):
        target = f"{module}:{cls.__name__}.{name}"
        assert target in by_target, f"{target} has no option"
        params = list(inspect.signature(getattr(cls, name)).parameters)
        assert params[:2] == ["self", "ctx"], f"{target}: ctx must come first"
        if target in wired:
            continue
        exc = _raised(_call(getattr(service, name)))
        assert isinstance(exc, NotWired), f"{target} raised {exc!r}"
        assert exc.option_id == by_target[target], target


def test_every_service_option_names_a_real_method() -> None:
    targets = {f"{c.__module__.rsplit('.', 1)[1]}:{c.__name__}.{m}"
               for c in _service_classes() for m in _methods(c)}
    assert sorted(set(_service_options()) - targets) == []


def test_services_take_ports_never_adapters() -> None:
    for module in _modules():
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("kazsocial"):
                allowed = ("kazsocial.kernel", "kazsocial.ports", "kazsocial.services",
                           "kazsocial.modules.networks.x.services")
                module_port = node.module.startswith("kazsocial.modules.") and node.module.endswith(".ports")
                assert node.module.startswith(allowed) or module_port, (module.__name__, node.module)
    siblings = set(_service_classes())
    for cls in _service_classes():
        assert _non_port_params(cls, siblings) == [], cls.__name__


def _non_port_params(cls: type, siblings: set[type]) -> list[str]:
    """Constructor parameters that are neither a port contract nor a sibling X service."""
    out = []
    for name, kind in typing.get_type_hints(cls.__init__).items():
        if name == "return":
            continue
        if typing.get_args(kind):
            kind = next((item for item in typing.get_args(kind) if item is not type(None)), kind)
        home = getattr(kind, "__module__", "")
        module_port = home.startswith("kazsocial.modules.") and home.endswith(".ports")
        is_port = (inspect.isclass(kind) and issubclass(kind, Port)
                   and (home.startswith("kazsocial.ports.") or module_port))
        if not (is_port or kind in siblings):
            out.append(name)
    return out


class _TakesAnAdapter:
    """A service that wrongly takes an adapter and a plain value."""

    def __init__(self, api: XdkApiClient, retries: int) -> None:
        self._api = api
        self._retries = retries


def test_service_constructor_check_catches_an_adapter() -> None:
    # Negative control: an adapter (a Port subclass outside kazsocial.ports) and a plain value are caught.
    assert _non_port_params(_TakesAnAdapter, set()) == ["api", "retries"]
