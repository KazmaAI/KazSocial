"""Finding modules, built in and from plugins, and ordering them by their dependencies.

Built-in modules are the folders under ``kazsocial/modules`` that hold a
``module.toml``; a module's id is its folder path, dotted (``networks/x`` is
``networks.x``). Plugins offer modules through the ``kazsocial.modules``
entry-point group; each entry point names a package that holds a
``module.toml``. Finding a module reads its manifest and imports none of its code.
"""

from __future__ import annotations

import heapq
import importlib.util
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import Final, Protocol

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.manifest import MANIFEST_FILE, ModuleManifest, load_manifest

#: The entry-point group through which plugins offer modules.
MODULES_GROUP: Final = "kazsocial.modules"
#: Where built-in modules live, and their package.
MODULES_ROOT: Final = Path(__file__).resolve().parents[1] / "modules"
MODULES_PACKAGE: Final = "kazsocial.modules"


class EntryPointLike(Protocol):
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class ModuleInfo:
    """A module that was found: its manifest, its package and its folder."""

    manifest: ModuleManifest
    package: str
    path: Path
    builtin: bool = True

    @property
    def id(self) -> str:
        return self.manifest.id


def find_builtin(root: Path = MODULES_ROOT, package: str = MODULES_PACKAGE) -> tuple[ModuleInfo, ...]:
    """Every module under *root*, sorted by id; none when *root* does not exist."""
    if not root.is_dir():
        return ()
    found = []
    for path in root.rglob(MANIFEST_FILE):
        if "__pycache__" in path.parts:
            continue
        folder_id = ".".join(path.parent.relative_to(root).parts)
        manifest = load_manifest(path)
        if manifest.id != folder_id:
            raise ConfigError(f"{path}: its id '{manifest.id}' does not match its folder '{folder_id}'")
        found.append(ModuleInfo(manifest, f"{package}.{folder_id}", path.parent))
    return tuple(sorted(found, key=lambda m: m.id))


def find_plugins(eps: Iterable[EntryPointLike] | None = None) -> tuple[ModuleInfo, ...]:
    """Every module offered through the ``kazsocial.modules`` entry points, without importing them."""
    if eps is None:
        eps = entry_points(group=MODULES_GROUP)
    found = []
    for ep in eps:
        try:
            spec = importlib.util.find_spec(ep.value)
        except ModuleNotFoundError:
            spec = None
        if spec is None or not spec.submodule_search_locations:
            raise ConfigError(f"The plugin module '{ep.name}' names '{ep.value}', which is not a package.")
        folder = Path(next(iter(spec.submodule_search_locations)))
        manifest = load_manifest(folder / MANIFEST_FILE)
        if manifest.id != ep.name:
            raise ConfigError(f"The plugin module '{ep.name}' declares the id '{manifest.id}'.")
        found.append(ModuleInfo(manifest, ep.value, folder, builtin=False))
    return tuple(sorted(found, key=lambda m: m.id))


def find_modules(root: Path = MODULES_ROOT, package: str = MODULES_PACKAGE,
                 eps: Iterable[EntryPointLike] | None = None) -> tuple[ModuleInfo, ...]:
    """Built-in modules and plugin modules together; an id may appear only once."""
    modules = find_builtin(root, package) + find_plugins(eps)
    seen: set[str] = set()
    for module in modules:
        if module.id in seen:
            raise ConfigError(f"The module id '{module.id}' is declared twice.")
        seen.add(module.id)
    return tuple(sorted(modules, key=lambda m: m.id))


def dependency_graph(modules: Sequence[ModuleInfo]) -> dict[str, set[str]]:
    """Module id -> the ids it depends on (required, and optional when present)."""
    present = {m.id for m in modules}
    return {m.id: {d for d in (*m.manifest.requires, *m.manifest.optional) if d in present}
            for m in modules}


def _ordered(graph: Mapping[str, set[str]], layers: Mapping[str, int]) -> tuple[list[str], set[str]]:
    """Kahn's order of *graph*, and the ids left over because they sit in or behind a loop."""
    waiting = {node: set(deps) for node, deps in graph.items()}
    ready = [(layers[n], n) for n, deps in waiting.items() if not deps]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        _, current = heapq.heappop(ready)
        order.append(current)
        del waiting[current]
        for other, deps in waiting.items():
            if current in deps:
                deps.discard(current)
                if not deps:
                    heapq.heappush(ready, (layers[other], other))
    return order, set(waiting)


def find_loop(graph: Mapping[str, set[str]]) -> str | None:
    """One loop in *graph*, as ``a -> b -> a``, or None when there is none."""
    _, left = _ordered(graph, {node: 0 for node in graph})
    if not left:
        return None
    path = [min(left)]
    while True:
        nxt = min(d for d in graph[path[-1]] if d in left)
        if nxt in path:
            return " -> ".join(path[path.index(nxt):] + [nxt])
        path.append(nxt)


def dependency_order(modules: Sequence[ModuleInfo]) -> tuple[ModuleInfo, ...]:
    """*modules* with every dependency before the modules that need it.

    Among modules that are ready together, the lower layer comes first, then the
    id. A missing required module or a dependency loop is a ``ConfigError``.
    """
    by_id = {m.id: m for m in modules}
    for module in modules:
        for dep in module.manifest.requires:
            if dep not in by_id:
                raise ConfigError(f"The module '{module.id}' requires '{dep}', which is not installed.")
    graph = dependency_graph(modules)
    order, left = _ordered(graph, {i: m.manifest.layer for i, m in by_id.items()})
    if left:
        raise ConfigError(f"The modules depend on each other in a loop: {find_loop(graph)}.")
    return tuple(by_id[i] for i in order)
