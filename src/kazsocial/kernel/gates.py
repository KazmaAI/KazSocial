"""The checkers behind ``tests/test_kernel_gates.py``: the rules every module follows.

The rules are in docs/08-modules.md, "The rules". Each checker takes plain
inputs (modules found by the loader, or module sources) and returns the
problems it finds, sorted, so the tests can run it on the real code and on
deliberately broken samples. A checker never fixes anything.

While the code moves, two allowances hold, and both end with the move: a
module may import the legacy contracts in ``kazsocial.ports`` (:data:`LEGACY_CONTRACTS`),
and a module's table may reference a table of the legacy migrations.
"""

from __future__ import annotations

import ast
import dataclasses
import enum
import hashlib
import importlib
import inspect
import re
import sys
import types
import typing
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Final

from kazsocial.kernel import KERNEL_PACKAGES
from kazsocial.kernel.loader import ModuleInfo, dependency_graph, find_loop
from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.manifest import PLATFORM_LAYER, ContractStatus
from kazsocial.kernel.registry import table_owners
from kazsocial.kernel.sql import MIGRATIONS_DIR, migration_files, module_sql, table_bodies
from kazsocial.kernel.versions import KERNEL_VERSION, satisfies

#: Legacy contracts a module may import until they move into modules.
LEGACY_CONTRACTS: Final = ("kazsocial.ports",)
#: The only package that may create a production :class:`~kazsocial.kernel.permit.Permit`.
PERMIT_ISSUER: Final = "kazsocial.modules.governor"
#: The check's private factory. ``Permit(...)`` is also allowed in this one module.
PERMIT_FACTORY: Final = "kazsocial.testing.permits"
_PERMIT_CLASS_MODULE: Final = "kazsocial.kernel.permit"
_CREATE = "creates a Permit; only governor may"
_OBTAINS = "obtains a Permit from the check factory; only governor may"
_PUBLIC_PERMIT = "a public function returns a new Permit; only governor may"
#: Global tables that may name a tenant: the tenants.
TENANT_NAMING_GLOBALS: Final = frozenset({"tenants"})

_MIGRATION_NAME = re.compile(r"(\d{4})_[a-z0-9_]+\.sql")
_REFERENCES = re.compile(r"\breferences\s+([a-z_][a-z0-9_]*)", re.IGNORECASE)
_READS = re.compile(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", re.IGNORECASE)
_BACKTICKED = re.compile(r"``([a-z_][a-z0-9_]*)``")
_CONSTRAINT_WORDS = frozenset({"unique", "foreign", "primary", "check", "constraint", "exclude"})


# -- reading sources ------------------------------------------------------------

def package_sources(package_dir: Path) -> dict[str, tuple[str, bool]]:
    """Module name -> (source, is a package), for every Python file under *package_dir*."""
    out = {}
    for path in sorted(package_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parts = list(path.relative_to(package_dir.parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        out[".".join(parts)] = (path.read_text(encoding="utf-8"), path.name == "__init__.py")
    return out


class _ImportSites(ast.NodeVisitor):
    """Every import of a file: (module, line, whether it runs when the file is imported)."""

    def __init__(self, modname: str, is_package: bool) -> None:
        self.base = modname.split(".") if is_package else modname.split(".")[:-1]
        self.lazy = 0
        self.found: list[tuple[str, int, bool]] = []

    def _function(self, node: ast.AST) -> None:
        self.lazy += 1
        self.generic_visit(node)
        self.lazy -= 1

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function
    visit_Lambda = _function

    def visit_If(self, node: ast.If) -> None:
        if "TYPE_CHECKING" in ast.unparse(node.test):
            self.lazy += 1
            for stmt in node.body:
                self.visit(stmt)
            self.lazy -= 1
            for stmt in node.orelse:
                self.visit(stmt)
        else:
            self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self.found.extend((alias.name, node.lineno, not self.lazy) for alias in node.names)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:
            parent = self.base[: len(self.base) - node.level + 1]
            name = ".".join([*parent, node.module] if node.module else parent)
        else:
            name = node.module or ""
        self.found.append((name, node.lineno, not self.lazy))


def import_sites(source: str, modname: str, is_package: bool) -> list[tuple[str, int, bool]]:
    """(imported module, line, runs at import time) for every import in *source*."""
    visitor = _ImportSites(modname, is_package)
    visitor.visit(ast.parse(source))
    return visitor.found


def _within(name: str, package: str) -> bool:
    return name == package or name.startswith(package + ".")


def _inside(path: Path, folder: Path) -> bool:
    return path != folder and folder in path.parents


def module_files(module: ModuleInfo, modules: Sequence[ModuleInfo]) -> list[tuple[str, Path, bool]]:
    """(module name, path, is a package) for each Python file of *module*, not of modules inside it."""
    nested = [m.path for m in modules if _inside(m.path, module.path)]
    out = []
    for path in sorted(module.path.rglob("*.py")):
        if "__pycache__" in path.parts or any(_inside(path, n) or path.parent == n for n in nested):
            continue
        parts = list(path.relative_to(module.path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        out.append((".".join([module.package, *parts]), path, path.name == "__init__.py"))
    return out


_CRYPTO_HASHES = frozenset({
    "sha512", "sha384", "sha3_256", "sha3_512", "blake2b", "blake2s", "new",
    "pbkdf2_hmac", "scrypt",
})
_CRYPTO_NAME = (
    "sign", "verify", "ed25519", "curve", "cipher", "encrypt", "decrypt",
    "hmac", "mac", "nonce",
)
_CRYPTO_BITS = (ast.Mod, ast.LShift, ast.RShift, ast.BitAnd, ast.BitXor)
_SECURITY_ADAPTERS = "kazsocial.modules.security.adapters"


def _crypto_int(node: ast.AST) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    return None


def _crypto_bindings(tree: ast.AST) -> dict[str, tuple[str, str]]:
    """Local name to ``(module, attribute)``. An alias is the same name."""
    found: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                found[alias.asname or root] = (root, "")
        elif isinstance(node, ast.ImportFrom) and node.module and node.names:
            module = node.module
            for alias in node.names:
                if alias.name == "*":
                    continue
                found[alias.asname or alias.name] = (module, alias.name)
    return found


def _crypto_target(node: ast.AST, bindings: Mapping[str, tuple[str, str]]) -> tuple[str, str]:
    """``(module, attribute)`` after imports and aliases. Attribute may be empty."""
    if isinstance(node, ast.Name):
        return bindings.get(node.id, (node.id, ""))
    if isinstance(node, ast.Attribute):
        base, attr = _crypto_target(node.value, bindings)
        if attr:
            return base, attr
        return base, node.attr
    return "", ""


def _crypto_digest(node: ast.AST, bindings: Mapping[str, tuple[str, str]]) -> str:
    """The hash name passed to ``hmac.new``, or ''."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    _base, attr = _crypto_target(node, bindings)
    if _crypto_target(node, bindings)[0] == "hashlib":
        return attr
    return ""


def _crypto_primitive(node: ast.AST) -> bool:
    """A function or class that both reads a key-sized int and does bit arithmetic."""
    name = getattr(node, "name", "")
    if not any(token in name.lower() for token in _CRYPTO_NAME):
        return False
    reads = False
    bits = False
    for child in ast.walk(node):
        if isinstance(child, ast.BinOp) and type(child.op) in _CRYPTO_BITS:
            bits = True
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if (
            isinstance(func, ast.Attribute) and func.attr == "from_bytes"
            and isinstance(func.value, ast.Name) and func.value.id == "int"
        ):
            reads = True
    return reads and bits


def _crypto_in_tree(tree: ast.AST, where: str) -> list[str]:
    found: list[str] = []
    bindings = _crypto_bindings(tree)

    def add(line: int, detail: str) -> None:
        found.append(f"hand-written cryptography: {where}:{line} {detail}")

    def forbidden_hash(node: ast.AST) -> str:
        base, attr = _crypto_target(node, bindings)
        if base == "hashlib" and attr in _CRYPTO_HASHES:
            return attr
        return ""

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            base, attr = _crypto_target(node.func, bindings)
            if (base, attr) in {("pow", ""), ("builtins", "pow")} and len(node.args) == 3:
                add(node.lineno, "pow with a modulus")
            elif base == "hmac" and attr == "digest":
                add(node.lineno, "hmac.digest")
            elif base == "hmac" and attr == "new" and len(node.args) >= 3:
                digest = _crypto_digest(node.args[2], bindings)
                if digest in _CRYPTO_HASHES:
                    add(node.lineno, f"hmac.new {digest}")
            named = forbidden_hash(node.func)
            if named:
                add(node.lineno, f"hashlib.{named}")
        elif isinstance(node, (ast.Attribute, ast.Name)):
            named = forbidden_hash(node)
            if named:
                add(node.lineno, f"hashlib.{named}")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            base_int = _crypto_int(node.left)
            exponent = _crypto_int(node.right)
            if base_int is not None and exponent is not None and exponent >= 64:
                add(node.lineno, f"power {exponent}")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift):
            amount = _crypto_int(node.right)
            if amount is not None and amount >= 64:
                add(node.lineno, f"shift {amount}")
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            if node.value.bit_length() > 64:
                add(node.lineno, "integer wider than 64 bits")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if _crypto_primitive(node):
                add(node.lineno, f"{node.name} implements a primitive")
    return found


def crypto_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """Hand-written cryptography in a module's own files.

    Tests may carry a published vector. The security adapters are the one
    home of the ``cryptography`` package. Every other file calls a primitive;
    it does not implement one.
    """
    out: list[str] = []
    for module in modules:
        for modname, path, _is_package in module_files(module, modules):
            if not modname.startswith(module.package):
                continue
            if modname == _SECURITY_ADAPTERS or modname.startswith(_SECURITY_ADAPTERS + "."):
                continue
            relative = path.relative_to(module.path)
            if "tests" in relative.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError):
                continue
            out.extend(_crypto_in_tree(tree, modname))
    return sorted(out)


# -- rule 1: the kernel imports nothing from any module -------------------------

def kernel_import_problems(sources: Mapping[str, tuple[str, bool]]) -> list[str]:
    """Kernel files import only the kernel (and the standard library)."""
    out = []
    for modname, (text, is_package) in sources.items():
        if not any(_within(modname, k) for k in KERNEL_PACKAGES):
            continue
        for name, line, _ in import_sites(text, modname, is_package):
            if _within(name, "kazsocial") and not any(_within(name, k) for k in KERNEL_PACKAGES):
                out.append(f"{modname}:{line} imports {name}")
    return sorted(out)


# -- module shape ---------------------------------------------------------------

def shape_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """Each module is a package with its ports, and no module lies inside another."""
    out = []
    for module in modules:
        if not (module.path / "__init__.py").is_file():
            out.append(f"{module.id}: no __init__.py")
        if not (module.path / "ports.py").is_file():
            out.append(f"{module.id}: no ports.py")
        for other in modules:
            if _inside(module.path, other.path):
                out.append(f"{module.id}: lies inside the module {other.id}")
    return sorted(out)


# -- rule 3: dependencies -------------------------------------------------------

def dependency_problems(modules: Sequence[ModuleInfo], kernel_version: str = KERNEL_VERSION) -> list[str]:
    """No unknown or self dependencies, nothing from a higher layer, no loops, a fitting kernel."""
    out = []
    layers = {m.id: m.manifest.layer for m in modules}
    for module in modules:
        man = module.manifest
        deps = (*man.requires, *man.optional)
        if module.id in deps:
            out.append(f"{module.id}: depends on itself")
        out.extend(f"{module.id}: '{d}' is both required and optional"
                   for d in sorted(set(man.requires) & set(man.optional)))
        out.extend(f"{module.id}: requires '{d}', which is not a module"
                   for d in man.requires if d not in layers and d != module.id)
        for dep in sorted({d for d in deps if d in layers and d != module.id}):
            if layers[dep] > man.layer:
                out.append(f"{module.id} (layer {man.layer}) depends on {dep} (layer {layers[dep]}), "
                           "a higher layer")
        if not satisfies(kernel_version, man.kernel):
            out.append(f"{module.id}: needs kernel {man.kernel}, and this kernel is {kernel_version}")
    graph = {node: deps - {node} for node, deps in dependency_graph(modules).items()}
    loop = find_loop(graph)
    if loop:
        out.append(f"dependency loop: {loop}")
    return sorted(out)


# -- rules 2 and 8: imports between modules -------------------------------------

def _roots(modules: Sequence[ModuleInfo]) -> set[str]:
    return {"kazsocial"} | {m.package.split(".")[0] for m in modules}


def import_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """A module imports only the kernel, itself, the ports of its dependencies and legacy contracts.

    The ports of an optional dependency are imported only inside functions, so
    the module still loads when that dependency is off.
    """
    by_id = {m.id: m for m in modules}
    roots = _roots(modules)
    out = []
    for module in modules:
        man = module.manifest
        dep_ports = {by_id[d].package + ".ports": d for d in (*man.requires, *man.optional) if d in by_id}
        for modname, path, is_package in module_files(module, modules):
            text = path.read_text(encoding="utf-8")
            for name, line, eager in import_sites(text, modname, is_package):
                if name.split(".")[0] not in roots:
                    continue
                if (_within(name, module.package) or any(_within(name, k) for k in KERNEL_PACKAGES)
                        or any(_within(name, c) for c in LEGACY_CONTRACTS)):
                    continue
                dep = next((d for p, d in dep_ports.items() if _within(name, p)), None)
                if dep is None:
                    out.append(f"{modname}:{line} imports {name}")
                elif eager and dep in man.optional:
                    out.append(f"{modname}:{line} imports {name} at import time, but {dep} is optional")
    return sorted(out)


def option_requires_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """An option ``requires`` a module the manifest does not require.

    The report names ``options.py`` and the line of that requirement.
    """
    known = {module.id for module in modules}
    out: list[str] = []
    for module in modules:
        path = module.path / "options.py"
        if not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        allowed = set(module.manifest.requires) | {module.id}
        for node in ast.walk(tree):
            if not isinstance(node, ast.keyword) or node.arg != "requires":
                continue
            value = node.value
            elts = value.elts if isinstance(value, (ast.Tuple, ast.List)) else []
            for elt in elts:
                if not isinstance(elt, ast.Constant) or not isinstance(elt.value, str):
                    continue
                name = elt.value
                if name in known and name not in allowed:
                    out.append(
                        f"{module.package}.options.py:{elt.lineno} requires {name}, "
                        "which the manifest does not require"
                    )
    return sorted(out)


def _names_other_adapters(target: str, own: str, others: Sequence[str]) -> bool:
    if ".adapters" not in target:
        return False
    if target == own or target.startswith(own + "."):
        return False
    return any(target == other or target.startswith(other + ".") for other in others)


def adapter_import_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """A method that imports another module's adapters, with the file and the line."""
    packages = [module.package for module in modules]
    out: list[str] = []
    for module in modules:
        others = [name for name in packages if name != module.package]
        for modname, path, _is_package in module_files(module, modules):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                target = ""
                line = 0
                if isinstance(node, ast.Call) and node.args:
                    func = node.func
                    called = isinstance(func, ast.Attribute) and func.attr == "import_module"
                    called = called or (isinstance(func, ast.Name) and func.id == "__import__")
                    arg = node.args[0]
                    if called and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        target, line = arg.value, node.lineno
                elif isinstance(node, ast.ImportFrom) and node.module:
                    target, line = node.module, node.lineno
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if _names_other_adapters(alias.name, module.package, others):
                            out.append(f"{modname}:{alias.lineno} imports {alias.name}")
                    continue
                if target and _names_other_adapters(target, module.package, others):
                    out.append(f"{modname}:{line} imports {target}")
    return sorted(set(out))


# -- rule 9: outside packages and SDKs ------------------------------------------

def _sdk_homes(modules: Sequence[ModuleInfo]) -> dict[str, list[str]]:
    homes: dict[str, list[str]] = {}
    for module in modules:
        for sdk in module.manifest.sdk_homes:
            homes.setdefault(sdk, []).append(module.id)
    return homes


def sdk_owner_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """An SDK with two homes, told once to each module that claims it."""
    packages = {module.id: module.package for module in modules}
    return sorted(
        note("sdk_has_two_owners",
             f"{packages[owner]}: {sdk} is listed in sdk_homes of " + " and ".join(sorted(ids)))
        for sdk, ids in _sdk_homes(modules).items() if len(ids) > 1
        for owner in ids
    )


def sdk_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """Outside packages only in adapters, inside functions; an SDK only in the module that homes it."""
    homes = _sdk_homes(modules)
    out = sdk_owner_problems(modules)
    allowed = set(sys.stdlib_module_names) | {"__future__"} | _roots(modules)
    for module in modules:
        for modname, path, is_package in module_files(module, modules):
            in_adapters = path.relative_to(module.path).parts[0] == "adapters"
            for name, line, eager in import_sites(path.read_text(encoding="utf-8"), modname, is_package):
                root = name.split(".")[0]
                if root in allowed:
                    continue
                if not in_adapters:
                    out.append(note(
                        "outside_packages_only_in_adapters",
                        f"{modname}:{line} imports {name}: outside packages only in adapters",
                    ))
                elif eager:
                    out.append(f"{modname}:{line} imports {name} at import time")
                elif root in homes and module.id not in homes[root]:
                    out.append(f"{modname}:{line} imports {name}: only "
                               + ", ".join(sorted(homes[root])) + " may use it")
    return sorted(out)


#: The command-line entry points that may write to the console.
PRINTING_ENTRY_POINTS: Final = frozenset({"kazsocial.testing.check"})


def debug_output_problems(sources: Mapping[str, tuple[str, bool]]) -> list[str]:
    """``print`` and ``breakpoint`` outside a named command-line entry point.

    A library module never writes to the console: its caller reports. The
    entry points that do are named in :data:`PRINTING_ENTRY_POINTS`.
    """
    out: list[str] = []
    for name, (text, _is_package) in sorted(sources.items()):
        if name in PRINTING_ENTRY_POINTS:
            continue
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = ""
            if isinstance(func, ast.Name) and func.id in ("print", "breakpoint"):
                called = func.id
            elif (
                isinstance(func, ast.Attribute) and func.attr in ("print", "breakpoint")
                and isinstance(func.value, ast.Name) and func.value.id == "builtins"
            ):
                called = func.attr
            if called:
                out.append(f"{name}:{node.lineno} calls {called}()")
    return out


def subprocess_problems(files: Mapping[str, str], allow: tuple[str, ...] = ()) -> list[str]:
    """Modules that start a child process.

    *allow* names files that may. It is empty: a secret must not reach a child's
    environment or its command line. The check is the imports and the calls,
    not a comment that mentions them.
    """
    allowed = set(allow)
    out: list[str] = []
    for name, text in sorted(files.items()):
        if name in allowed:
            continue
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "subprocess" or alias.name.startswith("subprocess."):
                        out.append(f"{name}:{node.lineno} imports subprocess")
            elif isinstance(node, ast.ImportFrom) and node.module in ("subprocess", "os"):
                for alias in node.names:
                    if node.module == "subprocess" or alias.name == "system":
                        out.append(f"{name}:{node.lineno} imports {node.module}.{alias.name}")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                if (isinstance(owner, ast.Name) and owner.id == "os"
                        and node.func.attr == "system"):
                    out.append(f"{name}:{node.lineno} calls os.system")
                if (isinstance(owner, ast.Name) and owner.id == "asyncio"
                        and node.func.attr.startswith("create_subprocess_")):
                    out.append(f"{name}:{node.lineno} calls asyncio.{node.func.attr}")
    return out


# -- a request ends before a delivery is stale ----------------------------------

_TIMEOUT_NAMES = frozenset({"timeout", "timeout_s", "TIMEOUT"})


def request_timeout_files(modules: Sequence[ModuleInfo]) -> dict[str, str]:
    """Each module's adapters, plus the security request type."""
    files: dict[str, str] = {}
    for module in modules:
        adapters = module.path / "adapters"
        if adapters.is_dir():
            for path in sorted(adapters.rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                key = f"{module.id}/{path.relative_to(module.path).as_posix()}"
                files[key] = path.read_text(encoding="utf-8")
        if module.id == "security":
            ports = module.path / "ports.py"
            files[f"{module.id}/ports.py"] = ports.read_text(encoding="utf-8")
    return files


def timeout_files_under(roots: Sequence[Path]) -> dict[str, str]:
    """Adapter modules and ``http_call.py`` under *roots*."""
    files: dict[str, str] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            if any(part == "__pycache__" or "egg-info" in part for part in path.parts):
                continue
            relative = path.relative_to(root)
            if "adapters" in relative.parts or path.name == "http_call.py":
                files[path.as_posix()] = path.read_text(encoding="utf-8")
    return files


def request_window_problems(files: Mapping[str, str]) -> list[str]:
    """Request timeouts that can still be open when a delivery is stale.

    The pinned client must refuse a timeout that meets ``IN_FLIGHT_S``.
    A declared adapter timeout that meets it is the same hole: a live send
    would be reconciled as absent and sent again.
    """
    from kazsocial.kernel.effects import IN_FLIGHT_S

    out: list[str] = []
    guarded = False
    for name, text in sorted(files.items()):
        tree = ast.parse(text)
        if _calls_request_guard(tree):
            guarded = True
        for line, value in _timeout_numbers(tree):
            if value >= IN_FLIGHT_S:
                out.append(note(
                    "request_window",
                    f"{name}:{line} timeout {value:g} meets the stale mark {IN_FLIGHT_S}",
                ))
    if not guarded:
        out.append(note(
            "request_window",
            "the pinned client does not refuse a request that meets the stale mark",
        ))
    return sorted(out)


def call_shape(func: object) -> tuple[tuple[object, ...], ...] | None:
    """The calls *func* accepts: each parameter's name, kind and default."""
    try:
        signature = inspect.signature(func)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return tuple((item.name, item.kind, item.default) for item in signature.parameters.values())


def same_call_shape(impl: object, original: object) -> bool:
    """True when *impl* accepts the same calls as *original*."""
    return call_shape(impl) == call_shape(original)


_PORT_BASES = {"NetworkPort": "network", "ChannelPort": "channel"}
_DECLARED_PLATFORMS = {
    "NETWORKS": "network",
    "CHANNELS": "channel",
    "CHANNEL_CAPABILITIES": "channel",
}


def _base_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _platform_kinds(module: ModuleInfo) -> set[str]:
    """Network or channel, from a declaration or a port adapter. The id is not consulted.

    The module that defines ``NetworkPort`` or ``ChannelPort`` is the port's
    home. An adapter in that same tree is not a second platform.
    """
    declared: set[str] = set()
    adapted: set[str] = set()
    defines: set[str] = set()
    root = module.path
    if not root.is_dir():
        return set()
    for path in root.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in tree.body:
            names: list[str] = []
            if isinstance(node, ast.Assign):
                names = [target.id for target in node.targets if isinstance(target, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names = [node.target.id]
            for name in names:
                kind = _DECLARED_PLATFORMS.get(name)
                if kind:
                    declared.add(kind)
            if isinstance(node, ast.ClassDef):
                own = _PORT_BASES.get(node.name)
                if own:
                    defines.add(own)
                for base in node.bases:
                    kind = _PORT_BASES.get(_base_name(base))
                    if kind:
                        adapted.add(kind)
    return declared | {kind for kind in adapted if kind not in defines}


def platform_layer_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """A network or a channel on a layer other than :data:`PLATFORM_LAYER`.

    A platform is a module that declares ``NETWORKS`` or ``CHANNELS`` (or
    ``CHANNEL_CAPABILITIES``), or whose adapter subclasses ``NetworkPort`` or
    ``ChannelPort``. The spelling of the module id does not decide it.
    """
    out = []
    for module in modules:
        if module.manifest.layer == PLATFORM_LAYER:
            continue
        for kind in sorted(_platform_kinds(module)):
            out.append(note(
                "platform_layer",
                f"{module.id}: a {kind} is layer {PLATFORM_LAYER}, not {module.manifest.layer}",
            ))
    return out


def module_adapters(module: ModuleInfo) -> list[type]:
    """Adapter classes defined in *module*. The kernel does not import a platform."""
    from kazsocial.kernel.base import Adapter

    found: list[type] = []
    if not module.path.is_dir():
        return found
    for path in sorted(module.path.rglob("*.py")):
        if path.name == "__init__.py" or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(module.path).with_suffix("")
        mod = importlib.import_module(module.package + "." + ".".join(relative.parts))
        for obj in vars(mod).values():
            if inspect.isclass(obj) and issubclass(obj, Adapter) and obj.__module__ == mod.__name__:
                found.append(obj)
    return found


def collect_port_methods(
    modules: Sequence[ModuleInfo], ports: Sequence[type],
) -> list[tuple[str, object, object]]:
    """``(label, implementation, port method)`` for adapters of *ports*.

    Startup and the module check both pass this to :func:`readiness_problems`.
    """
    pairs: list[tuple[str, object, object]] = []
    for module in modules:
        classes = module_adapters(module)
        for port in ports:
            for cls in classes:
                if not issubclass(cls, port):
                    continue
                for name in sorted(getattr(port, "__abstractmethods__", ())):
                    impl = getattr(cls, name, None)
                    original = getattr(port, name, None)
                    if impl is None or original is None:
                        continue
                    pairs.append((f"{cls.__name__}.{name}", impl, original))
    return pairs


def testing_import_problems(root: Path) -> list[str]:
    """Python under *root* outside ``kazsocial/testing`` that imports ``kazsocial.testing``."""
    out: list[str] = []
    base = root / "kazsocial"
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*.py")):
        if "testing" in path.relative_to(base).parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            for name in modules:
                if name == "kazsocial.testing" or name.startswith("kazsocial.testing."):
                    out.append(f"{path.relative_to(root)} imports {name}")
    return sorted(out)


def network_id_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """Each id a module declares in ``NETWORKS`` ends in ``.network``.

    The installed profile rules tell a network by that ending, so a network named
    otherwise can be turned on with no circuit and no public approval set.
    """
    from kazsocial.kernel.registry import RegistryKind, declarations

    out = []
    for module in modules:
        # A declaration that cannot be read is reported when the registries are built.
        for kind, item in declarations(module)[0]:
            found = getattr(item, "id", None)
            if kind is RegistryKind.NETWORKS and not str(found).endswith(".network"):
                out.append(note(
                    "network_id_suffix",
                    f"{module.id}: the network id {found!r} does not end in .network",
                ))
    return out


def readiness_problems(
    modules: Sequence[ModuleInfo],
    port_methods: Sequence[tuple[str, object, object]] = (),
) -> list[str]:
    """What startup and the module check both refuse, without changing anything.

    The request window, the platform layer, the single home of each SDK, the
    spelling of each network id and the call shape of each port method.
    *port_methods* is ``(label, implementation, port method)``.
    """
    out = list(request_window_problems(request_timeout_files(modules)))
    out.extend(platform_layer_problems(modules))
    out.extend(sdk_owner_problems(modules))
    out.extend(network_id_problems(modules))
    for label, impl, original in port_methods:
        if not same_call_shape(impl, original):
            out.append(note("wrong_port_signature", f"{label} wrong port signature"))
    return sorted(set(out))


def _calls_request_guard(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "request_exceeds_delivery":
            return True
        if isinstance(func, ast.Attribute) and func.attr == "request_exceeds_delivery":
            return True
    return False


def _timeout_numbers(tree: ast.AST) -> list[tuple[int, float]]:
    found: list[tuple[int, float]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg in _TIMEOUT_NAMES:
            _add_number(found, node.value, node.lineno)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in _TIMEOUT_NAMES:
                    _add_number(found, node.value, node.lineno)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id in _TIMEOUT_NAMES:
                _add_number(found, node.value, node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _add_arg_defaults(found, node.args)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get" and len(node.args) >= 2:
                first = node.args[0]
                if isinstance(first, ast.Constant) and first.value == "timeout_s":
                    _add_number(found, node.args[1], getattr(node.args[1], "lineno", node.lineno))
            if node.func.attr == "Timeout" and node.args:
                _add_number(found, node.args[0], getattr(node.args[0], "lineno", node.lineno))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "Timeout" and node.args:
                _add_number(found, node.args[0], getattr(node.args[0], "lineno", node.lineno))
    return found


def _add_arg_defaults(found: list[tuple[int, float]], args: ast.arguments) -> None:
    positional = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    for arg, default in zip(positional, defaults):
        if arg.arg in _TIMEOUT_NAMES:
            _add_number(found, default, arg.lineno)
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        if arg.arg in _TIMEOUT_NAMES:
            _add_number(found, default, arg.lineno)


def _add_number(found: list[tuple[int, float]], node: ast.AST | None, line: int) -> None:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        found.append((line, float(node.value)))


# -- rule 4: tables -------------------------------------------------------------

def _requires_closure(module: ModuleInfo, by_id: Mapping[str, ModuleInfo]) -> set[str]:
    seen: set[str] = set()
    todo = list(module.manifest.requires)
    while todo:
        dep = todo.pop()
        if dep in seen or dep not in by_id:
            continue
        seen.add(dep)
        todo.extend(by_id[dep].manifest.requires)
    return seen


def _tenant_table_problems(name: str, body: str, sql: str) -> list[str]:
    low = sql.lower()
    out = []
    if not re.search(r"\btenant_id\s+uuid\s+not\s+null", body.lower()):
        out.append(f"{name}: no 'tenant_id uuid not null'")
    if not re.search(rf"alter\s+table\s+(only\s+)?{name}\s+enable\s+row\s+level\s+security", low):
        out.append(f"{name}: row level security not enabled")
    if not re.search(rf"alter\s+table\s+(only\s+)?{name}\s+force\s+row\s+level\s+security", low):
        out.append(f"{name}: row level security not forced")
    if not re.search(rf"create\s+policy\s+\w+\s+on\s+{name}\b", low):
        out.append(f"{name}: no row security policy")
    return out


def _migration_name_problems(module: ModuleInfo) -> list[str]:
    out, numbers = [], []
    for path in migration_files(module.path):
        match = _MIGRATION_NAME.fullmatch(path.name)
        if match is None:
            out.append(f"{module.id}: migration {path.name} is not named NNNN_name.sql")
        else:
            numbers.append(int(match.group(1)))
    if sorted(numbers) != list(range(1, len(numbers) + 1)):
        out.append(f"{module.id}: migrations are not numbered 0001, 0002 and so on")
    return out


def legacy_upward_reference_problems(files: Sequence[tuple[str, str]],
                                     modules: Sequence[ModuleInfo]) -> list[str]:
    """A legacy migration must not reference a table of a module in layer 3 or above.

    Legacy files run before those modules, so the table does not exist yet.
    *files* is ``(label, sql)`` for each legacy migration.
    """
    late: dict[str, str] = {}
    for module in modules:
        if module.manifest.layer < 3:
            continue
        for table in table_bodies(module_sql(module.path)):
            late.setdefault(table, module.id)
    out = []
    for label, sql in files:
        for target in {name.lower() for name in _REFERENCES.findall(sql)}:
            owner = late.get(target)
            if owner is not None:
                out.append(f"{label} references {target}, a table of {owner} (layer 3 or above)")
    return sorted(out)


def primary_key_problems(bodies: dict[str, str]) -> list[str]:
    """Tables a restore could not erase from: its erasure list names rows by primary key."""
    return [f"{name}: no primary key, so a restore cannot erase from it"
            for name, body in sorted(bodies.items())
            if not re.search(r"\bprimary\s+key\b", body.lower())]


def table_problems(modules: Sequence[ModuleInfo], legacy_tables: frozenset[str]) -> list[str]:
    """Each module's tables carry its prefix and row security, and reference only downwards."""
    by_id = {m.id: m for m in modules}
    owners = table_owners(modules)
    creators: dict[str, list[str]] = {}
    out = []
    for module in modules:
        man = module.manifest
        out.extend(_migration_name_problems(module))
        sql = module_sql(module.path)
        bodies = table_bodies(sql)
        closure = _requires_closure(module, by_id)
        out.extend(f"{module.id}: global table {g} is not created"
                   for g in man.global_tables if g not in bodies)
        for name, body in bodies.items():
            creators.setdefault(name, []).append(module.id)
            named = name in man.table_names or name in man.global_tables
            if not name.startswith(man.table_prefixes) and not named:
                out.append(f"{module.id}: table {name} does not start with " + ", ".join(man.table_prefixes))
            if name in man.global_tables:
                if re.search(r"\btenant_id\b", body.lower()) and name not in TENANT_NAMING_GLOBALS:
                    out.append(f"{name}: a global table has tenant_id")
            else:
                out.extend(_tenant_table_problems(name, body, sql))
            for target in {t.lower() for t in _REFERENCES.findall(body)}:
                owner = owners.get(target)
                if target in bodies or target in legacy_tables or owner in closure:
                    continue
                if owner is None:
                    out.append(f"{name} references {target}, which no module or legacy migration creates")
                else:
                    out.append(f"{name} references {target}, a table of {owner}, "
                               f"which {module.id} does not require")
    for name, ids in creators.items():
        if len(set(ids)) > 1:
            out.append(f"table {name} is created by " + " and ".join(sorted(set(ids))))
        if name in legacy_tables:
            out.append(f"table {name} is also created by the legacy migrations")
    return sorted(set(out))


# -- rule 5: no SQL joins across modules ----------------------------------------

def _docstring_nodes(tree: ast.Module) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                out.add(id(body[0].value))
    return out


def _code_strings(source: str) -> list[str]:
    """Every string constant of *source* that is not a docstring."""
    tree = ast.parse(source)
    skip = _docstring_nodes(tree)
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip]


def join_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """A module's SQL reads only its own tables; another module's data comes through its port."""
    owners = table_owners(modules)
    out = set()
    for module in modules:
        texts: list[tuple[str, list[str]]] = [
            (f"{MIGRATIONS_DIR}/{p.name}", [p.read_text(encoding="utf-8")])
            for p in migration_files(module.path)]
        for _, path, _ in module_files(module, modules):
            strings = _code_strings(path.read_text(encoding="utf-8"))
            texts.append((path.relative_to(module.path).as_posix(), strings))
        for where, strings in texts:
            for text in strings:
                for table in {t.lower() for t in _READS.findall(text)}:
                    owner = owners.get(table)
                    if owner is not None and owner != module.id:
                        out.add(f"{module.id}: {where} reads {table}, a table of {owner}")
    return sorted(out)


# -- SQL stays inside the dependency closure --------------------------------------

_CREATE_FUNCTION = re.compile(
    r"create\s+(?:or\s+replace\s+)?function\s+([a-z_][a-z0-9_]*)",
    re.IGNORECASE,
)
_FUNCTION_CALL = re.compile(r"\b(kazsocial_[a-z0-9_]+)\s*\(", re.IGNORECASE)
_TRIGGER_ON = re.compile(
    r"create\s+(?:constraint\s+)?trigger\s+[a-z_][a-z0-9_]*\b[^;]*?\bon\s+([a-z_][a-z0-9_]*)",
    re.IGNORECASE,
)
_TABLE_USE = re.compile(
    r"\b(?:from|join|into|references)\s+([a-z_][a-z0-9_]*)"
    r"|\bupdate\s+(?!of\b|set\b)([a-z_][a-z0-9_]*)",
    re.IGNORECASE,
)


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", " ", sql)


def _function_owners(modules: Sequence[ModuleInfo]) -> dict[str, str]:
    """Function name -> the module whose migrations create it."""
    out: dict[str, str] = {}
    for module in modules:
        sql = _strip_sql_comments(module_sql(module.path))
        for name in _CREATE_FUNCTION.findall(sql):
            out.setdefault(name.lower(), module.id)
    return out


def sql_dependency_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """A module's SQL uses only tables and functions of itself or of modules it requires.

    The closure is direct and indirect ``requires``. A trigger on another
    module's table is the same rule: the table's owner must be required.
    A table or function that no module creates is left alone.
    """
    by_id = {m.id: m for m in modules}
    owners = table_owners(modules)
    functions = _function_owners(modules)
    out: set[str] = set()
    for module in modules:
        allowed = _requires_closure(module, by_id) | {module.id}
        sql = _strip_sql_comments(module_sql(module.path))
        where = f"{module.id}: migrations"
        calls = _strip_sql_comments(re.sub(
            r"create\s+(?:or\s+replace\s+)?function\s+[a-z_][a-z0-9_]*\s*\(",
            " ",
            sql,
            flags=re.IGNORECASE,
        ))
        for name in {n.lower() for n in _FUNCTION_CALL.findall(calls)}:
            owner = functions.get(name)
            if owner is not None and owner not in allowed:
                out.add(f"{where} calls {name}, a function of {owner}")
        tables: set[str] = set()
        for match in _TABLE_USE.finditer(sql):
            tables.add((match.group(1) or match.group(2)).lower())
        for table in tables:
            owner = owners.get(table)
            if owner is not None and owner not in allowed:
                out.add(f"{where} uses {table}, a table of {owner}")
        for table in {t.lower() for t in _TRIGGER_ON.findall(sql)}:
            owner = owners.get(table)
            if owner is not None and owner not in allowed:
                out.add(f"{where} places a trigger on {table}, a table of {owner}")
    return sorted(out)


# -- rule 6: every record matches its table ---------------------------------------

_ALTERED_TABLE = re.compile(r"alter\s+table\s+([^;]+);", re.IGNORECASE | re.DOTALL)
_ADDED_COLUMN = re.compile(
    r"add\s+(?:column\s+)?(?!constraint\b|primary\b|foreign\b|unique\b|check\b|exclude\b)"
    r"(\w+\s+[^;,]+)",
    re.IGNORECASE,
)
_ADDED_CHECK = re.compile(r"add\s+constraint\s+\w+\s+(check\s*\([^;]+\))", re.IGNORECASE)


def effective_table_bodies(sql: str) -> dict[str, str]:
    """The create-table bodies plus what later ``alter table`` statements add.

    A column added by a migration is part of the table, and a check constraint
    added after the create replaces the inline one it was written for.
    """
    bodies = table_bodies(sql)
    for statement in _ALTERED_TABLE.findall(sql):
        table = statement.split()[0].lower()
        for column in _ADDED_COLUMN.findall(statement):
            bodies[table] = bodies.get(table, "") + f", {column}"
        for check in _ADDED_CHECK.findall(statement):
            bodies[table] = bodies.get(table, "") + f" {check}"
    return bodies


def _split_columns(body: str) -> dict[str, str]:
    """Column name -> its definition, from a table's text."""
    parts, depth, current = [], 0, []
    for char in body:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    out = {}
    for part in parts:
        words = part.split()
        if words and not _is_constraint(words):
            out[words[0].lower()] = part
    return out


def _is_constraint(words: list[str]) -> bool:
    """Whether a table entry is a constraint, not a column that happens to share a keyword's name."""
    first = words[0].lower()
    if first not in _CONSTRAINT_WORDS:
        return False
    following = words[1].lower() if len(words) > 1 else ""
    return first == "constraint" or following.startswith("(") or following in ("key", "using")


def _enum_of(hint: object) -> type[enum.Enum] | None:
    """The enum a field holds, also when it may be None."""
    if isinstance(hint, (types.UnionType,)) or typing.get_origin(hint) is typing.Union:
        args = [a for a in typing.get_args(hint) if a is not type(None)]
        hint = args[0] if len(args) == 1 else None
    if isinstance(hint, type) and issubclass(hint, enum.Enum):
        return hint
    return None


def _record_tables(cls: type) -> list[str]:
    doc = cls.__dict__.get("__doc__") or ""
    first = doc.strip().splitlines()[0] if doc.strip() else ""
    return _BACKTICKED.findall(first)


def _bare_table_name(first: str) -> str | None:
    """A table name the first line states without two backticks on each side."""
    if _BACKTICKED.search(first):
        return None
    quoted = re.match(r"""^['\"]([a-z][a-z0-9_]*)['\"]""", first)
    if quoted is not None and "_" in quoted.group(1):
        return quoted.group(1)
    lead = re.match(r"^([a-z][a-z0-9_]*)\b", first)
    if lead is not None and "_" in lead.group(1):
        return lead.group(1)
    return None


def _record_field_problems(module: ModuleInfo, cls: type, table: str, body: str) -> list[str]:
    out = []
    columns = _split_columns(body)
    renames: Mapping[str, str | tuple[str, ...]] = getattr(cls, "__columns__", {})
    hints = typing.get_type_hints(cls)
    for field in dataclasses.fields(cls):
        spread = renames.get(field.name)
        if isinstance(spread, tuple):  # one value kept in several columns, such as a kind and a hash
            missing = [c for c in spread if c not in columns]
            if missing:
                out.append(f"{module.id}: {cls.__name__}.{field.name} has no column {missing[0]} in {table}")
            continue
        column = spread or next(
            (c for c in (field.name, field.name + "_id") if c in columns), None)
        if column is None or column not in columns:
            out.append(f"{module.id}: {cls.__name__}.{field.name} has no column in {table}")
            continue
        kind = _enum_of(hints.get(field.name))
        if kind is None:
            continue
        checks = re.findall(
            rf"check\s*\(\s*{column}\s+in\s*\(([^)]*)\)\s*\)", body, re.IGNORECASE
        )
        if not checks:
            out.append(f"{module.id}: {cls.__name__}.{field.name} is an enum, "
                       f"but {table}.{column} has no check of its values")
            continue
        python = {str(e.value) for e in kind}
        sql = set(re.findall(r"'([^']*)'", checks[-1]))
        if python != sql:
            out.append(f"{module.id}: {cls.__name__}.{field.name} and {table}.{column} differ: "
                       f"only in Python {sorted(python - sql)}, only in SQL {sorted(sql - python)}")
    return out


def record_problems(modules: Sequence[ModuleInfo]) -> list[str]:
    """Each port record has a column for every field, and each enum field the values of its check.

    A record is a dataclass in the module's ``ports.py`` whose docstring's first
    line names a table in double backquotes. A first line that names a table in
    prose or in quotation marks, and a column map with no table, are refused.
    ``__columns__`` maps a field to a column of another name, or to a tuple of
    columns that hold it together, and a field ``x`` may also be stored as ``x_id``.
    """
    owners = table_owners(modules)
    out = []
    for module in modules:
        if not (module.path / "ports.py").is_file():
            continue
        ports = importlib.import_module(f"{module.package}.ports")
        bodies = effective_table_bodies(module_sql(module.path))
        records = [cls for cls in vars(ports).values()
                   if isinstance(cls, type) and dataclasses.is_dataclass(cls)
                   and cls.__module__ == ports.__name__]
        for cls in records:
            fields = {field.name for field in dataclasses.fields(cls)}
            tables = _record_tables(cls)
            if not tables:
                if getattr(cls, "__columns__", None):
                    out.append(f"{module.id}: {cls.__name__} maps columns and names no table")
                else:
                    doc = cls.__dict__.get("__doc__") or ""
                    first = doc.strip().splitlines()[0].strip() if doc.strip() else ""
                    bare = _bare_table_name(first)
                    if bare is not None:
                        out.append(
                            f"{module.id}: {cls.__name__} names {bare} "
                            "without the table annotation"
                        )
                continue
            for table in tables:
                if table in fields:
                    continue
                if table in bodies:
                    out.extend(_record_field_problems(module, cls, table, bodies[table]))
                elif table in owners:
                    out.append(f"{module.id}: {cls.__name__} names {table}, "
                               f"which {module.id} does not create")
                else:
                    out.append(f"{module.id}: {cls.__name__} names {table}, "
                               f"which no module creates")
    return sorted(out)


# -- rule 10: frozen contracts ----------------------------------------------------

def contract_fingerprint(source: str) -> str:
    """A fingerprint of a ``ports.py`` that ignores docstrings, comments and layout."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                node.body = body[1:] or ([ast.Pass()] if not isinstance(node, ast.Module) else [])
    return hashlib.sha256(ast.unparse(tree).encode("utf-8")).hexdigest()


def decided_numbers(decisions: str) -> frozenset[int]:
    """The numbers of the decisions marked **Decided** in docs/04-decisions.md's table."""
    out = set()
    for line in decisions.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].isdigit() and "**Decided**" in cells[-1]:
            out.add(int(cells[0]))
    return frozenset(out)


def contract_problems(
    modules: Sequence[ModuleInfo], decisions: str, decided: Collection[int] = (),
) -> list[str]:
    """A frozen module's ports change only together with a recorded, decided fingerprint.

    *decisions* is a decisions table. *decided* are numbers already known,
    so a module outside this repository can record its own decision.
    """
    known = decided_numbers(decisions) | frozenset(decided)
    out = []
    for module in modules:
        man = module.manifest
        ports = module.path / "ports.py"
        if man.contract is not ContractStatus.FROZEN or not ports.is_file():
            continue
        fingerprint = contract_fingerprint(ports.read_text(encoding="utf-8"))
        if fingerprint != man.contract_fingerprint:
            out.append(f"{module.id}: its frozen ports changed; record the fingerprint {fingerprint} "
                       "and the decision that allows it")
        if man.contract_decision not in known:
            out.append(f"{module.id}: decision {man.contract_decision} is not Decided "
                       "in docs/04-decisions.md or the module's decisions.md")
    return sorted(out)


# -- permits --------------------------------------------------------------------

def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        inner = _dotted_name(node.value)
        return f"{inner}.{node.attr}" if inner else ""
    return ""


def _constructor_names(tree: ast.AST) -> set[str]:
    """Names in *tree* that mean the ``Permit`` class, including aliases."""
    names = {"Permit"}
    pending: list[tuple[str, ast.AST]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == _PERMIT_CLASS_MODULE:
            for alias in node.names:
                if alias.name == "Permit":
                    names.add(alias.asname or alias.name)
        elif (
            isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            pending.append((node.targets[0].id, node.value))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            pending.append((node.target.id, node.value))
    changed = True
    while changed:
        changed = False
        for dest, value in pending:
            if dest in names:
                continue
            if isinstance(value, ast.Name) and value.id in names:
                names.add(dest)
                changed = True
            elif isinstance(value, ast.Attribute) and value.attr == "Permit":
                names.add(dest)
                changed = True
    return names


def _factory_bindings(tree: ast.AST, factory: str) -> tuple[set[str], set[str]]:
    """``(function names, module names)`` bound to the check factory."""
    functions: set[str] = set()
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == factory:
            functions.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == factory:
                    modules.add(alias.asname or alias.name)
    return functions, modules


def _unwrap(expr: ast.AST) -> ast.AST:
    while isinstance(expr, ast.Await):
        expr = expr.value
    return expr


def _is_construct_call(node: ast.AST, constructors: set[str]) -> bool:
    node = _unwrap(node)
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name) and func.id in constructors:
        return True
    return isinstance(func, ast.Attribute) and func.attr == "Permit"


def _is_factory_call(node: ast.AST, functions: set[str], modules: set[str]) -> bool:
    node = _unwrap(node)
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name) and func.id in functions:
        return True
    if isinstance(func, ast.Attribute):
        dotted = _dotted_name(func.value)
        return bool(dotted) and any(dotted == name or dotted.startswith(name + ".") for name in modules)
    return False


def _loads_factory(node: ast.AST, factory: str) -> bool:
    """True when *node* loads the factory module by string."""
    if not isinstance(node, ast.Call) or not node.args:
        return False
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
    if name not in {"import_module", "__import__"}:
        return False
    arg = node.args[0]
    return isinstance(arg, ast.Constant) and arg.value in {factory, factory + "._permit_for_check"}


def _factory_import_problems(modname: str, tree: ast.AST, factory: str) -> list[str]:
    functions, modules = _factory_bindings(tree, factory)
    out = []
    for node in ast.walk(tree):
        hit = False
        if isinstance(node, ast.ImportFrom) and node.module == factory:
            hit = True
        elif isinstance(node, ast.Import) and any(alias.name == factory for alias in node.names):
            hit = True
        elif _loads_factory(node, factory) or _is_factory_call(node, functions, modules):
            hit = True
        if hit:
            out.append(f"{modname}:{node.lineno} {_OBTAINS}")
    return out


def _owned(fn: ast.AST) -> list[ast.AST]:
    """Nodes in *fn* that sit outside a nested function, class or lambda."""
    found: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        found.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return found


def _expr_obtains(
    expr: ast.AST | None, constructors: set[str], functions: set[str], modules: set[str],
    mints: set[str], local: set[str],
) -> bool:
    if expr is None:
        return False
    expr = _unwrap(expr)
    if isinstance(expr, ast.IfExp):
        return (_expr_obtains(expr.body, constructors, functions, modules, mints, local)
                or _expr_obtains(expr.orelse, constructors, functions, modules, mints, local))
    if isinstance(expr, ast.Name) and expr.id in local:
        return True
    if isinstance(expr, ast.Call):
        if _is_construct_call(expr, constructors) or _is_factory_call(expr, functions, modules):
            return True
        return isinstance(expr.func, ast.Name) and expr.func.id in mints
    return False


def _local_new_names(
    fn: ast.AST, constructors: set[str], functions: set[str], modules: set[str], mints: set[str],
) -> set[str]:
    assigns: list[tuple[str, ast.AST]] = []
    for node in _owned(fn):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            assigns.append((node.targets[0].id, node.value))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            assigns.append((node.target.id, node.value))
    names: set[str] = set()
    changed = True
    while changed:
        changed = False
        for dest, value in assigns:
            if dest in names:
                continue
            if _expr_obtains(value, constructors, functions, modules, mints, names):
                names.add(dest)
                changed = True
    return names


def _returns_new(
    fn: ast.AST, constructors: set[str], functions: set[str], modules: set[str], mints: set[str],
) -> bool:
    local = _local_new_names(fn, constructors, functions, modules, mints)
    return any(
        isinstance(node, ast.Return) and _expr_obtains(
            node.value, constructors, functions, modules, mints, local,
        )
        for node in _owned(fn)
    )


def _mint_names(
    tree: ast.AST, constructors: set[str], functions: set[str], modules: set[str],
) -> set[str]:
    defs = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    mints: set[str] = set()
    changed = True
    while changed:
        changed = False
        for fn in defs:
            if fn.name in mints:
                continue
            if _returns_new(fn, constructors, functions, modules, mints):
                mints.add(fn.name)
                changed = True
    return mints


def _called_parameters(fn: ast.AST) -> set[str]:
    params = {arg.arg for arg in [*fn.args.args, *fn.args.kwonlyargs, *fn.args.posonlyargs]}
    return {
        node.func.id for node in _owned(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in params
    }


def _helper_construct_calls(tree: ast.AST, constructors: set[str]) -> list[ast.Call]:
    """Calls that pass the ``Permit`` class into a function which calls that argument."""
    called: dict[str, tuple[list[str], set[str]]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            used = _called_parameters(node)
            if used:
                params = [arg.arg for arg in [*node.args.posonlyargs, *node.args.args]]
                called[node.name] = (params, used)
    found: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if name not in called:
            continue
        params, used = called[name]
        offset = 1 if isinstance(func, ast.Attribute) and params and params[0] in {"self", "cls"} else 0
        pairs = [
            (params[index + offset], arg)
            for index, arg in enumerate(node.args) if index + offset < len(params)
        ]
        pairs.extend((kw.arg, kw.value) for kw in node.keywords if kw.arg)
        for param, arg in pairs:
            if param in used and _is_class_expr(arg, constructors):
                found.append(node)
                break
    return found


def _is_class_expr(expr: ast.AST, constructors: set[str]) -> bool:
    """True when *expr* is the ``Permit`` class, not a call that builds one."""
    expr = _unwrap(expr)
    if isinstance(expr, ast.Name):
        return expr.id in constructors
    return isinstance(expr, ast.Attribute) and expr.attr == "Permit"


def _permit_construction_problems(modname: str, tree: ast.AST, *, allow: bool) -> list[str]:
    if allow:
        return []
    constructors = _constructor_names(tree)
    out = [
        note("creates_a_permit", f"{modname}:{node.lineno} {_CREATE}")
        for node in ast.walk(tree) if _is_construct_call(node, constructors)
    ]
    out.extend(
        note("creates_a_permit", f"{modname}:{node.lineno} {_CREATE}")
        for node in _helper_construct_calls(tree, constructors)
    )
    return out


def _public_permit_returns(modname: str, tree: ast.AST, factory: str) -> list[str]:
    constructors = _constructor_names(tree)
    functions, modules = _factory_bindings(tree, factory)
    mints = _mint_names(tree, constructors, functions, modules)
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith("_"):
            continue
        if node.name in mints:
            out.append(f"{modname}:{node.lineno} {_PUBLIC_PERMIT}")
    return out


def permit_problems(
    sources: Mapping[str, tuple[str, bool]], issuer: str = PERMIT_ISSUER, factory: str = PERMIT_FACTORY,
) -> list[str]:
    """Only the governor creates a permit.

    The check factory module may also construct one, and only a private
    function there may return it. No public function outside the governor
    returns a new permit. A file under ``kazsocial.modules`` other than the
    governor may take a permit as an argument. Importing the factory, calling
    ``Permit`` under another name, or passing the class to a helper that calls
    it, each fail.
    """
    out = []
    for modname, (text, _) in sources.items():
        tree = ast.parse(text)
        if not _within(modname, "kazsocial.testing"):
            out.extend(_factory_import_problems(modname, tree, factory))
        if _within(modname, issuer):
            continue
        out.extend(_permit_construction_problems(modname, tree, allow=modname == factory))
        out.extend(_public_permit_returns(modname, tree, factory))
    return sorted(set(out))
