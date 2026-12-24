"""Shared test helpers: sample modules built in a fresh, importable package."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

from kazsocial.kernel.loader import ModuleInfo, find_builtin


def manifest_text(module_id: str, *, layer: int = 4, requires: Iterable[str] = (),
                  optional: Iterable[str] = (), extra: str = "") -> str:
    """A valid ``module.toml`` for a sample module."""
    def toml_list(items: Iterable[str]) -> str:
        return "[" + ", ".join(f'"{i}"' for i in items) + "]"
    return (f'id = "{module_id}"\nversion = "0.1.0"\ntitle_en = "Sample"\ntitle_ar = "عينة"\n'
            f'layer = {layer}\nkernel = ">=0.1,<1"\n'
            f"requires = {toml_list(requires)}\noptional = {toml_list(optional)}\n{extra}")


class SampleTree:
    """A package of sample modules under a temporary folder on ``sys.path``."""

    def __init__(self, base: Path, package: str) -> None:
        self.base = base
        self.package = package
        self.root = base / package
        self.root.mkdir()
        (self.root / "__init__.py").write_text('"""Sample modules."""\n', encoding="utf-8")

    def add(self, module_id: str, *, layer: int = 4, requires: Iterable[str] = (),
            optional: Iterable[str] = (), extra: str = "", manifest: str | None = None,
            ports: str | None = '"""Ports."""\n', files: Mapping[str, str] | None = None) -> Path:
        """Create one module; *files* maps paths inside it to their text."""
        folder = self.root
        for part in module_id.split("."):
            folder = folder / part
            folder.mkdir(exist_ok=True)
            init = folder / "__init__.py"
            if not init.exists():
                init.write_text('"""Sample."""\n', encoding="utf-8")
        text = manifest if manifest is not None else manifest_text(
            module_id, layer=layer, requires=requires, optional=optional, extra=extra)
        (folder / "module.toml").write_text(text, encoding="utf-8")
        if ports is not None:
            (folder / "ports.py").write_text(ports, encoding="utf-8")
        for name, body in (files or {}).items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return folder

    def modules(self) -> tuple[ModuleInfo, ...]:
        return find_builtin(self.root, self.package)


#: The modules that hold what the people part used to own (docs/08-modules.md, step 3).
PEOPLE_MODULES: tuple[str, ...] = ("tenancy", "identity", "i18n", "governor", "channels")


def people_options() -> tuple[object, ...]:
    """The people area's options, with those that moved into the people modules."""
    from kazsocial.options.areas.people import OPTIONS
    from kazsocial.options.registry import all_options
    return (*OPTIONS, *(o for o in all_options() if o.area in PEOPLE_MODULES))


def allowed_import(name: str, importer: str, legacy: tuple[str, ...]) -> bool:
    """Whether *importer* may import *name*: a legacy prefix, any module's ports, or its own module."""
    if any(name == p or name.startswith(p + ".") for p in legacy):
        return True
    if name.startswith("kazsocial.modules.") and name.endswith(".ports"):
        return True
    own = ".".join(importer.split(".")[:3])
    return importer.startswith("kazsocial.modules.") and (name == own or name.startswith(own + "."))


#: The modules that hold what the intelligence part used to own (docs/08-modules.md, step 4).
#: governor is in both parts: approvals came from people, the rules and tool tiers from intelligence.
INTELLIGENCE_MODULES: tuple[str, ...] = (
    "models", "knowledge", "moderation", "memory", "governor", "behaviour", "tools", "agent",
    "analytics", "evals",
)


def contract_module(area: str) -> str:
    """Where an area's contract lives: its module's ``ports`` once moved, else ``kazsocial.ports.<area>``."""
    moved = (*INTELLIGENCE_MODULES, *PEOPLE_MODULES)
    return f"kazsocial.modules.{area}.ports" if area in moved else f"kazsocial.ports.{area}"


def intelligence_options() -> tuple[object, ...]:
    """The intelligence area's options, with those that moved into the intelligence modules."""
    from kazsocial.options.areas.intelligence import OPTIONS
    from kazsocial.options.registry import all_options
    return (*OPTIONS, *(o for o in all_options() if o.area in INTELLIGENCE_MODULES))


@pytest.fixture(autouse=True)
def _no_account_held_yet(request: pytest.FixtureRequest) -> None:
    """The tests of one module share a database, and their made-up platform ids
    repeat. One organisation holds a platform account on an installation, so each
    test starts with no holder, whatever the tests before it connected."""
    if "ready" not in request.fixturenames:
        return
    migrator = getattr(request.getfixturevalue("ready"), "migrator", None)
    if migrator is not None:
        from test_runtime_repair import run

        run(migrator.execute("delete from conv_account_holders"))


@pytest.fixture
def sample_tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SampleTree:
    """An empty package for sample modules, importable for this test only."""
    monkeypatch.syspath_prepend(str(tmp_path))
    return SampleTree(tmp_path, f"kxsample_{uuid.uuid4().hex[:10]}")
