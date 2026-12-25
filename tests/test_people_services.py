"""People part: every service, decision and contract stub says ``NotWired`` with a declared option.

* every ``not_wired("<id>")`` in the people modules names an option of the people area;
* every stub option anchored to a function or method raises ``NotWired`` with its own id;
* every public method of a people service is async, takes ``ctx`` first (or is documented
  as running before an organisation is known) and raises ``NotWired``;
* services import only the core, the ports and other services.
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
from conftest import PEOPLE_MODULES, allowed_import, people_options

import kazsocial
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.ids import TenantId
from kazsocial.options.anchors import resolve_py
from kazsocial.options.model import Status
from kazsocial.options.registry import all_options

#: The people options, with those that moved into the people modules.
OPTIONS = people_options()

PACKAGE = Path(kazsocial.__file__).resolve().parent
SERVICE_PACKAGES = (
    "kazsocial.modules.tenancy.services",
    "kazsocial.modules.identity.services",
    "kazsocial.modules.governor.services",
    "kazsocial.modules.channels.services",
)
STUB_MODULE_PACKAGES = (*SERVICE_PACKAGES, "kazsocial.api", "kazsocial.ui", "kazsocial.modules.i18n")
OPTIONS_BY_ID = {opt.id: opt for opt in OPTIONS}
CTX = Context(TenantId(uuid4()), Actor(ActorKind.SYSTEM, uuid4()), "test-trace")
#: Service methods that run before any organisation is known, so they take no context.
TENANTLESS_SERVICE_METHODS = frozenset({
    "TenantService.provision",
    "MemberService.accept_invitation",
    "SignInService.discover",
    "SignInService.sign_up",
    "SignInService.verify_email",
    "SignInService.sign_in_password",
    "SignInService.send_magic_link",
    "SignInService.redeem_magic_link",
    "SignInService.send_sign_in_code",
    "SignInService.verify_sign_in_code",
    "SignInService.sign_in_passkey",
    "SignInService.begin_federated",
    "SignInService.complete_federated",
    "SignInService.poll_federated",
    "SignInService.sign_in_directory",
    "SignInService.second_factor",
    "SignInService.forgot_password",
    "SignInService.reset_password",
    "SignInService.check_lockout",
    "SignInService.switch_organisation",
    "SignInService.sign_out",
    "SignInService.handle_provider_logout",
    "AccountService.confirm_email_change",
    "AdminAccessService.open_break_glass",
    "SsoService.provider_metadata",
    "ChannelService.receive_webhook",
    "ChannelService.connect",
    "ChannelService.disconnect",
    "ChannelService.check_health",
    "ChannelService.register_commands",
    "ChannelService.issue_link_code",
    "ChannelService.redeem_link_code",
    "ChannelService.unlink",
    "ChannelService.mention_gate",
})


def _modules(packages: tuple[str, ...]) -> list[str]:
    names: list[str] = []
    for package in packages:
        pkg = importlib.import_module(package)
        names.append(package)
        names += [f"{package}.{info.name}" for info in pkgutil.iter_modules(pkg.__path__)]
    return names


def _not_wired_ids(source: str) -> set[str]:
    return {
        node.args[0].value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", None) == "not_wired"
        and node.args
        and isinstance(node.args[0], ast.Constant)
    }


def _service_classes() -> list[type]:
    out: list[type] = []
    for name in _modules(SERVICE_PACKAGES):
        module = importlib.import_module(name)
        for obj in vars(module).values():
            if inspect.isclass(obj) and obj.__module__ == name and obj.__name__.endswith("Service"):
                out.append(obj)
    return out


def _instance(cls: type) -> object:
    params = list(inspect.signature(cls).parameters)
    return cls(*[None] * len(params))


def _call(fn: object, bound: object) -> object:
    """Call a stub with a real context for ``ctx`` and ``None`` for every other required argument."""
    params = inspect.signature(fn).parameters.values()
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for p in params:
        if p.name == "self" or p.default is not p.empty:
            continue
        value = CTX if p.name == "ctx" else None
        if p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = value
        else:
            args.append(value)
    result = bound(*args, **kwargs)
    if inspect.iscoroutine(result):
        return asyncio.run(result)
    return result


def test_every_not_wired_id_is_a_people_option() -> None:
    undeclared: list[str] = []
    for name in _modules(STUB_MODULE_PACKAGES):
        source = Path(importlib.import_module(name).__file__).read_text(encoding="utf-8")
        undeclared += [f"{name}: {oid}" for oid in _not_wired_ids(source) if oid not in OPTIONS_BY_ID]
    assert undeclared == []


def test_not_wired_scan_negative_control() -> None:
    assert _not_wired_ids('def f():\n    not_wired("people.nowhere")\n') == {"people.nowhere"}


def _callable_stub_options() -> list[str]:
    out: list[str] = []
    for opt in OPTIONS:
        if opt.status is not Status.STUB or not opt.anchor.startswith("py:"):
            continue
        module_name = opt.anchor[3:].partition(":")[0]
        modules = tuple(f"kazsocial.modules.{m}." for m in PEOPLE_MODULES)
        if module_name.endswith(".ports") or not module_name.startswith(
                ("kazsocial.services.", "kazsocial.api.", "kazsocial.ui.", *modules)):
            continue
        if inspect.isfunction(resolve_py(opt.anchor[3:])):
            out.append(opt.id)
    return out


def test_there_are_callable_stub_options() -> None:
    assert len(_callable_stub_options()) >= 150


@pytest.mark.parametrize("option_id", _callable_stub_options())
def test_stub_option_raises_not_wired_with_its_own_id(option_id: str) -> None:
    target = OPTIONS_BY_ID[option_id].anchor[3:]
    fn = resolve_py(target)
    qualname = target.partition(":")[2]
    if "." in qualname:
        module = importlib.import_module(target.partition(":")[0])
        cls = getattr(module, qualname.split(".")[0])
        bound = getattr(_instance(cls), qualname.split(".")[1])
    else:
        bound = fn
    with pytest.raises(NotWired) as caught:
        _call(fn, bound)
    assert caught.value.option_id == option_id


def test_service_classes_exist() -> None:
    assert len(_service_classes()) >= 15


@pytest.mark.parametrize("cls", _service_classes(), ids=lambda c: c.__name__)
def test_every_service_method_is_async_and_not_wired(cls: type) -> None:
    wired = {
        opt.anchor.removeprefix("py:") for opt in all_options() if opt.status is Status.WIRED
    }
    instance = _instance(cls)
    for name, fn in vars(cls).items():
        if name.startswith("_") or not inspect.isfunction(fn):
            continue
        assert inspect.iscoroutinefunction(fn), f"{cls.__name__}.{name} is not async"
        params = list(inspect.signature(fn).parameters)
        if f"{cls.__name__}.{name}" not in TENANTLESS_SERVICE_METHODS:
            assert params[1:2] == ["ctx"], f"{cls.__name__}.{name} does not take ctx first"
        if f"{cls.__module__}:{cls.__qualname__}.{name}" in wired:
            continue
        with pytest.raises(NotWired) as caught:
            _call(fn, getattr(instance, name))
        assert caught.value.option_id in OPTIONS_BY_ID


def test_tenantless_service_methods_take_no_context() -> None:
    by_name = {c.__name__: c for c in _service_classes()}
    for dotted in TENANTLESS_SERVICE_METHODS:
        cls_name, method = dotted.split(".")
        params = list(inspect.signature(getattr(by_name[cls_name], method)).parameters)
        assert "ctx" not in params, dotted


@pytest.mark.parametrize("name", _modules(SERVICE_PACKAGES))
def test_services_import_only_core_ports_and_services(name: str) -> None:
    source = Path(importlib.import_module(name).__file__).read_text(encoding="utf-8")
    bad: list[str] = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.ImportFrom) and node.module:
            module = node.module
        elif isinstance(node, ast.Import):
            module = node.names[0].name
        else:
            continue
        top = module.split(".")[0]
        if top == "__future__" or (top in sys.stdlib_module_names and top != "kazsocial"):
            continue
        if not allowed_import(module, name, ("kazsocial.kernel", "kazsocial.ports", "kazsocial.services")):
            bad.append(module)
    assert bad == []
