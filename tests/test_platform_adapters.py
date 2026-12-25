"""Platform ports and adapters: a stub builds with no arguments. A pure method answers.
Any other port method raises NotWired with its own option id. Every port has an adapter.
Every adapter is an option anchored to it. Checkers run on the real code and on broken samples.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
import pkgutil
from abc import abstractmethod
from types import ModuleType
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.options import Status
from kazsocial.options.registry import by_id
from kazsocial.options.areas.platform import OPTIONS
from kazsocial.kernel.base import Adapter, Port, is_tenantless
from kazsocial.options.gates import _marked_pure

#: The platform areas not yet moved into modules; each moved one is found among the modules below.
LEGACY_PORTS: tuple[str, ...] = ()
LEGACY_ADAPTERS: tuple[str, ...] = ()
#: The platform's modules: layers 1 and 2 (docs/08-modules.md), and scheduling, which left the platform area.
PLATFORM_MODULES = tuple(m for m in find_builtin() if m.manifest.layer <= 2 or m.manifest.id == "scheduling")
PORT_MODULES = (*(f"{m.package}.ports" for m in PLATFORM_MODULES),
                *(f"kazsocial.ports.{name}" for name in LEGACY_PORTS))
ADAPTER_PACKAGES = (*(f"{m.package}.adapters" for m in PLATFORM_MODULES if (m.path / "adapters").is_dir()),
                    *(f"kazsocial.adapters.{name}" for name in LEGACY_ADAPTERS))
BY_ID = by_id()


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="test")


def _modules() -> list[ModuleType]:
    out = []
    for pkg in ADAPTER_PACKAGES:
        root = importlib.import_module(pkg)
        out.append(root)
        out.extend(importlib.import_module(info.name)
                   for info in pkgutil.walk_packages(root.__path__, prefix=f"{pkg}."))
    return out


def _adapters() -> list[type[Adapter]]:
    found = []
    for mod in _modules():
        for obj in vars(mod).values():
            if inspect.isclass(obj) and issubclass(obj, Adapter) and obj.__module__ == mod.__name__:
                found.append(obj)
    return found


def _ports() -> list[type[Port]]:
    found = []
    for name in PORT_MODULES:
        mod = importlib.import_module(name)
        for obj in vars(mod).values():
            if inspect.isclass(obj) and issubclass(obj, Port) and obj.__module__ == mod.__name__:
                found.append(obj)
    return found


def _port_methods(cls: type) -> list[str]:
    names: set[str] = set()
    for base in cls.__mro__:
        if isinstance(base, type) and issubclass(base, Port) and base is not Port:
            names.update(getattr(base, "__abstractmethods__", ()))
    return sorted(names)


def stub_problems(cls: type[Adapter]) -> list[str]:
    """How *cls* breaks the stub rules; empty when it holds."""
    out: list[str] = []
    try:
        inst = cls()
    except Exception as exc:  # noqa: BLE001 - reported
        return [f"{cls.__name__}: does not build with no arguments ({type(exc).__name__})"]
    if not _port_methods(cls):
        out.append(f"{cls.__name__}: implements no port")
    for name in _port_methods(cls):
        method = getattr(inst, name)
        args, kwargs = [], {}
        for p in inspect.signature(method).parameters.values():
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
                args.append(_ctx() if p.name == "ctx" else None)
            elif p.kind is p.KEYWORD_ONLY and p.default is p.empty:
                kwargs[p.name] = None
        marked = _marked_pure(cls, name)
        if name in _RUNNING.get(cls.__name__, ()):
            continue
        try:
            result = asyncio.run(method(*args, **kwargs))
        except NotWired as exc:
            if marked:
                out.append(f"{cls.__name__}.{name}: a pure method raised NotWired")
                continue
            if exc.option_id != cls.option_id:
                out.append(f"{cls.__name__}.{name}: raised NotWired({exc.option_id})")
        except Exception as exc:  # noqa: BLE001 - reported
            out.append(f"{cls.__name__}.{name}: raised {type(exc).__name__}")
        else:
            if not marked:
                out.append(f"{cls.__name__}.{name}: returned instead of raising NotWired")
            elif name == "verify_webhook" and result is True:
                out.append(f"{cls.__name__}.{name}: accepted an empty webhook")
    return out


def method_problems(port: type[Port]) -> list[str]:
    out = []
    for name in sorted(port.__abstractmethods__):
        func = inspect.getattr_static(port, name)
        if not inspect.iscoroutinefunction(func):
            out.append(f"{port.__name__}.{name}: not async")
        params = list(inspect.signature(func).parameters.values())
        if not is_tenantless(func):
            if len(params) < 2 or params[1].name != "ctx" or params[1].annotation != "Context":
                out.append(f"{port.__name__}.{name}: ctx: Context is not first")
    return out


ADAPTERS = _adapters()
PORTS = _ports()
#: A wired adapter is proved by its own tests. A stub still raises NotWired.
STUBS = [cls for cls in ADAPTERS if BY_ID[cls.option_id].status is not Status.WIRED]
#: These run while the class option stays a stub: sealing is not built.
_RUNNING = {"PostgresAuditLog": frozenset({
    "append", "export", "head", "query", "verify_chain",
})}


def _running_bodies(cls: type) -> set[str]:
    found = set()
    for name in _port_methods(cls):
        body = inspect.getsource(getattr(cls, name)).rstrip().splitlines()[-1].strip()
        if body != "self._not_wired()":
            found.add(name)
    return found


def test_there_are_adapters_and_ports() -> None:
    assert len(ADAPTERS) > 100
    assert len(PORTS) > 40


@pytest.mark.parametrize("cls", STUBS, ids=lambda c: c.__name__)
def test_every_adapter_is_a_stub_raising_its_option(cls: type[Adapter]) -> None:
    assert stub_problems(cls) == []


@pytest.mark.parametrize("cls", ADAPTERS, ids=lambda c: c.__name__)
def test_every_adapter_is_its_options_anchor(cls: type[Adapter]) -> None:
    opt = BY_ID.get(cls.option_id)
    assert opt is not None, f"{cls.option_id} is not declared in the platform options"
    assert opt.anchor == f"py:{cls.__module__}:{cls.__qualname__}"


def test_adapter_option_ids_are_unique() -> None:
    ids = [cls.option_id for cls in ADAPTERS]
    assert len(ids) == len(set(ids))


def test_stub_constructors_and_bodies_are_the_adapters_own() -> None:
    for cls in ADAPTERS:
        assert "__init__" not in vars(cls), f"{cls.__name__} overrides the constructor"
        source = inspect.getsource(cls)
        assert "option_id = " in source
        running = _RUNNING.get(cls.__name__)
        if running is not None:
            assert _running_bodies(cls) == running, cls.__name__
        if BY_ID[cls.option_id].status is Status.WIRED:
            continue
        for name in _port_methods(cls):
            if name in (running or ()):
                continue
            body = inspect.getsource(getattr(cls, name)).rstrip().splitlines()[-1].strip()
            assert body == "self._not_wired()", f"{cls.__name__}.{name}: {body}"


def test_every_port_has_an_adapter() -> None:
    missing = [p.__name__ for p in PORTS if not any(issubclass(a, p) for a in ADAPTERS)]
    assert missing == []


def test_port_methods_are_async_and_tenant_first() -> None:
    assert [problem for port in PORTS for problem in method_problems(port)] == []


def test_the_stop_switch_is_not_redeclared_here() -> None:
    from kazsocial.modules.effects import ports as effects

    assert not hasattr(effects, "StopSwitchPort"), "the stop-all switch belongs to approvals' KillSwitchPort"


# -- negative controls -----------------------------------------------------------------------


class _ProbePort(Port):
    @abstractmethod
    async def act(self, ctx: Context, value: int) -> int:
        """A probe."""


class _ReturningAdapter(Adapter, _ProbePort):
    option_id = "storage.probe"

    async def act(self, ctx: Context, value: int) -> int:
        return 1


class _WrongIdAdapter(Adapter, _ProbePort):
    option_id = "storage.probe_two"

    async def act(self, ctx: Context, value: int) -> int:
        raise NotWired("storage.other")


class _SyncPort(Port):
    @abstractmethod
    def act(self, value: int) -> int:  # not async, no ctx
        """A broken probe."""


def test_negative_control_stub_checker_catches_a_returning_method() -> None:
    assert stub_problems(_ReturningAdapter) == ["_ReturningAdapter.act: returned instead of raising NotWired"]


def test_negative_control_stub_checker_catches_a_wrong_option_id() -> None:
    assert stub_problems(_WrongIdAdapter) == ["_WrongIdAdapter.act: raised NotWired(storage.other)"]


def test_negative_control_method_checker_catches_sync_and_missing_ctx() -> None:
    assert method_problems(_SyncPort) == [
        "_SyncPort.act: not async",
        "_SyncPort.act: ctx: Context is not first",
    ]
