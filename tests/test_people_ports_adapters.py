"""People part: the ports follow the rules, and every adapter is a well-formed stub.

* every port method is ``async def`` with ``ctx: Context`` first, unless ``@tenantless``;
* every port has at least one adapter;
* every adapter instantiates with no arguments, and every method raises
  ``NotWired`` with the adapter's own option id;
* every adapter's option is anchored to that adapter's class;
* a stub method's body is ``self._not_wired()`` and nothing else;
* adapters import only the core, the ports and the standard library; ports
  import only the core, other ports and the standard library.

Each structural check is proven on a deliberately broken sample (negative control).
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import inspect
import pkgutil
import sys
from pathlib import Path
from uuid import uuid4

import pytest

import kazsocial
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.options import Status
from kazsocial.options.registry import all_options
from kazsocial.kernel.ids import TenantId
from conftest import PEOPLE_MODULES, allowed_import

from kazsocial.options.areas.people import OPTIONS
from kazsocial.options.registry import by_id
from kazsocial.kernel.base import Adapter, Port, is_tenantless

PACKAGE = Path(kazsocial.__file__).resolve().parent
#: The people part's modules (tenancy so far), then its areas not yet moved.
PORT_MODULES = (
    *(f"kazsocial.modules.{m}.ports" for m in PEOPLE_MODULES),
    "kazsocial.modules.channels.notifications",
)
ADAPTER_PACKAGES = (*(f"kazsocial.modules.{m}.adapters" for m in PEOPLE_MODULES
                      if (Path(kazsocial.__file__).parent / "modules" / m / "adapters").is_dir()),
                    "kazsocial.modules.channels.notifiers",
                    "kazsocial.modules.channels.telegram.adapters",
                    "kazsocial.modules.channels.discord.adapters",
                    "kazsocial.modules.channels.slack.adapters",
                    "kazsocial.modules.channels.whatsapp.adapters",
                    "kazsocial.modules.channels.teams.adapters",
                    "kazsocial.modules.channels.email.adapters",
                    "kazsocial.modules.channels.web_push.adapters")
OPTIONS_BY_ID = by_id()
CTX = Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, uuid4()), "test-trace")


def _ports() -> list[type[Port]]:
    out: list[type[Port]] = []
    for name in PORT_MODULES:
        module = importlib.import_module(name)
        out += [
            obj
            for obj in vars(module).values()
            if inspect.isclass(obj) and issubclass(obj, Port) and obj is not Port and obj.__module__ == name
        ]
    return out


def _adapter_modules() -> list[str]:
    names: list[str] = []
    for package in ADAPTER_PACKAGES:
        pkg = importlib.import_module(package)
        names += [f"{package}.{info.name}" for info in pkgutil.iter_modules(pkg.__path__)]
    return names


def _adapters() -> list[type[Adapter]]:
    out: list[type[Adapter]] = []
    for name in _adapter_modules():
        module = importlib.import_module(name)
        out += [
            obj
            for obj in vars(module).values()
            if inspect.isclass(obj) and issubclass(obj, Adapter) and obj.__module__ == name
        ]
    return out


def _abstract_methods(cls: type) -> dict[str, object]:
    """Every abstract method of the ports *cls* implements, by name."""
    out: dict[str, object] = {}
    for base in cls.__mro__:
        if inspect.isclass(base) and issubclass(base, Port) and base is not Port:
            for name, fn in vars(base).items():
                if getattr(fn, "__isabstractmethod__", False):
                    out.setdefault(name, fn)
    return out


def _args_for(fn: object) -> list[object]:
    """Positional arguments for a stub: a real context for ``ctx``, ``None`` for the rest."""
    params = list(inspect.signature(fn).parameters.values())[1:]
    return [
        CTX if p.name == "ctx" else None
        for p in params
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) and p.default is p.empty
    ]


def _kwargs_for(fn: object) -> dict[str, object]:
    params = list(inspect.signature(fn).parameters.values())[1:]
    return {p.name: None for p in params if p.kind is p.KEYWORD_ONLY and p.default is p.empty}


def port_rule_problems(port: type) -> list[str]:
    """Every abstract method of *port* that breaks the async / ctx-first rule."""
    out: list[str] = []
    for name, fn in vars(port).items():
        if not getattr(fn, "__isabstractmethod__", False):
            continue
        if not inspect.iscoroutinefunction(fn):
            out.append(f"{port.__name__}.{name} is not async")
            continue
        if is_tenantless(fn):
            continue
        params = list(inspect.signature(fn).parameters.values())
        if len(params) < 2 or params[1].name != "ctx" or params[1].annotation not in ("Context", Context):
            out.append(f"{port.__name__}.{name} does not take ctx: Context first")
    return out


_PURE_NAMES = frozenset({
    "accept_challenge", "capabilities", "check", "floors", "handshake",
    "parse_webhook", "receive", "verify_webhook",
})


def stub_body_problems(source: str, wired: set[str] | None = None) -> list[str]:
    """Methods of adapter classes in *source* whose body is more than ``self._not_wired()``."""
    out: list[str] = []
    wired = wired or set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ClassDef):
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
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = item.body
                if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                    body = body[1:]
                ok = (
                    len(body) == 1
                    and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Call)
                    and ast.unparse(body[0].value) == "self._not_wired()"
                )
                if item.name in _PURE_NAMES:
                    continue
                if item.name == "__init__" or not ok:
                    out.append(f"{node.name}.{item.name}")
    return out


def import_problems(source: str, allowed: tuple[str, ...]) -> list[str]:
    """Module-level imports in *source* that are neither the standard library nor under *allowed*."""
    out: list[str] = []
    for node in ast.parse(source).body:
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for name in names:
            top = name.split(".")[0]
            if top == "__future__" or (top in sys.stdlib_module_names and top != "kazsocial"):
                continue
            if not any(name == prefix or name.startswith(prefix + ".") for prefix in allowed):
                out.append(name)
    return out


# --- the ports -----------------------------------------------------------------------------------


def test_people_ports_exist() -> None:
    assert len(_ports()) >= 30


@pytest.mark.parametrize("port", _ports(), ids=lambda p: p.__name__)
def test_port_methods_are_async_and_take_ctx_first(port: type) -> None:
    assert port_rule_problems(port) == []


def test_port_rule_negative_control() -> None:
    from abc import abstractmethod

    class Broken:  # not a Port subclass, so no catalogue-wide gate ever sees it
        @abstractmethod
        def not_async(self, ctx: Context) -> None: ...

        @abstractmethod
        async def no_ctx(self, x: int) -> None: ...

    assert len(port_rule_problems(Broken)) == 2


def test_every_port_has_an_adapter() -> None:
    adapters = _adapters()
    missing = [p.__name__ for p in _ports() if not any(issubclass(a, p) for a in adapters)]
    assert missing == []


@pytest.mark.parametrize("name", PORT_MODULES)
def test_ports_import_only_core_and_ports(name: str) -> None:
    source = Path(importlib.import_module(name).__file__).read_text(encoding="utf-8")
    bad = import_problems(source, ("kazsocial.kernel", "kazsocial.ports"))
    assert [b for b in bad if not allowed_import(b, name, ("kazsocial.kernel", "kazsocial.ports"))] == []


# --- the adapters --------------------------------------------------------------------------------


def test_people_adapters_exist() -> None:
    assert len(_adapters()) >= 100


def _stub_adapters() -> list[type[Adapter]]:
    wired = {opt.id for opt in all_options() if opt.status is Status.WIRED}
    return [adapter for adapter in _adapters() if adapter.option_id not in wired]


@pytest.mark.parametrize("adapter", _stub_adapters(), ids=lambda a: a.__name__)
def test_adapter_instantiates_and_every_method_says_not_wired(adapter: type[Adapter]) -> None:
    instance = adapter()
    methods = _abstract_methods(adapter)
    assert methods, f"{adapter.__name__} implements no port"
    for name in methods:
        if name in _PURE_NAMES:
            continue
        bound = getattr(instance, name)
        with pytest.raises(NotWired) as caught:
            asyncio.run(bound(*_args_for(getattr(adapter, name)), **_kwargs_for(getattr(adapter, name))))
        assert caught.value.option_id == adapter.option_id, name


@pytest.mark.parametrize("adapter", _adapters(), ids=lambda a: a.__name__)
def test_adapter_option_is_anchored_to_its_class(adapter: type[Adapter]) -> None:
    option = OPTIONS_BY_ID.get(adapter.option_id)
    assert option is not None, adapter.option_id
    assert option.anchor == f"py:{adapter.__module__}:{adapter.__qualname__}"


def test_adapter_constructor_is_adapters_own() -> None:
    assert [a.__name__ for a in _adapters() if "__init__" in vars(a)] == []


@pytest.mark.parametrize("name", _adapter_modules())
def test_adapter_stub_bodies_are_only_not_wired(name: str) -> None:
    source = Path(importlib.import_module(name).__file__).read_text(encoding="utf-8")
    wired = {opt.id for opt in all_options() if opt.status is Status.WIRED}
    assert stub_body_problems(source, wired) == []


@pytest.mark.parametrize("name", _adapter_modules())
def test_adapters_import_only_core_and_ports(name: str) -> None:
    source = Path(importlib.import_module(name).__file__).read_text(encoding="utf-8")
    bad = import_problems(source, ("kazsocial.kernel", "kazsocial.ports"))
    assert [b for b in bad if not allowed_import(b, name, ("kazsocial.kernel", "kazsocial.ports"))] == []


def test_structural_checks_negative_controls() -> None:
    bad_stub = (
        "class X:\n"
        "    def __init__(self):\n        pass\n"
        "    async def a(self, ctx):\n        return 1\n"
        "    async def b(self, ctx):\n        self._not_wired()\n"
    )
    assert stub_body_problems(bad_stub) == ["X.__init__", "X.a"]
    bad_imports = (
        "import httpx\n"
        "from kazsocial.modules.channels.adapters import teams\n"
        "from kazsocial.kernel.base import Port\n"
    )
    assert import_problems(bad_imports, ("kazsocial.kernel", "kazsocial.ports")) == [
        "httpx",
        "kazsocial.modules.channels.adapters",
    ]
