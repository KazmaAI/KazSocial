"""The intelligence part's ports, adapters and services hold to the contracts.

* every port method is async and takes ``ctx`` first;
* every port has an adapter, every adapter is its own option;
* every adapter builds with no arguments and raises ``NotWired`` with its id;
* every service and evaluation method takes ``ctx`` first and raises ``NotWired``
  with a declared id, and every option anchored to such a method is the one it raises.

No network, no database, no outside service.
"""

from __future__ import annotations

import asyncio
import dataclasses
import importlib
import importlib.util
import inspect
from collections.abc import Iterable
from types import ModuleType

import pytest
from conftest import INTELLIGENCE_MODULES, contract_module, intelligence_options

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, not_wired
from kazsocial.kernel.options import Status
from kazsocial.options import gates
from kazsocial.testing.permits import _permit_for_check
from kazsocial.options.anchors import resolve_py
from kazsocial.kernel.base import Adapter, Port

PORT_MODULES = ("agent", "behaviour", "memory", "knowledge", "models", "tools", "moderation", "analytics",
                "evals")
ADAPTER_PACKAGES = ("models", "tools", "memory", "knowledge", "moderation", "analytics")
SERVICE_PACKAGES = ("agent", "behaviour", "memory", "knowledge", "moderation", "analytics")
#: The intelligence options, with those that moved into the intelligence modules.
OPTIONS = intelligence_options()
BY_ID = {opt.id: opt for opt in OPTIONS}


def _modules(prefix: str, names: Iterable[str]) -> list[ModuleType]:
    """The legacy packages still present, then the same kind of package of every intelligence module."""
    out: list[ModuleType] = []
    for name in names:
        if importlib.util.find_spec(f"{prefix}.{name}") is not None:
            out.extend(gates.import_all(f"{prefix}.{name}"))
    kind = prefix.rsplit(".", 1)[1]
    for module in INTELLIGENCE_MODULES:
        if importlib.util.find_spec(f"kazsocial.modules.{module}.{kind}") is not None:
            out.extend(gates.import_all(f"kazsocial.modules.{module}.{kind}"))
    return out


@pytest.fixture(scope="module")
def ports() -> list[type[Port]]:
    return gates.port_classes([importlib.import_module(contract_module(m)) for m in PORT_MODULES])


@pytest.fixture(scope="module")
def adapters() -> list[type[Adapter]]:
    return gates.adapter_classes(_modules("kazsocial.adapters", ADAPTER_PACKAGES))


@pytest.fixture(scope="module")
def service_modules() -> list[ModuleType]:
    return _modules("kazsocial.services", SERVICE_PACKAGES)


# -- ports and adapters ------------------------------------------------------

def test_port_methods_are_async_and_take_ctx(ports) -> None:
    assert len(ports) >= 50
    assert gates.port_method_problems(ports) == []


def test_every_port_has_an_adapter_here(ports, adapters) -> None:
    assert gates.ports_without_adapter(ports, adapters) == []


def test_every_adapter_is_its_own_option(adapters) -> None:
    assert len(adapters) >= 200
    assert gates.adapter_registration_problems(adapters, BY_ID) == []


def test_every_adapter_builds_bare_and_raises_not_wired_with_its_id(adapters) -> None:
    assert gates.stub_problems(adapters, BY_ID, _permit_for_check) == []


def test_adapters_keep_adapter_constructor(adapters) -> None:
    assert [a.__qualname__ for a in adapters if "__init__" in vars(a)] == []


# -- services and evaluation -------------------------------------------------

def service_classes(modules: Iterable[ModuleType]) -> list[type]:
    """Classes with methods defined in *modules*: the services, not their value types."""
    out = []
    for mod in modules:
        for obj in vars(mod).values():
            if (inspect.isclass(obj) and obj.__module__ == mod.__name__ and not dataclasses.is_dataclass(obj)
                    and not issubclass(obj, BaseException)):
                out.append(obj)
    return out


def _call(method, loop: asyncio.AbstractEventLoop) -> str | None:
    """Call *method* with None arguments; the NotWired id it raises, else None."""
    args = [None for p in inspect.signature(method).parameters.values()
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    try:
        result = method(*args)
        if inspect.isawaitable(result):
            loop.run_until_complete(result)
    except NotWired as exc:
        return exc.option_id
    return None


def service_problems(classes: Iterable[type], declared: dict) -> tuple[list[str], dict[str, str]]:
    """Problems of service stubs, and the id each method raises (``module:Class.method`` -> id)."""
    problems: list[str] = []
    raised: dict[str, str] = {}
    wired = {
        opt.anchor.removeprefix("py:") for opt in declared.values()
        if getattr(opt, "status", None) is Status.WIRED
    }
    loop = asyncio.new_event_loop()
    try:
        for cls in classes:
            params = [p for p in list(inspect.signature(cls.__init__).parameters.values())[1:]
                      if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
            # A mapping of tools is empty, not None: the registry copies it.
            inst = cls(*[
                {} if p.name == "tools" or "Mapping" in getattr(p.annotation, "__name__", str(p.annotation))
                else None
                for p in params
            ])
            for name, func in vars(cls).items():
                if name.startswith("_") or not callable(func):
                    continue
                where = f"{cls.__module__}:{cls.__qualname__}.{name}"
                asynchronous = (
                    inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func)
                )
                takes_ctx = list(inspect.signature(func).parameters)[1:2] == ["ctx"]
                source = inspect.getsource(func)
                # A sync helper that takes no context does no waiting and is not a stub.
                stub = "not_wired" in source
                if takes_ctx and not asynchronous:
                    problems.append(f"{where}: not async")
                if not takes_ctx and (asynchronous or stub):
                    problems.append(f"{where}: ctx is not first")
                if where in wired or (not takes_ctx and not stub):
                    continue
                oid = _call(getattr(inst, name), loop)
                if oid is None:
                    problems.append(f"{where}: returned instead of raising NotWired")
                elif oid not in declared:
                    problems.append(f"{where}: raises NotWired({oid}), which is not declared")
                else:
                    raised[where] = oid
    finally:
        loop.close()
    return problems, raised


def test_service_and_eval_stubs_raise_declared_ids(service_modules) -> None:
    classes = service_classes(service_modules)
    assert len(classes) >= 40
    problems, raised = service_problems(classes, BY_ID)
    assert problems == []
    # Built or not, every service method is looked at: a built one leaves *raised*, not the count.
    methods = [
        name for cls in classes for name, func in vars(cls).items()
        if not name.startswith("_") and callable(func)
    ]
    assert len(methods) >= 300
    assert raised


def test_options_anchored_to_methods_raise_their_own_id(service_modules) -> None:
    _problems, raised = service_problems(service_classes(service_modules), BY_ID)
    for opt in OPTIONS:
        if opt.status is Status.WIRED:
            continue
        target = opt.anchor.removeprefix("py:")
        if target.startswith(("kazsocial.services.", "kazsocial.evals.")) or ".services." in target:
            assert callable(resolve_py(target)), opt.id
            assert raised.get(target) == opt.id, f"{opt.id} is anchored to {target}"


class _Sample:
    """A deliberately broken service, the negative control of the checks above."""

    def __init__(self, port: object) -> None:
        self._port = port

    async def undeclared(self, ctx: Context) -> None:
        not_wired("eval.no_such_option")

    async def returns(self, ctx: Context) -> int:
        return 1

    def blocking(self, ctx: Context) -> None:
        not_wired("eval.runner")

    async def no_ctx(self, text: str) -> None:
        not_wired("eval.runner")


def test_service_checks_catch_broken_stubs() -> None:
    problems, raised = service_problems([_Sample], BY_ID)
    where = f"{__name__}:_Sample"
    assert f"{where}.undeclared: raises NotWired(eval.no_such_option), which is not declared" in problems
    assert f"{where}.returns: returned instead of raising NotWired" in problems
    assert f"{where}.blocking: not async" in problems
    assert f"{where}.no_ctx: ctx is not first" in problems
    assert raised == {f"{where}.blocking": "eval.runner", f"{where}.no_ctx": "eval.runner"}


def test_services_take_ports_not_adapters(service_modules) -> None:
    sources = {}
    for mod in service_modules:
        path = inspect.getsourcefile(mod)
        assert path is not None
        with open(path, encoding="utf-8") as handle:
            sources[mod.__name__] = (handle.read(), path.endswith("__init__.py"))
    assert gates.layering_problems(sources) == []
    assert gates.third_party_top_imports(sources) == []
