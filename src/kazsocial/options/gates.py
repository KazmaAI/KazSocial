"""The checkers behind ``tests/test_gates.py``.

Each checker takes plain inputs and returns the problems it finds, so the
tests can run it on the real code and on deliberately broken samples
(negative controls).
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import inspect
import json
import pkgutil
import re
import sys
import textwrap
import traceback
from collections.abc import Callable, Iterable, Mapping
from contextlib import nullcontext
from dataclasses import is_dataclass
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from uuid import UUID, uuid4

from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.base import is_pure
from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.loader import find_builtin
from kazsocial.options.model import Area, Option, Status
from kazsocial.kernel.base import Adapter, Port, is_tenantless

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PACKAGE_ROOT.parents[1]

#: Which kazsocial packages each package may import (besides itself).
SUPPORT = ("kazsocial.config", "kazsocial.events")
LAYERS: dict[str, tuple[str, ...]] = {
    # The kernel (docs/08-modules.md) imports nothing but itself.
    "kazsocial.kernel": (),
    # Modules: tests/test_kernel_gates.py holds the finer rules (docs/08-modules.md, "The rules").
    "kazsocial.modules": ("kazsocial.kernel", "kazsocial.ports"),
    "kazsocial.options": ("kazsocial.kernel",),
    "kazsocial.ports": ("kazsocial.kernel",),
    "kazsocial.adapters": ("kazsocial.kernel", "kazsocial.ports", *SUPPORT),
    "kazsocial.services": ("kazsocial.kernel", "kazsocial.ports", *SUPPORT),
    "kazsocial.api": ("kazsocial.kernel", "kazsocial.ports", "kazsocial.services", "kazsocial.options",
        *SUPPORT),
    "kazsocial.ui": ("kazsocial.kernel", "kazsocial.ports", "kazsocial.services", "kazsocial.options",
        *SUPPORT),
    "kazsocial.evals": ("kazsocial.kernel", "kazsocial.ports", "kazsocial.services", *SUPPORT),
    "kazsocial.db": ("kazsocial.kernel", "kazsocial.ports", "kazsocial.config"),
    "kazsocial.plugins": ("kazsocial.kernel", "kazsocial.ports", "kazsocial.options", "kazsocial.config"),
    # The conformance checks. Module ports are added below, with the other layers.
    # The socket guard lives in security's adapters: that is the only package
    # the socket gate allows to import socket. The check may import that one module.
    # The binding check calls the runtime's registry, intake and dispatcher.
    # Those three modules are the call. Nothing else of those packages.
    "kazsocial.testing": (
        "kazsocial.kernel", "kazsocial.options", "kazsocial.modules.security.adapters.isolate",
        "kazsocial.modules.runtime.services.registry",
        "kazsocial.modules.runtime.services.host",
        "kazsocial.modules.flows.services.dispatch",
    ),
    "kazsocial.config": ("kazsocial.kernel",),
    "kazsocial.events": ("kazsocial.kernel",),
    # The supported composition: it builds the runtime from every installed
    # module, so it sits above them, like the conformance checks.
    "kazsocial.composition": ("kazsocial.kernel", "kazsocial.modules"),
}
#: While the code moves, legacy packages may import a moved module's contract (its ``ports``), and
#: nothing else of it (docs/08-modules.md).
MODULE_PORTS = tuple(f"{m.package}.ports" for m in find_builtin())
for _layer in LAYERS:
    if _layer not in ("kazsocial.kernel", "kazsocial.modules"):
        LAYERS[_layer] = (*LAYERS[_layer], *MODULE_PORTS)
ROOT_ALLOWED = {"__future__", "kazsocial"}


def import_all(package: str = "kazsocial") -> list[ModuleType]:
    """Import every module of *package*."""
    root = importlib.import_module(package)
    mods = [root]
    for info in pkgutil.walk_packages(root.__path__, prefix=f"{package}."):
        mods.append(importlib.import_module(info.name))
    return mods


def python_files(*roots: Path) -> list[Path]:
    out: list[Path] = []
    for root in roots:
        out.extend(p for p in sorted(root.rglob("*.py")) if "__pycache__" not in p.parts)
    return out


def module_name(path: Path) -> str:
    rel = path.relative_to(PACKAGE_ROOT.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


# -- catalogue --------------------------------------------------------------

def unlisted_area_modules(area_dir: Path, listed: Iterable[str]) -> list[str]:
    """Area modules that declare OPTIONS but are not in AREA_MODULES."""
    listed = set(listed)
    out = []
    for path in sorted(area_dir.glob("*.py")):
        if path.name == "__init__.py":
            continue
        declares = "OPTIONS" in path.read_text(encoding="utf-8")
        if declares and f"kazsocial.options.areas.{path.stem}" not in listed:
            out.append(path.stem)
    return out


def empty_areas(options: Iterable[Option]) -> list[str]:
    present = {opt.area for opt in options}
    return [area.value for area in Area if area not in present]


# -- ports and adapters -----------------------------------------------------

def port_classes(modules: Iterable[ModuleType]) -> list[type[Port]]:
    out = []
    for mod in modules:
        for obj in vars(mod).values():
            if (inspect.isclass(obj) and issubclass(obj, Port) and obj is not Port
                    and obj.__module__ == mod.__name__):
                out.append(obj)
    return out


def adapter_classes(modules: Iterable[ModuleType]) -> list[type[Adapter]]:
    out = []
    for mod in modules:
        for obj in vars(mod).values():
            if (inspect.isclass(obj) and issubclass(obj, Adapter) and obj is not Adapter
                    and obj.__module__ == mod.__name__ and not inspect.isabstract(obj)):
                out.append(obj)
    return out


def _calls_not_wired(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Name) and func.id == "not_wired":
            return True
        if isinstance(func, ast.Attribute) and func.attr in ("not_wired", "_not_wired"):
            return True
    return False


def _returns_none(node: ast.AST) -> bool:
    ret = getattr(node, "returns", None)
    if isinstance(ret, ast.Constant) and ret.value is None:
        return True
    return isinstance(ret, ast.Name) and ret.id == "None"


def loose_stub_problems_in(source: str, where: str) -> list[str]:
    """A public stub at module level must be async and must not be annotated None.

    A stub calls ``not_wired``. A pure function is not a stub. A method of a
    port or a service is not at module level.
    """
    tree = ast.parse(source)
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_") or not _calls_not_wired(node):
            continue
        if isinstance(node, ast.FunctionDef):
            out.append(f"{where}:{node.lineno} {node.name} is a synchronous stub outside a port")
        elif _returns_none(node):
            out.append(f"{where}:{node.lineno} {node.name} is a stub outside a port and returns None")
    return out


def loose_stub_problems() -> list[str]:
    """The same check for every built-in module."""
    out = []
    for module in find_builtin():
        for path in sorted(module.path.rglob("*.py")):
            rel = path.relative_to(REPO_ROOT).as_posix()
            out.extend(loose_stub_problems_in(path.read_text(encoding="utf-8"), rel))
    return out


def port_method_problems(ports: Iterable[type[Port]]) -> list[str]:
    """Abstract port methods must be async and take ctx first unless tenantless."""
    out = []
    for port in ports:
        for name in sorted(getattr(port, "__abstractmethods__", ())):
            func = inspect.getattr_static(port, name)
            if isinstance(func, (staticmethod, classmethod)):
                out.append(f"{port.__qualname__}.{name}: static or class method in a port")
                continue
            if not (inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func)):
                out.append(f"{port.__qualname__}.{name}: not async")
            params = list(inspect.signature(func).parameters)
            if not is_tenantless(func) and (len(params) < 2 or params[1] != "ctx"):
                out.append(f"{port.__qualname__}.{name}: first parameter is not ctx "
                           "and it is not @tenantless")
    return out


def ports_without_adapter(ports: Iterable[type[Port]], adapters: Iterable[type[Adapter]]) -> list[str]:
    adapters = list(adapters)
    out = []
    for port in ports:
        if not getattr(port, "__abstractmethods__", None):
            continue  # a value holder or mixin, not a contract
        if not any(issubclass(a, port) for a in adapters):
            out.append(port.__qualname__)
    return out


def adapter_registration_problems(adapters: Iterable[type[Adapter]], options: dict[str, Option]) -> list[str]:
    out = []
    for cls in adapters:
        oid = getattr(cls, "option_id", None)
        where = f"{cls.__module__}:{cls.__qualname__}"
        if not oid:
            out.append(f"{where}: no option_id")
        elif oid not in options:
            out.append(f"{where}: option {oid} is not declared")
        elif options[oid].anchor != f"py:{where}":
            out.append(f"{where}: option {oid} is anchored to {options[oid].anchor}")
    return out


def _port_methods(cls: type) -> list[str]:
    """Every method the check calls.

    Abstract methods of each port, plus every coroutine declared on
    ``ChannelPort`` and ``NetworkPort``. A method added to either port is
    called even when it is not abstract yet, so it cannot be missed.
    """
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.modules.conversations.ports import NetworkPort

    names: set[str] = set()
    driven = {ChannelPort, NetworkPort}
    for base in cls.__mro__:
        if not (isinstance(base, type) and issubclass(base, Port) and base is not Port):
            continue
        names.update(getattr(base, "__abstractmethods__", ()))
        if base not in driven:
            continue
        for name, value in base.__dict__.items():
            func = value.__func__ if isinstance(value, (staticmethod, classmethod)) else value
            if inspect.iscoroutinefunction(func):
                names.add(name)
    return sorted(names)


#: Pure decisions. They return values. A method that calls the platform still raises NotWired.
_DECISIONS = frozenset({"capabilities", "floors", "check"})


def _floor_ids(cls: type) -> set[str]:
    """Floor ids declared beside the adapter, in ``kinds.FLOORS``."""
    package = cls.__module__.split(".adapters.", 1)[0]
    kinds = importlib.import_module(package + ".kinds")
    found: set[str] = set()
    for item in getattr(kinds, "FLOORS", ()):
        item_id = getattr(item, "id", None)
        if isinstance(item_id, str):
            found.add(item_id)
    return found


def _decision_problems(cls: type, name: str, value: object) -> list[str]:
    """Problems when a pure decision returns the wrong shape."""
    from kazsocial.modules.conversations.ports import NetworkCapabilities, floor_verdict_problem

    where = f"{cls.__module__}:{cls.__qualname__}.{name}"
    if name == "capabilities":
        if not isinstance(value, NetworkCapabilities):
            return [f"{where}: did not return NetworkCapabilities"]
        return []
    if not isinstance(value, tuple) or any(floor_verdict_problem(item) is not None for item in value):
        return [f"{where}: did not return a FloorVerdict per floor"]
    declared = _floor_ids(cls)
    got = [item.floor_id for item in value]
    out: list[str] = []
    for floor_id in sorted(set(got) - declared):
        out.append(f"{where}: verdict {floor_id} is not a declared floor")
    for floor_id in sorted(declared - set(got)):
        out.append(f"{where}: missing verdict for {floor_id}")
    if len(got) != len(set(got)):
        out.append(f"{where}: a floor has more than one verdict")
    return out


class StandInSettings:
    """The settings reader both module checks give an adapter as ``config["settings"]``.

    It answers each declared default. A setting with a maximum and no default
    answers that maximum, as a profile that sets it would. After
    ``use_strictest`` it answers the strictest declared number of each bounded
    setting.
    """

    def __init__(self, packages: Iterable[str]) -> None:
        self._default: dict[str, object] = {}
        self._strict: dict[str, object] = {}
        self._strict_on = False
        for package in packages:
            self._read_package(package)

    def _read_package(self, package: str) -> None:
        try:
            source = importlib.import_module(f"{package}.settings")
        except ImportError:
            return
        for item in getattr(source, "SETTINGS", ()) or ():
            setting_id = getattr(item, "id", None)
            if not isinstance(setting_id, str):
                continue
            default = getattr(item, "default", None)
            top = getattr(item, "maximum", None)
            self._default[setting_id] = top if default is None and type(top) is int else default
            for bound in (getattr(item, "minimum", None), getattr(item, "maximum", None)):
                if type(bound) is int:
                    self._strict[setting_id] = bound
                    break

    def has_bounds(self) -> bool:
        return bool(self._strict)

    @property
    def strict(self) -> bool:
        """Whether the strictest bounds are answered now."""
        return self._strict_on

    def use_strictest(self) -> None:
        self._strict_on = True

    async def value(self, ctx: object, setting_id: str) -> object:
        del ctx
        if self._strict_on and setting_id in self._strict:
            return self._strict[setting_id]
        if setting_id in self._default:
            return self._default[setting_id]
        from kazsocial.kernel.i18n import Bilingual
        from kazsocial.modules.profiles.ports import SettingRefused

        raise SettingRefused(
            Bilingual("That setting is not declared.", "هذا الإعداد غير معلن."),
            reason="setting_unknown",
        )


def _settings_reader(cls: type) -> StandInSettings:
    """The reader over this adapter's settings and every installed module's."""
    from kazsocial.kernel.loader import find_modules

    return StandInSettings(dict.fromkeys((
        cls.__module__.split(".adapters.", 1)[0], *(m.package for m in find_modules()),
    )))


def _fixtures_of(package: str) -> ModuleType | None:
    """The module's optional ``fixtures.py``."""
    try:
        return importlib.import_module(f"{package}.fixtures")
    except Exception:  # noqa: BLE001 - the database stage reports a broken fixtures.py
        return None


class _Recorded:
    """The answer to every request: the module's ``HTTP_ANSWER``, or a success.

    It opens no socket.
    """

    status = 200
    body = (
        b'{"external_id":"made-up","ts":"1","ok":true,'
        b'"result":{"message_id":"1"},"items":[]}'
    )

    def __init__(self, package: str = "", body: bytes | None = None) -> None:
        self.headers: dict[str, str] = {}
        if body is not None:
            self.body = body
        declared = getattr(_fixtures_of(package), "HTTP_ANSWER", None) if package else None
        if isinstance(declared, dict):
            status, sent = declared.get("status", 200), declared.get("body")
            if type(status) is int:
                self.status = status
            if isinstance(sent, dict | list):
                self.body = json.dumps(sent).encode("utf-8")
            elif isinstance(sent, str | bytes):
                self.body = sent.encode("utf-8") if isinstance(sent, str) else sent
            headers = declared.get("headers")
            if isinstance(headers, dict):
                self.headers = {str(key): str(value) for key, value in headers.items()}
        self.status_code = self.status


def recorded_answer(package: str, body: bytes) -> _Recorded:
    """The answer both checks give *package*; *body* when it declares none."""
    return _Recorded(package, body)


class _RecordingHttp:
    """Records requests. A stub must not call it before raising NotWired."""

    def __init__(self, package: str = "") -> None:
        self.calls = CallLog()
        self._package = package

    async def request(self, ctx: object, request: object) -> _Recorded:
        del ctx
        self.calls.append(request)
        return _Recorded(self._package)


_ASKED = re.compile(r"(?:\w+\.)?([a-z_]\w*)(?:\s+(?:as\s+)?(\w+))?", re.IGNORECASE)


def _asked_of(sql: str, row: dict[str, object]) -> dict[str, object] | None:
    """*row* as the statement names it, or None when it lacks a column asked for.

    Only plain columns are read. An expression is left to the row itself.
    """
    found = dict(row)
    asked = re.search(r"\breturning\b(.*)", sql, re.IGNORECASE | re.DOTALL) or re.search(
        r"\bselect\s+(?:distinct\s+)?(.*?)\bfrom\b", sql, re.IGNORECASE | re.DOTALL,
    )
    listed, inner = asked.group(1) if asked else "", 1
    while inner:  # a comma inside brackets separates no columns
        listed, inner = re.subn(r"\([^()]*\)", "[]", listed)
    for item in listed.split(","):
        plain = _ASKED.fullmatch(item.strip())
        if plain is None:
            continue
        column, name = plain.groups()
        if column not in row:
            return None
        if name:
            found[name] = row[column]
    return found


class _StandInSession:
    """A session over the rows ``fixtures.ROWS`` declares. Nothing is stored.

    A statement that names a declared table finds that row, when the row holds
    every column the statement asks for. Any other finds nothing, as an empty
    database would.
    """

    def __init__(self, rows: Mapping[str, object]) -> None:
        self._rows = rows

    def _named(self, sql: str) -> dict[str, object] | None:
        """The declared row of the table *sql* names, or None."""
        for table, row in self._rows.items():
            named = rf"\b(?:from|into|update|join)\s+{re.escape(str(table))}\b"
            if isinstance(row, dict) and re.search(named, sql, re.IGNORECASE):
                return row
        return None

    def _row(self, sql: str) -> dict[str, object] | None:
        row = self._named(sql)
        return None if row is None else _asked_of(sql, row)

    async def execute(self, sql: str, args: object = ()) -> int:
        """The row count: one for a declared table, none for another."""
        del args
        return 0 if self._named(sql) is None else 1

    async def execute_many(self, sql: str, rows: object = ()) -> int:
        return 0 if self._named(sql) is None else len(rows)  # type: ignore[arg-type]

    async def fetch_one(self, sql: str, args: object = ()) -> dict[str, object] | None:
        del args
        return self._row(sql)

    async def fetch_all(self, sql: str, args: object = ()) -> list[dict[str, object]]:
        del args
        row = self._row(sql)
        return [] if row is None else [row]

    async def fetch_value(self, sql: str, args: object = ()) -> object:
        del args
        row = self._row(sql)
        asked = re.match(r"\s*select\s+(\w+)", sql, re.IGNORECASE)
        return None if row is None or asked is None else row.get(asked.group(1))


class _StandInDatabase:
    def __init__(self, rows: Mapping[str, object]) -> None:
        self._rows = rows

    async def transaction(self, ctx: object, work: Callable) -> object:
        del ctx
        return await work(_StandInSession(self._rows))

    read = transaction


class _StandInVault:
    """Every reference resolves to one made-up value, or to what was put or rotated here."""

    def __init__(self) -> None:
        self._held: dict[object, str] = {}

    async def resolve(self, ctx: object, ref: object) -> object:
        from kazsocial.modules.security.ports import SecretValue

        del ctx
        return SecretValue(self._held.get(getattr(ref, "id", None), "harbour-made-up-secret"))

    async def resolve_accepted(self, ctx: object, ref: object) -> tuple[object, ...]:
        return (await self.resolve(ctx, ref),)

    async def put(self, ctx: object, name: str, value: object, *, purpose: str) -> object:
        from uuid import uuid4

        from kazsocial.modules.security.ports import SecretRef, SecretRefId

        del ctx, name, purpose
        ref = SecretRef(SecretRefId(uuid4()))
        self._held[ref.id] = value.reveal()  # type: ignore[attr-defined]
        return ref

    async def rotate(self, ctx: object, ref: object, value: object) -> object:
        del ctx
        self._held[ref.id] = value.reveal()  # type: ignore[attr-defined]
        return ref

    async def delete(self, ctx: object, ref: object) -> None:
        del ctx
        self._held.pop(getattr(ref, "id", None), None)

    async def destroy_version(self, ctx: object, ref: object, version: int) -> None:
        del ctx, ref, version

    async def seal_value(self, ctx: object, value: object, *, aad: bytes) -> bytes:
        del ctx, aad
        return b"sealed:" + value.reveal().encode("utf-8")  # type: ignore[attr-defined]

    async def open_value(self, ctx: object, sealed: bytes, *, aad: bytes) -> object:
        from kazsocial.modules.security.ports import SecretValue

        del ctx, aad
        return SecretValue(sealed.removeprefix(b"sealed:").decode("utf-8"))


#: The network the stand-in rows name when no adapter says which.
_HARBOUR_NETWORK = "harbour.network"


async def _stand_in_account(
    ctx: object, account_id: object, network: str = _HARBOUR_NETWORK,
) -> object:
    """A whole account, as the store returns it: an adapter may read any field."""
    from kazsocial.modules.conversations.ports import AccountStatus, ConnectedAccount

    del ctx
    return ConnectedAccount(
        id=account_id, workspace_id=uuid4(), network=network,  # type: ignore[arg-type]
        external_id="harbour-account", handle="harbour", status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc),
    )


async def _stand_in_saved(ctx: object, account: object) -> object:
    del ctx
    return account


async def _stand_in_person(
    ctx: object, person_id: object, network: str = _HARBOUR_NETWORK,
) -> object:
    from kazsocial.modules.conversations.ports import NetworkPerson

    del ctx
    now = datetime.now(timezone.utc)
    return NetworkPerson(
        id=person_id, account_id=uuid4(), network=network,  # type: ignore[arg-type]
        external_user_id="person-harbour", handle="harbour", first_seen=now, last_seen=now,
    )


async def _stand_in_interaction(
    ctx: object, interaction_id: object, network: str = _HARBOUR_NETWORK,
) -> object:
    from kazsocial.modules.conversations.ports import Interaction, Visibility

    del ctx
    now = datetime.now(timezone.utc)
    return Interaction(
        id=interaction_id, account_id=uuid4(), network=network,  # type: ignore[arg-type]
        kind="conversations.mention", external_id="post-0", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=uuid4(),
        text="Hello from the harbour.", language="en",
    )


async def _stand_in_none(ctx: object, item_id: object) -> None:
    del ctx, item_id


async def _stand_in_empty(ctx: object, item_id: object) -> tuple[object, ...]:
    del ctx, item_id
    return ()


#: The one template the stand-in store no longer has as approved.
UNAVAILABLE_TEMPLATE = UUID("00000000-0000-7000-8000-0000000000fe")


async def _stand_in_template(ctx: object, account_id: object, template_id: object) -> object:
    from kazsocial.modules.conversations.ports import TemplateName

    del ctx, account_id
    return None if template_id == UNAVAILABLE_TEMPLATE else TemplateName("harbour_template", "en")


async def _stand_in_bytes(ctx: object, key: object) -> bytes:
    del ctx, key
    return b"harbour"


#: The runtime's services a network or channel may declare in ``runtime_needs``, stood in.
#: ``tests/test_round5_check.py`` holds it to what the composition lends.
_LENT = {
    "store": {
        "get_account": _stand_in_account, "save_account": _stand_in_saved,
        "get_person": _stand_in_person, "get_interaction": _stand_in_interaction,
        "template_name": _stand_in_template,
    },
    "journal": {"get": _stand_in_none},
    "flows": {"runs_for_interaction": _stand_in_empty},
    "objects": {"get": _stand_in_bytes},
}


_ROWS_OF_A_NETWORK = frozenset({"get_account", "get_person", "get_interaction"})


def lent_stand_ins(cls: type) -> dict[str, object]:
    """What the runtime would give this adapter, as stand-ins with no store behind.

    ``database`` and ``secrets`` for every adapter, and each call its class
    declares in ``runtime_needs``. A call it does not declare is absent, as at
    run time. An adapter of no network and no channel is lent nothing.
    """
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.modules.conversations.ports import NetworkPort

    if not issubclass(cls, (NetworkPort, ChannelPort)):
        return {}
    rows = getattr(_fixtures_of(cls.__module__.split(".adapters.", 1)[0]), "ROWS", None)
    found: dict[str, object] = {
        "database": _StandInDatabase(rows if isinstance(rows, dict) else {}),
        "secrets": _StandInVault(),
    }
    needs = getattr(cls, "runtime_needs", None)
    for name, calls in needs.items() if isinstance(needs, Mapping) else ():
        offered = _LENT.get(name, {})
        if not isinstance(calls, str):
            network = getattr(cls, "option_id", "") or _HARBOUR_NETWORK
            found[name] = SimpleNamespace(**{
                c: partial(offered[c], network=network) if c in _ROWS_OF_A_NETWORK else offered[c]
                for c in calls if c in offered
            })
    return found


def raised_at(cls: type, exc: BaseException) -> tuple[str, str]:
    """What was raised and where in the module's own files, in English and Arabic."""
    package = sys.modules.get(cls.__module__.split(".adapters.", 1)[0])
    folder = Path(getattr(package, "__file__", "") or ".").parent
    frames = traceback.extract_tb(exc.__traceback__)
    own = [f for f in frames if package is not None and Path(f.filename).is_relative_to(folder)]
    name = type(exc).__name__
    en, ar = name, name
    key = exc.args[0] if isinstance(exc, KeyError) and exc.args else None
    if isinstance(key, str) and re.fullmatch(r"[\w.\-]{1,60}", key):
        en, ar = f"{en}, key '{key}'", f"{ar}، المفتاح '{key}'"
    if frames:
        frame = (own or frames)[-1]
        path = Path(frame.filename)
        shown = (path.relative_to(folder.parent) if own else Path(path.name)).as_posix()
        en, ar = f"{en}, at {shown} line {frame.lineno}", f"{ar}، في {shown} السطر {frame.lineno}"
    return en, ar


def wired_failure(where: str, cls: type, exc: BaseException) -> str:
    """The problem of a wired method that raised, naming the line to open."""
    en, ar = raised_at(cls, exc)
    return note("wired_method_raised", f"{where}: a wired method raised {en}", detail=ar)


#: Config values that keep a send on the loopback address and do not open a store.
_SAFE_CONFIG = {
    "base_url": "http://127.0.0.1",
    "allow_private": True,
    "now": 1_700_000_000,
    "timeout_s": 10.0,
}


def _marked_pure(cls: type, name: str) -> bool:
    """True when a port in *cls*'s bases marks *name* with ``@pure``."""
    for base in cls.__mro__:
        func = base.__dict__.get(name)
        if func is not None and is_pure(func):
            return True
    return False


def _fixture_args(method: object) -> tuple[list[object], dict[str, object]]:
    """Arguments a pure method can compute from. An empty secret is not a signature."""
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for p in inspect.signature(method).parameters.values():  # type: ignore[arg-type]
        if p.name == "self":
            continue
        value: object
        if p.name == "body":
            value = b""
        elif p.name in {"headers", "query"}:
            value = {}
        elif p.name == "secret":
            value = ""
        else:
            value = None
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            args.append(value)
        elif p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = value
    return args, kwargs


def _pure_result_problems(cls: type, name: str, value: object) -> list[str]:
    """Problems when a pure method's result is the wrong shape."""
    from kazsocial.modules.conversations.ports import NetworkFloor

    where = f"{cls.__module__}:{cls.__qualname__}.{name}"
    if name in _DECISIONS:
        if name == "floors":
            if not isinstance(value, tuple) or any(
                not isinstance(item, NetworkFloor) for item in value
            ):
                return [note(
                    "did_not_return_networkfloor",
                    f"{where}: did not return NetworkFloor per floor",
                )]
            declared = _floor_ids(cls)
            got = [item.id for item in value]
            if set(got) != declared or len(got) != len(set(got)):
                return [f"{where}: floors do not match the declared ids"]
            return []
        return _decision_problems(cls, name, value)
    if name == "verify_webhook":
        if value is True:
            return [f"{where}: accepted an empty webhook"]
        if value is not False:
            return [f"{where}: did not return false"]
        return []
    if name in {"receive", "parse_webhook"}:
        if value != ():
            return [f"{where}: did not return an empty tuple"]
        return []
    if name == "accept_challenge" and value is not None:
        return [f"{where}: did not return none"]
    if name == "handshake" and value is not None:
        return [f"{where}: did not return none"]
    return []


def _is_config(node: ast.AST) -> bool:
    if isinstance(node, ast.Attribute) and node.attr == "config":
        return True
    return isinstance(node, ast.Name) and node.id == "config"


def _config_keys(cls: type) -> set[str]:
    """Config keys the adapter's module reads. A comment is not a read."""
    module = sys.modules.get(cls.__module__)
    try:
        source = inspect.getsource(module) if module is not None else ""
    except (OSError, TypeError):
        return set()
    if not source:
        return set()
    keys: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr != "get" or not _is_config(node.func.value) or not node.args:
                continue
            key = node.args[0]
        elif isinstance(node, ast.Subscript) and _is_config(node.value):
            key = node.slice
        else:
            continue
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            keys.add(key.value)
    return keys


def _check_registries() -> object:
    """The registries a real start passes in."""
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start

    return registries_at_start(find_modules())


class CallLog(list):
    """The requests seen, and why some could not be.

    Clearing the requests between two methods keeps ``unobserved``.
    """

    def __init__(self) -> None:
        super().__init__()
        self.unobserved: list[str] = []


class _Observed:
    """A stand-in that takes no new attribute, seen from outside.

    Its ``request`` is counted. Another method of it could send without the
    check seeing it, so calling one is recorded as unobserved.
    """

    def __init__(self, inner: object, seen: object, calls: CallLog) -> None:
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_calls", calls)
        object.__setattr__(self, "request", seen)

    def __getattr__(self, name: str) -> object:
        found = getattr(object.__getattribute__(self, "_inner"), name)
        if callable(found):
            kind = type(object.__getattribute__(self, "_inner")).__name__
            object.__getattribute__(self, "_calls").unobserved.append(f"{kind}.{name}")
        return found

    def __setattr__(self, name: str, value: object) -> None:
        setattr(object.__getattribute__(self, "_inner"), name, value)


def counted(value: object, calls: CallLog) -> object:
    """*value*, or a proxy of it, with each request made through it recorded.

    The instance is patched where it allows that, so a request the stand-in
    makes itself is seen too. One that refuses the attribute, or drops it, is
    wrapped instead.
    """
    request = getattr(value, "request", None)
    # One object under two keys is observed once.
    if not inspect.iscoroutinefunction(request) or getattr(request, "_observes", None) is calls:
        return value

    async def seen(*args: object, **kwargs: object) -> object:
        calls.append(args[-1] if args else kwargs)
        return await request(*args, **kwargs)

    seen._observes = calls  # type: ignore[attr-defined]
    try:
        value.request = seen  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - whatever it raises, the proxy takes over
        pass
    if getattr(value, "request", None) is seen:
        return value
    return _Observed(value, seen, calls)


def stand_in_for_http(value: object, calls: CallLog) -> object:
    """A module's own client in place of the check's, seen or said to be unseen."""
    if inspect.iscoroutinefunction(getattr(value, "request", None)):
        return counted(value, calls)
    calls.unobserved.append(f"{type(value).__name__} has no async request method")
    return value


def unobserved_sentence(where: str, calls: CallLog) -> str:
    seen = ", ".join(sorted(set(calls.unobserved)))
    return note("stand_in_unobserved",
                f"{where}: the requests of its stand-in cannot be observed ({seen})")


def _adapter_config(cls: type, http: _RecordingHttp) -> dict[str, object]:
    """A recording client, plus every safe dependency this module reads.

    ``for_check`` on the class supplies the rest, such as the module's own
    simulator. A key this function already set stays.
    """
    # ``settings`` is reserved, as it is at run time: ``for_check`` cannot set it.
    config: dict[str, object] = {"http": http, "settings": _settings_reader(cls)}
    for key in _config_keys(cls):
        if key in _SAFE_CONFIG:
            config[key] = _SAFE_CONFIG[key]
    supply = getattr(cls, "for_check", None)
    if callable(supply):
        found = supply()
        if isinstance(found, dict):
            own = found.get("http", http)
            if own is not http:
                # The module's own client, such as its simulator: still counted.
                config["http"] = stand_in_for_http(own, http.calls)
            for key, value in found.items():
                if key != "http":
                    # The same object under another name is the same observed one.
                    config.setdefault(key, config["http"] if value is own else value)
    for key, value in lent_stand_ins(cls).items():
        config.setdefault(key, value)
    return config


def _method_wired(cls: type, name: str, options: dict[str, Option], class_wired: bool) -> bool:
    """A method option anchored at the method wins. Otherwise the class option."""
    anchor = f"py:{cls.__module__}:{cls.__qualname__}.{name}"
    found = [opt for opt in options.values() if opt.anchor == anchor]
    if found:
        return all(opt.status is Status.WIRED for opt in found)
    return class_wired


def _may_leave_out(
    cls: type, name: str, options: dict[str, Option], raised: str,
) -> bool:
    """Whether a network wired by its class option may leave *name* unwritten.

    It may when no option of the method's own says it works, it says so itself
    with ``NotWired`` for that class option, and the runtime needs it for
    nothing the module declares: it is no bound action's method, and not the
    fetch a module that is not on webhooks takes its messages with. At run time
    such a method refuses; it never passes as done.
    """
    from kazsocial.modules.conversations.ports import NetworkPort

    anchor = f"py:{cls.__module__}:{cls.__qualname__}.{name}"
    if (
        not issubclass(cls, NetworkPort) or raised != getattr(cls, "option_id", "")
        or any(option.anchor == anchor for option in options.values())
    ):
        return False
    if name == "fetch_new" and _intake_mode(cls) != "webhook":
        return False
    try:
        kinds = importlib.import_module(cls.__module__.split(".adapters.", 1)[0] + ".kinds")
    except ImportError:
        return False
    return not any(
        isinstance(row, tuple) and len(row) == 3 and row[1] == name
        for row in getattr(kinds, "ACTION_METHODS", ()) or ()
    )


def _issued(issue: object, *args: object) -> object:
    """A permit from the check factory, or None when this call has no factory."""
    if issue is None:
        return None
    return issue(*args)  # type: ignore[operator]


def _real_argument(name: str, issue: object = None) -> object:
    """One realistic value. It is a port type where the port has one, never a probe class."""
    from datetime import datetime, timezone
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        ConnectedAccountId, InteractionId, NetworkPersonId, OutgoingContent, ProposedAction,
    )

    text = "Hello from the harbour."
    now = datetime.now(timezone.utc)
    if name == "ctx":
        return Context(
            tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id="harbour-trace", workspace_id=WorkspaceId(new_id()),
        )
    if name == "permit":
        return _issued(
            issue, TenantId(new_id()), "conversations.reply", "x.network", str(uuid4()), "", "",
        )
    if name == "content":
        return OutgoingContent(text=text, language="en", extras={"effect_id": new_id()})
    if name == "proposed":
        return ProposedAction("conversations.reply", ConnectedAccountId(new_id()), text=text)
    if name in {"account_id", "connection_id"}:
        return ConnectedAccountId(new_id())
    if name in {"person_id"}:
        return NetworkPersonId(new_id())
    if name in {"interaction_id"}:
        return InteractionId(new_id())
    if name == "body":
        return text.encode()
    if name in {"headers", "query"}:
        return {"x-signature": "v1=harbour"}
    if name == "secret":
        return "harbour-secret"
    if name == "cursor":
        return "harbour-cursor"
    if name == "since":
        return now
    if name == "buttons":
        return ("Approve", "Reject")
    if name in {"limit"}:
        return 20
    if name == "text":
        return text
    return f"{name}-harbour"


def _connection_fixture(
    cls: type,
) -> tuple[tuple[str, ...], dict[str, str], bool]:
    """``fixtures.CONNECTION``: more secret reference names and settings; and whether it reads."""
    fixtures = _fixtures_of(cls.__module__.split(".adapters.", 1)[0])
    declared = getattr(fixtures, "CONNECTION", {})
    if not isinstance(declared, Mapping) or set(declared) - {"secret_refs", "settings"}:
        return (), {}, False
    names = declared.get("secret_refs", ())
    settings = declared.get("settings", {})
    if not (
        isinstance(names, list | tuple) and all(isinstance(name, str) for name in names)
        and isinstance(settings, Mapping)
        and all(isinstance(item, str) for pair in settings.items() for item in pair)
    ):
        return (), {}, False
    return tuple(names), dict(settings), True


def _stand_in_connection(
    option_id: str, names: tuple[str, ...] = (), settings: Mapping[str, str] | None = None,
) -> object:
    """A whole connection of the checked option. Its references resolve in the lent vault."""
    from uuid import uuid4

    from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
    from kazsocial.modules.security.ports import SecretRef, SecretRefId

    return ChannelConnection(
        id=ChannelConnectionId(uuid4()), kind=option_id.split(".", 1)[0], name="harbour",
        adapter=option_id, bot_identity="harbour-bot", settings=dict(settings or {}),
        secret_refs={
            name: SecretRef(SecretRefId(uuid4())).uri()
            for name in ("bot_token", "webhook_secret", *names)
        },
    )


def _call_values(network: str, issue: object = None) -> dict[str, object]:
    """One consistent call. The permit covers this tenant, account and network."""
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.channels.ports import Button, OutgoingCard
    from kazsocial.modules.conversations.ports import (
        ConnectedAccountId, OutgoingContent, content_digest,
    )

    tenant = TenantId(new_id())
    account = ConnectedAccountId(new_id())
    text = "Hello from the harbour."
    ctx = Context(
        tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()),
        trace_id="harbour-trace", workspace_id=WorkspaceId(new_id()),
    )
    return {
        "ctx": ctx,
        "permit": _issued(
            issue, tenant, "conversations.reply", network, str(account), "", content_digest(text),
        ),
        "account_id": account,
        "connection_id": account,
        "content": OutgoingContent(text=text, language="en", extras={"effect_id": new_id()}),
        "card": OutgoingCard(title="Approval", body=text, buttons=(Button("Approve", "yes"),)),
        "message": OutgoingCard(title="Approval", body=text),
        "chat_id": "harbour-chat",
        "text": text,
        "secret": "harbour-secret",
        "cursor": "harbour-cursor",
        "body": text.encode(),
        "headers": {"x-signature": "v1=harbour"},
        "query": {"hub.challenge": "harbour"},
        "connection": _stand_in_connection(network),
    }


def _parameter_hints(method: object) -> dict[str, object]:
    """Parameter types from the port. The port's annotation wins over an untyped override."""
    import typing

    func = method.__func__ if inspect.ismethod(method) else method
    name = getattr(func, "__name__", "")
    owners = list(type(method.__self__).__mro__) if inspect.ismethod(method) else []
    hints: dict[str, object] = {}

    def take(source: object, *, overwrite: bool) -> None:
        try:
            found = typing.get_type_hints(source)
        except Exception:  # noqa: BLE001 - an unresolved note is skipped
            found = dict(getattr(source, "__annotations__", {}) or {})
        for key, value in found.items():
            if key == "return":
                continue
            if overwrite or key not in hints:
                hints[key] = value

    for base in owners:
        if not (isinstance(base, type) and issubclass(base, Port) and base is not Port):
            continue
        defined = base.__dict__.get(name)
        if isinstance(defined, (staticmethod, classmethod)):
            defined = defined.__func__
        if defined is not None:
            take(defined, overwrite=True)
    take(func, overwrite=False)
    return hints


def _sample(hint: object, name: str, issue: object, network: str, depth: int = 0) -> object:
    """One value of *hint*. A permit still comes from the check factory."""
    import dataclasses
    import enum
    import types
    import typing
    from datetime import datetime, timezone
    from uuid import UUID, uuid4

    if depth > 6 or hint is None or hint is inspect.Parameter.empty:
        return _call_values(network, issue).get(name, _real_argument(name, issue))
    if getattr(hint, "__name__", "") == "Permit":
        return _real_argument("permit", issue)
    origin = typing.get_origin(hint)
    args = typing.get_args(hint)
    if origin is typing.Annotated:
        return _sample(args[0], name, issue, network, depth + 1)
    if origin is typing.Literal and args:
        return args[0]
    if origin is typing.Union or origin is types.UnionType:
        arms = [item for item in args if item is not type(None)]
        if not arms:
            return None
        return _sample(arms[0], name, issue, network, depth + 1)
    if origin in {tuple, list, set, frozenset}:
        if len(args) == 2 and args[1] is Ellipsis:
            inner = (_sample(args[0], name, issue, network, depth + 1),)
            if origin is tuple:
                return inner
            return origin(inner)
        if origin is tuple and args:
            return tuple(_sample(item, name, issue, network, depth + 1) for item in args)
        if origin is tuple:
            return ()
        inner = _sample(args[0], name, issue, network, depth + 1) if args else "harbour"
        return origin((inner,))
    if origin in {dict, typing.Mapping, typing.MutableMapping} or (
        isinstance(origin, type) and issubclass(origin, dict)
    ) or getattr(origin, "__name__", "") in {"Mapping", "MutableMapping"}:
        key_t = args[0] if args else str
        val_t = args[1] if len(args) > 1 else str
        return {
            _sample(key_t, "key", issue, network, depth + 1):
            _sample(val_t, name, issue, network, depth + 1),
        }
    supertype = getattr(hint, "__supertype__", None)
    if supertype is not None and callable(hint):
        return hint(_sample(supertype, name, issue, network, depth + 1))  # type: ignore[operator]
    if hint is str:
        if name in {"text", "body"}:
            return "Hello from the harbour."
        if name == "chat_id":
            return "harbour-chat"
        if name == "action":
            return "conversations.reply"
        return f"{name}-harbour" if name else "harbour"
    if hint is bytes:
        return b"Hello from the harbour."
    if hint is int:
        return 20
    if hint is float:
        return 1.0
    if hint is bool:
        return True
    if hint is UUID:
        return uuid4()
    if hint is datetime:
        return datetime.now(timezone.utc)
    if isinstance(hint, type) and issubclass(hint, enum.Enum):
        return next(iter(hint))
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        try:
            field_hints = typing.get_type_hints(hint)
        except Exception:  # noqa: BLE001 - build from the field's own note
            field_hints = {}
        kwargs: dict[str, object] = {}
        for field in dataclasses.fields(hint):
            has_default = (
                field.default is not dataclasses.MISSING
                or field.default_factory is not dataclasses.MISSING
            )
            if has_default:
                continue
            kwargs[field.name] = _sample(
                field_hints.get(field.name, field.type), field.name, issue, network, depth + 1,
            )
        try:
            return hint(**kwargs)  # type: ignore[operator]
        except Exception:  # noqa: BLE001 - a value the type rejects falls back
            return _call_values(network, issue).get(name, _real_argument(name, issue))
    if isinstance(hint, str):
        return _call_values(network, issue).get(name, _real_argument(name, issue))
    return _call_values(network, issue).get(name, _real_argument(name, issue))


_UNSHARED = object()


def _reachable_args(
    method: object, network: str = "x.network", issue: object = None,
    connection: object = None,
) -> tuple[list[object], dict[str, object]]:
    """Present arguments of the port's own types, so a new method cannot be missed.

    The values are built from the port's annotations. One permit covers the
    context and the account. A type named ``_Arg`` is not among them.
    ``issue`` is the check factory. This module does not construct a permit.
    """
    shared = _call_values(network, issue)
    if connection is not None:
        shared["connection"] = connection
    hints = _parameter_hints(method)
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for p in inspect.signature(method).parameters.values():  # type: ignore[arg-type]
        if p.name == "self":
            continue
        hint = hints.get(p.name)
        current = shared.get(p.name, _UNSHARED)
        if hint is None or (current is not _UNSHARED and _result_matches(current, hint)):
            value = current if current is not _UNSHARED else _real_argument(p.name, issue)
        else:
            value = _sample(hint, p.name, issue, network)
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            args.append(value)
        elif p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = value
    return args, kwargs


def _outside_adapter(cls: type) -> bool:
    """Built-in adapters stay on the class option while single methods are stubs.

    An outside module does not get that exception. A wired method has to answer.
    """
    return not cls.__module__.startswith("kazsocial.modules.")


class _RepeatedHeader(dict):
    """A mapping that presents one header twice."""

    def __init__(self) -> None:
        super().__init__({"x-signature": "one"})

    def items(self):  # type: ignore[override]
        yield ("x-signature", "one")
        yield ("x-signature", "two")

    def __iter__(self):  # type: ignore[override]
        yield "x-signature"
        yield "x-signature"


def _hostile_bodies() -> tuple[tuple[str, bytes], ...]:
    """Bodies a webhook must survive. Each label is the case the check names."""
    deep = (b"[" * 64) + (b"]" * 64)
    huge = b'{"n": ' + (b"9" * 8000) + b"}"
    return (
        ("empty", b""),
        ("not utf-8", b"\xff"),
        ("wrong shape", b"[]"),
        ("wrong shape", b'"nope"'),
        ("wrong shape", b"1"),
        ("wrong shape", b"null"),
        ("wrong shape", b'{"a": []}'),
        ("deep nesting", deep),
        ("nul", b"\x00{}"),
        ("lone surrogate", b'{"name": "\\ud800"}'),
        ("oversized number", huge),
    )


def _call_parts(
    method: object, values: dict[str, object], issue: object = None,
) -> tuple[list[object], dict[str, object]]:
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for p in inspect.signature(method).parameters.values():  # type: ignore[arg-type]
        if p.name == "self":
            continue
        value = values[p.name] if p.name in values else _real_argument(p.name, issue)
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            args.append(value)
        elif p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = value
    return args, kwargs


def _call_method(loop: asyncio.AbstractEventLoop, method: object, values: dict[str, object],
                 issue: object = None) -> object:
    args, kwargs = _call_parts(method, values, issue)
    result = method(*args, **kwargs)  # type: ignore[operator]
    if inspect.isawaitable(result):
        result = loop.run_until_complete(result)
    return result


def hostile_webhook_problems(
    loop: asyncio.AbstractEventLoop,
    verify: object,
    receive: object,
    where: str,
    signed: Mapping[str, str] | None = None,
    issue: object = None,
    sign: Callable[[bytes], Mapping[str, str]] | None = None,
) -> list[str]:
    """Hostile bodies. Verification is false and does not raise.

    An unsigned body is not parsed. After a signature that still verifies,
    a malformed body is a typed refusal or an empty read, never an arbitrary
    exception. *sign* signs each body as the platform would, so ``receive`` is
    tried with them. Without it the fixture's *signed* headers are reused, and
    a verifier that binds the body refuses every other body.
    """
    from kazsocial.kernel.errors import KazSocialError

    out: list[str] = []
    cases: list[tuple[str, object, bytes]] = [
        (label, {}, body) for label, body in _hostile_bodies()
    ]
    cases.append(("missing header", {}, b"{}"))
    cases.append(("repeated header", _RepeatedHeader(), b"{}"))
    for label, headers, body in cases:
        try:
            result = _call_method(loop, verify, {"headers": headers, "body": body, "query": {}}, issue)
        except Exception as exc:  # noqa: BLE001 - a verifier answers false, it does not raise
            out.append(note(
                "webhook_raised",
                f"{where}.verify_webhook: a webhook check raised {type(exc).__name__} on {label}",
            ))
            continue
        if result is not False:
            out.append(note(
                "accepted_a_hostile_webhook",
                f"{where}.verify_webhook: accepted a hostile webhook ({label})",
            ))
    if not (signed or sign) or receive is None:
        return out
    for label, _headers, body in cases:
        if sign is None:
            headers = dict(signed)
        else:
            try:
                headers = dict(sign(body))
            except Exception as exc:  # noqa: BLE001 - reported as a problem
                out.append(note(
                    "webhook_signer_failed",
                    f"{where}: fixtures.sign raised {type(exc).__name__} on {label}",
                ))
                return out
        try:
            accepted = _call_method(
                loop, verify, {"headers": dict(headers), "body": body, "query": {}}, issue,
            )
        except Exception as exc:  # noqa: BLE001 - a verifier answers false, it does not raise
            out.append(note(
                "webhook_raised",
                f"{where}.verify_webhook: a webhook check raised {type(exc).__name__} on {label}",
            ))
            continue
        if accepted is not True:
            continue
        try:
            parsed = _call_method(
                loop, receive, {"headers": dict(headers), "body": body, "query": {}}, issue,
            )
        except KazSocialError:
            continue
        except Exception as exc:  # noqa: BLE001 - a typed refusal, not an arbitrary exception
            out.append(note(
                "webhook_arbitrary",
                f"{where}.receive: a signed malformed body raised {type(exc).__name__}, "
                "an arbitrary exception",
            ))
        else:
            if parsed not in ((), None):
                out.append(note(
                    "parsed_a_malformed_signed_body",
                    f"{where}.receive: parsed a malformed signed body ({label})",
                ))
    return out


def _webhook_problems(
    loop: asyncio.AbstractEventLoop, method: object, where: str, issue: object = None,
) -> list[str]:
    """A verifier that accepts every nonempty body is not a verifier.

    Empty is already false. A missing signature, a wrong signature, a stale
    timestamp and a body that is not text must also be false.
    """
    cases = (
        {"body": b"{}", "headers": {}, "secret": "", "query": {}},
        {
            "body": b"{}",
            "headers": {
                "x-signature": "v0=not-a-signature",
                "x-slack-signature": "v0=not-a-signature",
                "x-slack-request-timestamp": "1",
            },
            "secret": "harbour-secret",
            "query": {},
        },
        {
            "body": b"\xff",
            "headers": {
                "x-signature": "v0=not-a-signature",
                "x-slack-signature": "v0=not-a-signature",
                "x-slack-request-timestamp": "1700000000",
            },
            "secret": "harbour-secret",
            "query": {},
        },
    )
    out: list[str] = []
    parameters = list(inspect.signature(method).parameters.values())  # type: ignore[arg-type]
    for case in cases:
        args: list[object] = []
        kwargs: dict[str, object] = {}
        for p in parameters:
            if p.name == "self":
                continue
            value = case[p.name] if p.name in case else _real_argument(p.name, issue)
            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
                args.append(value)
            elif p.kind is p.KEYWORD_ONLY:
                kwargs[p.name] = value
        try:
            result = method(*args, **kwargs)
            if inspect.isawaitable(result):
                result = loop.run_until_complete(result)
        except Exception as exc:  # noqa: BLE001 - a verifier answers false, it does not raise
            out.append(note(
                "webhook_raised",
                f"{where}.verify_webhook: a webhook check raised {type(exc).__name__}",
            ))
            continue
        if result is True:
            out.append(note(
                "accepted_a_webhook_that_was_not_signed",
                f"{where}.verify_webhook: accepted a webhook that was not signed",
            ))
    return out


def _intake_mode(cls: type) -> str | None:
    """``kinds.INTAKE`` when the module declares polling, stream, or webhook."""
    package = cls.__module__.split(".adapters.", 1)[0]
    try:
        kinds = importlib.import_module(package + ".kinds")
    except ImportError:
        return None
    intake = getattr(kinds, "INTAKE", None)
    if intake in {"polling", "stream", "webhook"}:
        return str(intake)
    return None


def _can_accept_webhook(method: object) -> bool:
    """True when ``verify_webhook`` can return true. A constant false cannot.

    A body that cannot be read is treated as able to accept. The check fails
    closed. A polling module is not excused by skipping the signed fixture.
    """
    try:
        source = textwrap.dedent(inspect.getsource(method))
        tree = ast.parse(source)
    except (OSError, TypeError, SyntaxError):
        return True
    for node in ast.walk(tree):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        value = node.value
        if not (isinstance(value, ast.Constant) and value.value is False):
            return True
    return False


def _signer(cls: type) -> Callable[[bytes], Mapping[str, str]] | None:
    """``fixtures.sign`` when the module offers one. It signs any body."""
    name = cls.__module__.split(".adapters.", 1)[0] + ".fixtures"
    try:
        source = importlib.import_module(name)
    except ImportError:
        return None
    found = getattr(source, "sign", None)
    return found if callable(found) else None


def _prepare_fixture(method: object, fixture: Mapping[str, object]) -> None:
    """The fixture's clock, so a body its signer signs is current."""
    when = fixture.get("timestamp")
    _prepare_webhook(method, when if isinstance(when, str) else "", stale=False)


def _signed_fixture(cls: type) -> dict[str, object] | None:
    """The module's own signed webhook, from ``fixtures.SIGNED_WEBHOOK``.

    A timestamp is not required here. The caller asks for one, or for the
    page that says the platform sends none.
    """
    package = cls.__module__.split(".adapters.", 1)[0]
    name = package + ".fixtures"
    try:
        source = importlib.import_module(name)
    except ImportError as exc:
        if isinstance(exc, ModuleNotFoundError) and exc.name == name:
            return None
        return None
    found = getattr(source, "SIGNED_WEBHOOK", None)
    if not isinstance(found, dict):
        return None
    secret = found.get("secret")
    body = found.get("body")
    headers = found.get("headers")
    if not isinstance(secret, str) or not secret:
        return None
    if not isinstance(body, (bytes, bytearray)) or not body:
        return None
    if not isinstance(headers, dict):
        return None
    return found


def _https_page(value: object) -> str:
    """A page URL, or '' when *value* is not one."""
    if isinstance(value, str) and value.startswith("https://") and len(value) > len("https://"):
        return value
    return ""


def _pure_refusal(method: object) -> bool:
    """True when *method* only deletes names and returns False.

    That is the pure stub. It has no signature to prove. A method that calls
    anything else is a verifier.
    """
    try:
        source = textwrap.dedent(inspect.getsource(method))
        tree = ast.parse(source)
    except (OSError, TypeError, SyntaxError):
        return False
    fn = tree.body[0] if tree.body else None
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    body = [
        node for node in fn.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    ]
    if not body:
        return False
    for node in body[:-1]:
        if not isinstance(node, ast.Delete):
            return False
    last = body[-1]
    return (
        isinstance(last, ast.Return)
        and isinstance(last.value, ast.Constant)
        and last.value.value is False
    )


def _other_secret(found: dict[str, object], secret: str) -> str:
    """A different secret of the same shape. Appending ``x`` breaks hex and base64."""
    given = found.get("wrong_secret")
    if isinstance(given, str) and given and given != secret:
        return given
    if re.fullmatch(r"[0-9a-fA-F]{2,}", secret):
        last = secret[-1]
        return secret[:-1] + ("0" if last.lower() != "0" else "1")
    import base64

    try:
        raw = base64.b64decode(secret, validate=True)
    except (ValueError, TypeError):
        raw = b""
    if raw and base64.b64encode(raw).decode("ascii").rstrip("=") == secret.rstrip("="):
        flipped = bytes([raw[0] ^ 0x01]) + raw[1:]
        return base64.b64encode(flipped).decode("ascii")
    last = secret[-1]
    return secret[:-1] + ("y" if last != "y" else "z")


def _invoke(loop: asyncio.AbstractEventLoop, method: object, values: dict[str, object]) -> object:
    """Call *method* with the values it declares. A missing name is omitted when it has a default."""
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for p in inspect.signature(method).parameters.values():  # type: ignore[arg-type]
        if p.name == "self":
            continue
        if p.name not in values:
            if p.default is inspect.Parameter.empty:
                args.append(None)
            continue
        value = values[p.name]
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
            args.append(value)
        elif p.kind is p.KEYWORD_ONLY:
            kwargs[p.name] = value
    result = method(*args, **kwargs)  # type: ignore[operator]
    if inspect.isawaitable(result):
        result = loop.run_until_complete(result)
    return result


#: What ``config["secret"]`` holds while a signed webhook is checked. A verifier
#: that reads the setting finds this, not the account's secret, and refuses.
_DECOY_SECRET = "made-up-setting-no-account-has"


def _prepare_webhook(method: object, timestamp: str, *, stale: bool) -> None:
    """A secret no account has, and the clock: the fixture's, or far from it."""
    inst = getattr(method, "__self__", None)
    config = getattr(inst, "config", None)
    if not isinstance(config, dict):
        return
    config["secret"] = _DECOY_SECRET
    moment = _epoch_seconds(timestamp)
    if moment is None:
        return
    config["now"] = moment + 10_000 if stale else moment


#: Seconds reach this in the year 5138; milliseconds passed it in 1973.
_MILLISECONDS_FROM = 100_000_000_000

#: What the check puts in an adapter's config that no running adapter has.
_ONLY_IN_THE_CHECK = ("now", "secret")


def _epoch_seconds(timestamp: str) -> int | None:
    """A fixture's clock, or None when it is not whole epoch seconds."""
    if not (timestamp.isascii() and timestamp.isdigit() and len(timestamp) <= 12):
        return None
    moment = int(timestamp)
    return moment if moment < _MILLISECONDS_FROM else None


class _Running(dict):
    """A config without what only the check puts in it, that notes a read of those."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self.read: set[str] = set()

    def __missing__(self, key: str) -> object:
        if key in _ONLY_IN_THE_CHECK:
            self.read.add(key)
        raise KeyError(key)


def _raises(step: Callable[[], object]) -> Exception | None:
    try:
        step()
    except Exception as exc:  # noqa: BLE001 - what it raised is the answer
        return exc
    return None


def _run_time_problem(
    loop: asyncio.AbstractEventLoop, method: object, where: str, secret: str,
    headers: dict, body: bytes,
) -> list[str]:
    """The verifier and the parser once more, with the config a running adapter has."""
    inst = getattr(method, "__self__", None)
    config = getattr(inst, "config", None)
    if not isinstance(config, dict):
        return []
    from kazsocial.modules.conversations.ports import verifying_with

    steps = (
        lambda: _invoke(loop, method, {
            "headers": headers, "body": body, "secret": secret, "query": {},
        }),
        lambda: _parsed_ids(loop, method, headers, body),
    )
    with verifying_with(secret):
        for step in steps:
            saved = {key: config.pop(key) for key in _ONLY_IN_THE_CHECK if key in config}
            running = _Running(config)
            inst.config = running
            try:
                raised = _raises(step)
            finally:
                inst.config = config
                config.update(saved)
            # A read is named even when the adapter caught it. A raise counts
            # only when the same call passes with the check's keys back.
            if running.read:
                found = f"it read {', '.join(sorted(running.read))}"
            elif raised is not None and _raises(step) is None:
                found = f"it raised {type(raised).__name__}"
            else:
                continue
            return [note(
                "reads_a_setting_only_the_check_has",
                f"{where}.verify_webhook: without the check's clock and secret in the "
                f"config {found}",
            )]
    return []


def _parsed_ids(
    loop: asyncio.AbstractEventLoop, method: object, headers: dict, body: bytes,
) -> list[str] | None:
    """External ids from ``receive`` or ``parse_webhook``. None when the adapter has neither."""
    inst = getattr(method, "__self__", None)
    parse = getattr(inst, "receive", None)
    if parse is None:
        parse = getattr(inst, "parse_webhook", None)
    if not callable(parse):
        return None
    result = _invoke(loop, parse, {"headers": headers, "body": body, "query": {}})
    if not isinstance(result, tuple):
        return []
    return [str(getattr(item, "external_id", "")) for item in result]


def _need_problems(cls: type, where: str) -> list[str]:
    """What a module declares for the webhook entry is what the core understands."""
    from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer

    return [
        note(
            "webhook_need_unknown",
            f"{where}.{name}: not a {kind.__name__}, so every webhook would be refused",
        )
        for name, kind in (
            ("WEBHOOK_CHALLENGE", BodyChallenge), ("WEBHOOK_ANSWER", DeliveryAnswer),
        )
        if not isinstance(getattr(cls, name, None), kind | None)
    ]


def _channel_item_problems(
    loop: asyncio.AbstractEventLoop, method: object, where: str, headers: dict, body: bytes,
) -> list[str]:
    """The signed delivery, parsed, is what the approval desk reads."""
    import typing

    from kazsocial.modules.channels.ports import IncomingMessage

    parse = getattr(method, "__self__").parse_webhook
    at = f"{where}.parse_webhook"
    try:
        found = _invoke(loop, parse, {"headers": headers, "body": body})
    except Exception as exc:  # noqa: BLE001 - reported
        return [note("webhook_raised",
                     f"{at}: raised {type(exc).__name__} on the signed fixture")]
    if not isinstance(found, tuple):
        return [note("parsed_item_type",
                     f"{at}: returned {type(found).__name__}, not a tuple of IncomingMessage")]
    if not found:
        return [note(
            "parsed_no_message",
            f"{at}: the signed fixture parsed to no message, so what it returns was not "
            "checked. Give SIGNED_WEBHOOK a body it reads as a message or a button press",
        )]
    hints = typing.get_type_hints(IncomingMessage)
    out: list[str] = []
    for item in found:
        if not isinstance(item, IncomingMessage):
            out.append(note("parsed_item_type",
                            f"{at}: returned {type(item).__name__}, not IncomingMessage"))
            continue
        out.extend(
            note("parsed_item_type",
                 f"{at}: IncomingMessage.{name} is {type(getattr(item, name)).__name__}, "
                 "not the port's type")
            for name, hint in hints.items()
            if not _result_matches(getattr(item, name), hint)
        )
    return list(dict.fromkeys(out))


def _signed_webhook_problems(
    loop: asyncio.AbstractEventLoop, method: object, where: str, cls: type,
) -> list[str]:
    """A wired verifier accepts the module's own signature and parses that event.

    The fixture names the secret, the body and the headers. It names a timestamp,
    or ``no_timestamp`` as the page that says the platform sends none. Without
    that page the check does not skip the stale case. ``no_body_binding`` is the
    page that says the body is not signed. ``wrong_secret`` is another secret of
    the same shape. A pure ``return False`` on a built-in method is not a verifier.
    """
    found = _signed_fixture(cls)
    if found is None:
        if not _outside_adapter(cls) and _pure_refusal(method):
            return []
        return [note(
            "no_signed_webhook_fixture",
            f"{where}.verify_webhook: no signed webhook fixture",
        )]
    secret = str(found["secret"])
    body = bytes(found["body"])  # type: ignore[arg-type]
    headers = dict(found["headers"])  # type: ignore[arg-type]
    timestamp = found.get("timestamp")
    has_time = isinstance(timestamp, str) and bool(timestamp)
    page = _https_page(found.get("no_timestamp"))
    if not has_time and not page:
        return [note(
            "names_no_timestamp",
            f"{where}.verify_webhook: names no timestamp and does not say "
            "the platform sends none",
        )]
    when = str(timestamp) if has_time else ""
    if has_time and _epoch_seconds(when) is None:
        return [note(
            "timestamp_is_not_epoch_seconds",
            f"{where}.verify_webhook: the fixture's timestamp is not the clock in "
            "whole epoch seconds",
        )]
    out: list[str] = []
    url = str(found.get("url") or "")

    from kazsocial.modules.conversations.ports import verifying_with
    from kazsocial.modules.security.ports import addressed_as, keys_as

    def call(
        body: bytes, secret: str, headers: dict, *, stale: bool = False, at: str = url,
    ) -> object:
        # The secret and the address are given as the runtime gives them: the
        # argument for a staff channel, webhook_secret for a network. Never the
        # setting.
        _prepare_webhook(method, when, stale=stale)
        keys = str(found.get("keys") or "")
        with verifying_with(secret), addressed_as(at), keys_as(keys):
            return _invoke(loop, method, {
                "headers": headers, "body": body, "secret": secret, "query": {},
            })

    try:
        accepted = call(body, secret, headers)
    except Exception as exc:  # noqa: BLE001 - a verifier answers, it does not raise
        return [note(
            "webhook_raised",
            f"{where}.verify_webhook: a webhook check raised {type(exc).__name__}",
        )]
    if type(accepted) is not bool:
        out.append(note(
            "did_not_return_a_boolean",
            f"{where}.verify_webhook: did not return a boolean",
        ))
    elif accepted is not True:
        out.append(note(
            "rejected_its_signed_webhook",
            f"{where}.verify_webhook: rejected its signed webhook",
        ))
    try:
        if not _https_page(found.get("no_body_binding")):
            if call(body + b" ", secret, headers) is not False:
                out.append(note(
                    "accepted_an_altered_webhook_body",
                    f"{where}.verify_webhook: accepted an altered webhook body",
                ))
        if url and call(body, secret, headers, at=url + "x") is not False:
            out.append(note(
                "accepted_a_webhook_for_another_address",
                f"{where}.verify_webhook: the fixture names a signed address, and the "
                "webhook was accepted at another",
            ))
        if call(body, _other_secret(found, secret), headers) is not False:
            out.append(note(
                "accepted_a_webhook_signed_with_the_wrong_secret",
                f"{where}.verify_webhook: accepted a webhook signed with the wrong secret",
            ))
        if has_time and call(body, secret, headers, stale=True) is not False:
            out.append(note(
                "accepted_a_stale_webhook",
                f"{where}.verify_webhook: accepted a stale webhook",
            ))
    except Exception as exc:  # noqa: BLE001 - a refusal is false, not an exception
        out.append(note(
            "webhook_raised",
            f"{where}.verify_webhook: a webhook check raised {type(exc).__name__}",
        ))
    if accepted is True:
        _prepare_webhook(method, when, stale=False)
        with addressed_as(url):
            out.extend(_run_time_problem(loop, method, where, secret, headers, body))
        _prepare_webhook(method, when, stale=False)
    from kazsocial.modules.channels.ports import ChannelPort

    if issubclass(cls, ChannelPort):
        with verifying_with(secret):
            out.extend(_channel_item_problems(loop, method, where, headers, body))
    expected = found.get("external_id")
    if isinstance(expected, str) and expected:
        try:
            with verifying_with(secret):
                parsed = _parsed_ids(loop, method, headers, body)
        except Exception:  # noqa: BLE001 - a parser that raises parses nothing
            parsed = None
        if parsed is None or expected not in parsed:
            out.append(note(
                "did_not_parse_the_signed_event",
                f"{where}.verify_webhook: did not parse the signed event",
            ))
    return out


def _annotated_return(cls: type, name: str) -> object:
    """The port's declared return. An override cannot say something else.

    The most basic port that annotates the method decides. A method no port
    declares takes the first annotation the class hierarchy has.
    """
    import typing

    ports = [
        base for base in reversed(cls.__mro__)
        if issubclass(base, Port) and not issubclass(base, Adapter)
    ]
    for base in (*ports, *cls.__mro__):
        func = base.__dict__.get(name)
        if isinstance(func, (staticmethod, classmethod)):
            func = func.__func__
        if not callable(func):
            continue
        notes = getattr(func, "__annotations__", {})
        if "return" not in notes:
            continue
        try:
            return typing.get_type_hints(func).get("return", inspect.Signature.empty)
        except Exception:  # noqa: BLE001 - an unresolved note is still a name
            raw = notes["return"]
            if raw is None or raw == "None":
                return type(None)
            return raw if isinstance(raw, (type, str)) else inspect.Signature.empty
    return inspect.Signature.empty


def _result_label(expected: object) -> str:
    """A short name for a return annotation."""
    import types
    import typing

    if expected is type(None):
        return "None"
    element = _element(expected)
    if element is not None:
        return f"tuple[{element.__name__}, ...]"
    name = getattr(expected, "__name__", None)
    if isinstance(name, str) and name:
        return name
    origin = typing.get_origin(expected)
    if origin is typing.Union or origin is types.UnionType:
        return " | ".join(_result_label(item) for item in typing.get_args(expected))
    if isinstance(expected, str) and expected:
        return expected
    return "the port result"


def _element(expected: object) -> type | None:
    """The record type of ``tuple[Record, ...]``, or None for any other annotation."""
    import typing

    args = typing.get_args(expected)
    if typing.get_origin(expected) is tuple and args[1:] == (Ellipsis,) and is_dataclass(args[0]):
        return args[0]
    return None


def _result_matches(result: object, expected: object) -> bool:
    """Whether *result* is the port's declared return type."""
    import types
    import typing

    if expected is type(None) or expected is None:
        return result is None
    if expected is typing.Any:
        return True
    if isinstance(expected, str):
        head = expected.split("[", 1)[0].split("|", 1)[0].strip()
        return head in {"Any", "typing.Any"} or type(result).__name__ == head
    origin = typing.get_origin(expected)
    if origin is typing.Union or origin is types.UnionType:
        return any(_result_matches(result, item) for item in typing.get_args(expected))
    kind = origin if isinstance(origin, type) else expected
    if not isinstance(kind, type):
        return result is not None
    try:
        if not isinstance(result, kind):
            return False
    except TypeError:  # an annotation isinstance cannot take is not judged
        return True
    element = _element(expected)
    return element is None or all(isinstance(item, element) for item in result)


def _expects_sent_message(expected: object) -> bool:
    """True when the port says the result is a sent message."""
    import types
    import typing

    if expected == "SentMessage" or getattr(expected, "__name__", "") == "SentMessage":
        return True
    origin = typing.get_origin(expected)
    if origin is typing.Union or origin is types.UnionType:
        return any(_expects_sent_message(item) for item in typing.get_args(expected))
    return False


def _wired_result_problems(where: str, name: str, cls: type, result: object) -> list[str]:
    """A wired method returns the port's type. A sent message has an external id."""
    expected = _annotated_return(cls, name)
    if expected is inspect.Signature.empty:
        if result is None:
            return [f"{where}.{name}: a wired method returned nothing"]
        return []
    if not _result_matches(result, expected):
        got = "nothing" if result is None else type(result).__name__
        label = _result_label(expected)
        return [f"{where}.{name}: a wired method returned {got}, not {label}"]
    if not _expects_sent_message(expected):
        return []
    external = getattr(result, "external_id", None)
    if isinstance(external, str) and external.strip():
        return []
    return [f"{where}.{name}: a wired method returned SentMessage without an external id"]


def stub_problems(
    adapters: Iterable[type[Adapter]], options: dict[str, Option], issue: object = None,
) -> list[str]:
    """Check every adapter, stub or wired.

    A pure method is called with a fixture and its result is checked. It is
    not asked to raise ``NotWired``. Any other method is called with a
    recording HTTP client and the safe config keys its module reads, and with
    present arguments, so a send is reachable. A stub raises ``NotWired`` for
    its option id and does not call HTTP first. A method whose own option is
    wired, or whose class option is wired, returns the port's result type.
    A sent message carries a non-empty external id. A request recorded
    before ``NotWired`` is a problem either way. A method that is not wired
    may still raise ``NotWired``.
    """
    from kazsocial.modules.conversations.ports import NetworkPort

    out = []
    loop = asyncio.new_event_loop()
    registries = _check_registries()
    try:
        for cls in adapters:
            opt = options.get(getattr(cls, "option_id", ""))
            if opt is None:
                continue
            class_wired = opt.status is Status.WIRED
            where = f"{cls.__module__}:{cls.__qualname__}"
            http = _RecordingHttp(cls.__module__.split(".adapters.", 1)[0])
            try:
                inst = cls(_adapter_config(cls, http), registries=registries)
            except TypeError:
                try:
                    inst = cls(_adapter_config(cls, http))
                except TypeError:
                    try:
                        inst = cls()
                    except Exception as exc:  # noqa: BLE001 - reported as a problem
                        out.append(
                            f"{where}: does not build with no arguments ({type(exc).__name__})"
                        )
                        continue
                except Exception as exc:  # noqa: BLE001 - reported as a problem
                    out.append(f"{where}: does not build with no arguments ({type(exc).__name__})")
                    continue
            except Exception as exc:  # noqa: BLE001 - reported as a problem
                out.append(f"{where}: does not build with no arguments ({type(exc).__name__})")
                continue
            names, settings, readable = _connection_fixture(cls)
            if not readable:
                out.append(note(
                    "connection_fixture",
                    f"{where}: fixtures.CONNECTION is not {{'secret_refs': [<name>], "
                    "'settings': {<name>: <text>}}",
                ))
            connection = _stand_in_connection(cls.option_id, names, settings)
            for name in _port_methods(cls):
                method = getattr(inst, name)
                http.calls.clear()
                marked = _marked_pure(cls, name)
                wired = _method_wired(cls, name, options, class_wired)
                args, kwargs = (
                    _fixture_args(method) if marked
                    else _reachable_args(method, cls.option_id, issue, connection)
                )
                try:
                    result = method(*args, **kwargs)
                    if inspect.isasyncgen(result):
                        result = loop.run_until_complete(result.__anext__())
                    elif inspect.isawaitable(result):
                        result = loop.run_until_complete(result)
                except NotWired as exc:
                    if http.calls:
                        out.append(f"{where}.{name}: sent before raising NotWired")
                    if marked:
                        out.append(f"{where}.{name}: a pure method raised NotWired")
                    elif not wired and exc.option_id != cls.option_id:
                        out.append(f"{where}.{name}: raised NotWired({exc.option_id})")
                    elif (
                        wired and _outside_adapter(cls)
                        and not _may_leave_out(cls, name, options, exc.option_id)
                    ):
                        out.append(f"{where}.{name}: a wired method raised NotWired")
                except Exception as exc:  # noqa: BLE001 - reported as a problem
                    if type(exc).__name__ == "OutsideSocket":
                        out.append(f"{where}.{name}: opened a socket to {getattr(exc, 'host', '')}")
                        continue
                    if http.calls:
                        out.append(f"{where}.{name}: sent before raising {type(exc).__name__}")
                    if not wired or marked:
                        out.append(f"{where}.{name}: raised {type(exc).__name__}, not NotWired")
                    elif _outside_adapter(cls):
                        said = wired_failure(f"{where}.{name}", cls, exc)
                        if isinstance(exc, KeyError | RefusedBeforeEffect) and (
                            "connection" in inspect.signature(method).parameters
                        ):
                            said = note(
                                said.code,
                                f"{said}. The check's connection holds bot_token and "
                                "webhook_secret: name any other reference or setting in "
                                "fixtures.CONNECTION",
                                **said.fields,
                            )
                        out.append(said)
                else:
                    if http.calls and (not wired or marked):
                        out.append(f"{where}.{name}: sent from a stub")
                    if marked:
                        out.extend(_pure_result_problems(cls, name, result))
                        if name == "verify_webhook":
                            out.extend(_webhook_problems(loop, method, where, issue))
                            parser = getattr(inst, "receive", None)
                            if parser is None:
                                parser = getattr(inst, "parse_webhook", None)
                            from kazsocial.modules.conversations.ports import verifying_with

                            signed_headers, signer, address = None, None, ""
                            if _intake_mode(cls) not in {"polling", "stream"} and wired:
                                fixture = _signed_fixture(cls)
                                headers = fixture.get("headers") if fixture else None
                                if isinstance(headers, dict):
                                    signed_headers = {
                                        str(key): str(value) for key, value in headers.items()
                                    }
                                    signer = _signer(cls)
                                    address = str(fixture.get("url") or "")
                                    if signer is not None:
                                        _prepare_fixture(method, fixture)
                                    elif (
                                        class_wired and issubclass(cls, NetworkPort)
                                        and _intake_mode(cls) == "webhook"
                                    ):
                                        out.append(note(
                                            "no_webhook_signer",
                                            f"{where}: no fixtures.sign, so receive was never "
                                            "tried with a signed malformed body",
                                        ))
                            from kazsocial.modules.security.ports import addressed_as

                            out.extend(_need_problems(cls, where))
                            with addressed_as(address), (
                                verifying_with(str(fixture["secret"]))
                                if signer is not None else nullcontext()
                            ):
                                out.extend(hostile_webhook_problems(
                                    loop, method, parser, where, signed=signed_headers,
                                    issue=issue, sign=signer,
                                ))
                            intake = _intake_mode(cls)
                            if intake in {"polling", "stream"}:
                                if _can_accept_webhook(method):
                                    out.append(note(
                                        "accepts_webhook",
                                        f"{where}.verify_webhook: intake is {intake}, "
                                        "and a webhook was accepted",
                                    ))
                            elif wired:
                                out.extend(_signed_webhook_problems(loop, method, where, cls))
                    elif not wired:
                        out.append(note(
                            "returned_instead_of_raising_notwired",
                            f"{where}.{name}: returned instead of raising NotWired",
                        ))
                    else:
                        out.extend(_wired_result_problems(where, name, cls, result))
            if http.calls.unobserved:
                out.append(unobserved_sentence(where, http.calls))
    finally:
        loop.close()
    return out


def running_stub_problems(options: Iterable[Option]) -> list[str]:
    """A module-level function marked stub must call ``not_wired``.

    A method is not checked here. ``stub_problems`` calls adapter methods.
    This check reads the function. It does not call it: a service call needs
    a tenant and a database, and a successful call writes.
    """
    from kazsocial.options.anchors import resolve_py

    out: list[str] = []
    for opt in options:
        if opt.status is not Status.STUB or not opt.anchor.startswith("py:"):
            continue
        try:
            obj = resolve_py(opt.anchor.removeprefix("py:"))
        except LookupError:
            continue
        if not inspect.isfunction(obj) or obj.__qualname__ != obj.__name__:
            continue
        try:
            source = inspect.getsource(obj)
        except (OSError, TypeError):
            out.append(f"{opt.id}: service body cannot be read")
            continue
        try:
            tree = ast.parse(textwrap.dedent(source))
        except SyntaxError:
            out.append(f"{opt.id}: service body cannot be read")
            continue
        if not _calls_not_wired(tree):
            out.append(opt.id)
    return sorted(out)


# -- source rules -----------------------------------------------------------

def _imports(tree: ast.Module, modname: str, is_package: bool) -> list[tuple[str, int, bool]]:
    """(imported module, line, at module top) for every import in *tree*."""
    top = {id(node) for node in tree.body}
    out = []
    base = modname.split(".") if is_package else modname.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend((alias.name, node.lineno, id(node) in top) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parent = base[: len(base) - node.level + 1]
                name = ".".join([*parent, node.module] if node.module else parent)
            else:
                name = node.module or ""
            out.append((name, node.lineno, id(node) in top))
    return out


def layer_of(modname: str) -> str | None:
    for layer in sorted(LAYERS, key=len, reverse=True):
        if modname == layer or modname.startswith(layer + "."):
            return layer
    return None


def layering_problems(sources: dict[str, tuple[str, bool]]) -> list[str]:
    """*sources*: module name -> (source text, is package)."""
    out = []
    for modname, (text, is_package) in sorted(sources.items()):
        if modname == "kazsocial":
            continue
        layer = layer_of(modname)
        if layer is None:
            out.append(f"{modname}: its package has no layer in options/gates.py LAYERS")
            continue
        own = layer
        if layer == "kazsocial.adapters":
            parts = modname.split(".")
            own = ".".join(parts[:3]) if len(parts) > 2 else layer
        allowed = (own, *LAYERS[layer])
        for name, line, _ in _imports(ast.parse(text), modname, is_package):
            if not name.startswith("kazsocial"):
                continue
            if name == "kazsocial" or not any(name == a or name.startswith(a + ".") for a in allowed):
                out.append(f"{modname}:{line} imports {name}")
    return out


def _import_time_imports(body: list[ast.stmt]) -> list[tuple[str, int]]:
    """Absolute imports that run when the module is imported (not in functions,
    not under ``if TYPE_CHECKING``)."""
    out: list[tuple[str, int]] = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Import):
            out.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if not node.level:
                out.append((node.module or "", node.lineno))
        elif isinstance(node, ast.If):
            if "TYPE_CHECKING" not in ast.unparse(node.test):
                out.extend(_import_time_imports(node.body))
            out.extend(_import_time_imports(node.orelse))
        else:
            for field in ("body", "orelse", "finalbody", "handlers"):
                inner = getattr(node, field, None)
                if isinstance(inner, list):
                    stmts = [s for s in inner if isinstance(s, ast.stmt)]
                    for handler in (h for h in inner if isinstance(h, ast.ExceptHandler)):
                        stmts.extend(handler.body)
                    out.extend(_import_time_imports(stmts))
    return out


def third_party_top_imports(sources: dict[str, tuple[str, bool]]) -> list[str]:
    """Imports of packages outside the standard library that run at import time."""
    allowed = set(sys.stdlib_module_names) | ROOT_ALLOWED
    out = []
    for modname, (text, _is_package) in sorted(sources.items()):
        for name, line in _import_time_imports(ast.parse(text).body):
            if name.split(".")[0] not in allowed:
                out.append(f"{modname}:{line} imports {name} at module top")
    return out


#: A vendor SDK lives in exactly one adapter package (AGENTS.md, "Third-party packages").
SDK_HOMES: dict[str, str] = {
    "xdk": "kazsocial.modules.networks.x.adapters",  # X's official SDK, only behind XApiPort
    "uvicorn": "kazsocial.adapters.server_uvicorn",  # the web server, only behind serve()
    "slack_sdk": "kazsocial.modules.channels.slack.adapters",  # Slack's official SDK
    "botbuilder": "kazsocial.modules.channels.teams.adapters",  # Microsoft Bot Framework SDK
    "psycopg": "kazsocial.modules.storage.adapters",  # Postgres driver, only behind the storage adapters
    "httpx": "kazsocial.modules.security.adapters",  # pinned HTTP client, only behind HttpClientPort
    "cryptography": "kazsocial.modules.security.adapters",  # signatures and ciphers, never hand-written
    "pypdf": "kazsocial.modules.knowledge.adapters",  # PDF text
    "docx": "kazsocial.modules.knowledge.adapters",  # python-docx: Word text
}


def outside_package_problems(sources: dict[str, tuple[str, bool]],
                             homes: dict[str, str] = SDK_HOMES) -> list[str]:
    """Third-party packages are imported only by adapters (anywhere in them, even
    inside methods), and a vendor SDK only by its own adapter package."""
    allowed = set(sys.stdlib_module_names) | ROOT_ALLOWED
    out = []
    for modname, (text, is_package) in sorted(sources.items()):
        parts = modname.split(".")
        in_adapters = modname.startswith("kazsocial.adapters.") or (
            modname.startswith("kazsocial.modules.") and "adapters" in parts)
        for name, line, _ in _imports(ast.parse(text), modname, is_package):
            root = name.split(".")[0]
            if not root or root in allowed:
                continue
            home = homes.get(root)
            if not in_adapters:
                out.append(note(
                    "outside_packages_only_in_adapters",
                    f"{modname}:{line} imports {name}: outside packages only in adapters",
                ))
            elif home and not (modname == home or modname.startswith(home + ".")):
                out.append(f"{modname}:{line} imports {name}: only {home} may use it")
    return out


_SOCKET_MODULES = ("socket", "http.client", "urllib.request")
_SOCKET_HOME = "kazsocial.modules.security.adapters"


def socket_problems(sources: dict[str, tuple[str, bool]]) -> list[str]:
    """No module outside security's adapters opens a socket or an HTTP connection."""
    out = []
    for modname, (text, _is_package) in sorted(sources.items()):
        if not modname.startswith("kazsocial."):
            continue
        if modname == _SOCKET_HOME or modname.startswith(_SOCKET_HOME + "."):
            continue
        for node in ast.walk(ast.parse(text)):
            hit = _socket_hit(node)
            if hit:
                out.append(f"{modname}:{node.lineno} {hit}")
    return out


def _socket_hit(node: ast.AST) -> str:
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name == "socket" or alias.name.startswith("socket."):
                return f"imports {alias.name}"
            if alias.name in _SOCKET_MODULES or any(alias.name.startswith(m + ".") for m in _SOCKET_MODULES):
                return f"imports {alias.name}"
    elif isinstance(node, ast.ImportFrom) and node.module:
        if node.module == "socket" or node.module.startswith("socket."):
            return f"imports {node.module}"
        if node.module in _SOCKET_MODULES or any(node.module.startswith(m + ".") for m in _SOCKET_MODULES):
            return f"imports {node.module}"
        if node.module == "asyncio" and any(alias.name == "open_connection" for alias in node.names):
            return "imports asyncio.open_connection"
    elif isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "open_connection":
            return "calls asyncio.open_connection"
        if isinstance(func, ast.Name) and func.id == "open_connection":
            return "calls open_connection"
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "socket":
            return f"calls socket.{func.attr}"
    return ""


def header_problems(files: dict[str, str]) -> list[str]:
    """Every file starts with a docstring and has ``from __future__ import annotations``."""
    out = []
    for name, text in sorted(files.items()):
        tree = ast.parse(text)
        first = tree.body[0] if tree.body else None
        if not (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            out.append(f"{name}: no module docstring")
        if not any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
                   and any(a.name == "annotations" for a in n.names) for n in tree.body):
            out.append(f"{name}: no 'from __future__ import annotations'")
    return out


def long_lines(files: dict[str, str], limit: int = 110) -> list[str]:
    return [f"{name}:{i}" for name, text in sorted(files.items())
            for i, line in enumerate(text.splitlines(), 1) if len(line) > limit]


def _assigned_names(target: ast.AST) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        names: list[str] = []
        for elt in target.elts:
            names.extend(_assigned_names(elt))
        return names
    if isinstance(target, ast.Starred):
        return _assigned_names(target.value)
    return []


def _type_check_only(test: ast.AST) -> bool:
    """True when *test* is ``TYPE_CHECKING``, so its body does not run."""
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _from_module(node: ast.ImportFrom, modname: str, is_package: bool) -> str:
    if not node.level:
        return node.module or ""
    base = modname.split(".") if is_package else modname.split(".")[:-1]
    parent = base[: len(base) - node.level + 1]
    parts = [*parent, node.module] if node.module else parent
    return ".".join(parts)


def _brought(place: tuple) -> str:
    if place[0] == "from":
        return f"{place[1]}.{place[2]}"
    return place[1]


def _hide(modname: str, line: int, name: str, place: tuple, earlier: int) -> str:
    return f"{modname}:{line} {name} hides {_brought(place)} imported at {earlier}"


def _apply_import(
    node: ast.Import | ast.ImportFrom, modname: str, is_package: bool,
    current: dict[str, tuple], star: list,
) -> list[str]:
    """Record one import. A name from a different place than the live import is a problem."""
    out: list[str] = []
    if isinstance(node, ast.Import):
        bindings = []
        for alias in node.names:
            bound = alias.asname or alias.name.split(".")[0]
            module = alias.name if alias.asname else alias.name.split(".")[0]
            bindings.append((bound, ("import", module), alias.lineno))
    else:
        module = _from_module(node, modname, is_package)
        bindings = []
        for alias in node.names:
            if alias.name == "*":
                bindings.append(("*", ("star", module), alias.lineno))
            else:
                bindings.append((alias.asname or alias.name, ("from", module, alias.name), alias.lineno))
    for bound, place, line in bindings:
        if bound == "*":
            for name, (held, held_line) in list(current.items()):
                if held[1] != place[1]:
                    out.append(_hide(modname, line, name, held, held_line))
            if star[0] is not None and star[0][0][1] != place[1]:
                earlier = star[0][1]
                out.append(f"{modname}:{line} import * hides names brought from {star[0][0][1]} at {earlier}")
            current.clear()
            star[0] = (place, line)
            continue
        if star[0] is not None and place[1] != star[0][0][1]:
            brought, earlier = star[0][0][1], star[0][1]
            out.append(f"{modname}:{line} {bound} hides a name import * from {brought} at {earlier}")
        held = current.get(bound)
        if held is not None and held[0] != place:
            out.append(_hide(modname, line, bound, held[0], held[1]))
        current[bound] = (place, line)
    return out


def _drop_assigned(node: ast.AST, current: dict[str, tuple]) -> None:
    targets: list[ast.AST] = []
    if isinstance(node, ast.Assign):
        targets.extend(node.targets)
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        targets.append(node.target)
    elif isinstance(node, ast.AugAssign):
        targets.append(node.target)
    elif isinstance(node, ast.Delete):
        targets.extend(node.targets)
    elif isinstance(node, (ast.For, ast.AsyncFor)):
        targets.append(node.target)
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        targets.extend(item.optional_vars for item in node.items if item.optional_vars is not None)
    elif isinstance(node, ast.TypeAlias):
        targets.append(node.name)
    for target in targets:
        for name in _assigned_names(target):
            current.pop(name, None)


def _walk_imports(
    stmts: list[ast.stmt], modname: str, is_package: bool,
    current: dict[str, tuple], star: list,
) -> list[str]:
    """Problems in *stmts*. *current* and *star* keep bindings that always run."""
    out: list[str] = []
    suites = (ast.Try, getattr(ast, "TryStar", ast.Try))
    for node in stmts:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            current.pop(node.name, None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            out.extend(_apply_import(node, modname, is_package, current, star))
        elif isinstance(node, ast.If):
            if _type_check_only(node.test):
                out.extend(_walk_imports(node.orelse, modname, is_package, current, star))
            else:
                out.extend(_walk_imports(node.body, modname, is_package, dict(current), [star[0]]))
                out.extend(_walk_imports(node.orelse, modname, is_package, dict(current), [star[0]]))
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
            _drop_assigned(node, current)
            fresh = dict(current)
            out.extend(_walk_imports(node.body, modname, is_package, fresh, [star[0]]))
            orelse = getattr(node, "orelse", [])
            out.extend(_walk_imports(orelse, modname, is_package, dict(current), [star[0]]))
        elif isinstance(node, suites):
            out.extend(_walk_imports(node.body, modname, is_package, dict(current), [star[0]]))
            for handler in node.handlers:
                branch = dict(current)
                if handler.name:
                    branch.pop(handler.name, None)
                out.extend(_walk_imports(handler.body, modname, is_package, branch, [star[0]]))
            out.extend(_walk_imports(node.orelse, modname, is_package, dict(current), [star[0]]))
            out.extend(_walk_imports(node.finalbody, modname, is_package, dict(current), [star[0]]))
        elif isinstance(node, ast.Match):
            for case in node.cases:
                out.extend(_walk_imports(case.body, modname, is_package, dict(current), [star[0]]))
        else:
            _drop_assigned(node, current)
    return out


def shadowed_import_problems(sources: dict[str, tuple[str, bool]]) -> list[str]:
    """A module-level import that hides a name an earlier import brought from another place.

    *sources* maps a module name to ``(source, is_package)``. Relative imports
    are resolved from that name. A function, a class, ``if TYPE_CHECKING`` and
    the other branch of ``if`` or ``try`` do not count: only an import that
    runs and covers a name still held from a different place.
    """
    out = []
    for modname, (text, is_package) in sorted(sources.items()):
        out.extend(_walk_imports(ast.parse(text).body, modname, is_package, {}, [None]))
    return out


# -- schema -----------------------------------------------------------------

GLOBAL_TABLES = frozenset({"tenants", "users", "user_identities", "user_credentials", "user_sessions",
                           "schema_migrations", "conv_private_kinds",
                           "profile_locks", "profile_module_requires", "profile_module_catalog",
                           "setting_bounds", "public_actions", "profile_rule_installs"})
#: Global tables that may name a tenant: the tenants themselves.
TENANT_NAMING_GLOBALS = frozenset({"tenants"})
_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([a-z_][a-z0-9_]*)\s*\(", re.IGNORECASE)


def table_bodies(sql: str) -> dict[str, str]:
    """Table name -> the text between its parentheses."""
    out = {}
    for match in _TABLE.finditer(sql):
        depth, i = 1, match.end()
        while depth and i < len(sql):
            depth += {"(": 1, ")": -1}.get(sql[i], 0)
            i += 1
        out[match.group(1).lower()] = sql[match.end(): i - 1]
    return out


def schema_problems(sql: str, global_tables: frozenset[str] = GLOBAL_TABLES) -> list[str]:
    """Tenant tables carry tenant_id, row security on and forced, and a policy."""
    out = []
    low = sql.lower()
    bodies = table_bodies(sql)
    for gt in sorted(global_tables - set(bodies)):
        out.append(f"global table {gt} is missing")
    for name, body in sorted(bodies.items()):
        if name in global_tables:
            if re.search(r"\btenant_id\b", body.lower()) and name not in TENANT_NAMING_GLOBALS:
                out.append(f"{name}: a global table has tenant_id")
            continue
        if not re.search(r"\btenant_id\s+uuid\s+not\s+null", body.lower()):
            out.append(f"{name}: no 'tenant_id uuid not null'")
        if not re.search(rf"alter\s+table\s+(only\s+)?{name}\s+enable\s+row\s+level\s+security", low):
            out.append(f"{name}: row level security not enabled")
        if not re.search(rf"alter\s+table\s+(only\s+)?{name}\s+force\s+row\s+level\s+security", low):
            out.append(f"{name}: row level security not forced")
        if not re.search(rf"create\s+policy\s+\w+\s+on\s+{name}\b", low):
            out.append(f"{name}: no row security policy")
    return out


_FUNCTION_BODY = re.compile(
    r"create\s+(?:or\s+replace\s+)?function\s+(kazsocial_[a-z0-9_]+)\s*\([^)]*\)"
    r".*?as\s+\$\$(.*?)\$\$",
    re.IGNORECASE | re.DOTALL,
)
_READS_TABLE = re.compile(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", re.IGNORECASE)
_BEFORE_TRIGGER = re.compile(
    r"create\s+trigger\s+[a-z0-9_]+\s+before\s+"
    r"((?:insert|update|delete|truncate|or|\s)+)\s+on\s+([a-z_][a-z0-9_]*)",
    re.IGNORECASE,
)
_RULE_EVENTS = frozenset({"insert", "update", "delete", "truncate"})


def rule_table_gaps(sql: str) -> list[str]:
    """Tables a rule guard reads, without a before-trigger for every change.

    A rule guard calls ``kazsocial_require_rules`` or is ``kazsocial_rules_digest``.
    ``conv_private_kinds`` is included: emptying it lets a private kind be stored
    as public. Each such table needs insert, update, delete and truncate.
    """
    bodies: dict[str, str] = {}
    for match in _FUNCTION_BODY.finditer(sql):
        bodies[match.group(1).lower()] = match.group(2)
    tables: set[str] = set()
    created = set(table_bodies(sql))
    for name, body in bodies.items():
        guard = name == "kazsocial_rules_digest" or "kazsocial_require_rules" in body.lower()
        if guard:
            tables.update(name.lower() for name in _READS_TABLE.findall(body))
        if re.search(r"\bconv_private_kinds\b", body, re.IGNORECASE):
            tables.add("conv_private_kinds")
    tables &= created
    covered: dict[str, set[str]] = {}
    for match in _BEFORE_TRIGGER.finditer(sql):
        events = set(re.findall(r"insert|update|delete|truncate", match.group(1), re.IGNORECASE))
        covered.setdefault(match.group(2).lower(), set()).update(event.lower() for event in events)
    out = []
    for table in sorted(tables):
        have = covered.get(table, set())
        for event in sorted(_RULE_EVENTS - have):
            out.append(f"{table}: no {event} trigger")
    return out


def documented_tables(doc: str) -> set[str]:
    """Table names in docs/06-architecture.md's data model."""
    section = doc.split("## Data model", 1)[1].split("\n## ", 1)[0]
    names: set[str] = set()
    in_table = False
    global_paragraph = re.search(r"\*\*Global tables\*\*.*?(?:\n\n|\Z)", section, re.DOTALL)
    if global_paragraph:
        names.update(n for n in re.findall(r"`([a-z_][a-z0-9_]*)`", global_paragraph.group(0))
                     if n != "tenant_id")
    for line in section.splitlines():
        if line.startswith("| Group | Tables |"):
            in_table = True
            continue
        if in_table and line.startswith("|") and not line.startswith("|---"):
            names.update(re.findall(r"`([a-z_][a-z0-9_]*)`", line.split("|")[2]))
        elif in_table and not line.startswith("|"):
            in_table = False
    return names
