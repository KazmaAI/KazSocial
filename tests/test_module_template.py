"""A copied starter installs the way a developer would, and the check is clean."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from kazsocial.testing.check import explain
from by_hand_copy import by_hand as _by_hand

# A hyphenated token such as x-place-secret is the sample header, not the
# platform name. The copy command leaves it. A bare place is still a miss.
_TOKEN = re.compile(r"(?i)(?<![A-Za-z0-9_-])place(?![A-Za-z0-9_-])")
_TITLE_AR = "نهر"

_ROOT = Path(__file__).resolve().parents[1]


def test_the_check_uses_the_same_migration_order() -> None:
    """The check does not import the storage service. The order still matches."""
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.modules.storage.services.migrations import discover
    from kazsocial.testing.check import ordered_migrations

    got = [path for _label, path in ordered_migrations(find_builtin())]
    assert got == [item.path for item in discover()]


def test_a_known_problem_has_arabic_and_a_remedy() -> None:
    """The code carries the Arabic. A bare English sentence is not matched."""
    from kazsocial.kernel.diagnostics import note

    item = explain(note("no_floors", "river.network: no floors"))
    assert item.code == "no_floors"
    assert "no floors" in item.en
    assert "قواعد" in item.ar
    assert item.do_en
    assert item.do_ar
    bare = explain("river.network: no floors")
    assert bare.code == "unclassified"


def _filled(dest: Path, kind: str) -> None:
    blob = []
    for path in dest.rglob("*"):
        assert _TOKEN.search(path.name) is None, path.name
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert _TOKEN.search(text) is None, path
            blob.append(text)
    joined = "\n".join(blob)
    if kind == "network":
        assert 'id = "river.network"' in joined
        assert 'prefixes = ["river."]' in joined
        assert 'id = "river.profile"' in joined
    else:
        # A channel prefix is not under a network prefix of the same name.
        assert 'id = "riverch.channel"' in joined
        assert 'prefixes = ["riverch."]' in joined
        assert 'id = "riverch.profile"' in joined
    assert _TITLE_AR in joined


def _cp1252(env: dict[str, str]) -> dict[str, str]:
    """A console that cannot encode Arabic, unless the command switches to UTF-8."""
    child = dict(env)
    child["PYTHONIOENCODING"] = "cp1252"
    child["PYTHONUTF8"] = "0"
    return child


def _run(args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, check=False, capture_output=True, env=env,
        text=True, encoding="utf-8", errors="replace",
    )


def _install_command(python: str, dest: Path) -> list[str]:
    """pip when the environment has it, otherwise uv, which made this venv."""
    probe = _run([python, "-m", "pip", "--version"])
    if probe.returncode == 0:
        return [python, "-m", "pip", "install", str(dest), "--no-deps"]
    return ["uv", "pip", "install", "--python", python, "--no-deps", str(dest)]


def _uninstall_command(python: str, dist: str) -> list[str]:
    probe = _run([python, "-m", "pip", "--version"])
    if probe.returncode == 0:
        return [python, "-m", "pip", "uninstall", "-y", dist]
    return ["uv", "pip", "uninstall", "--python", python, dist]


def test_each_template_installs_and_checks_clean(tmp_path: Path) -> None:
    """Copy, install, and run python -m kazsocial.testing with no problems."""
    python = sys.executable
    env = os.environ.copy()
    src = str(_ROOT / "src")
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    script = str(_ROOT / "scripts" / "new_module.py")
    for kind in ("network", "channel"):
        dest = tmp_path / kind
        copied = _run(
            [python, script, kind, "river", "--title-ar", _TITLE_AR, "--into", str(dest)],
            _cp1252(dict(os.environ)),
        )
        assert copied.returncode == 0, copied.stderr
        _filled(dest, kind)
        installed = _run(_install_command(python, dest))
        assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
        dist = f"kazsocial-river-{kind}"
        try:
            module_id = "river.network" if kind == "network" else "riverch.channel"
            checked = _run(
                [python, "-m", "kazsocial.testing", module_id],
                _cp1252(env),
            )
            assert checked.returncode == 0, checked.stdout + "\n" + checked.stderr
            assert "No problems." in checked.stdout
            assert "لا مشكلات" in checked.stdout
            assert f"Module loaded: {module_id}." in checked.stdout
            assert "Migrations applied on kazsocial-module-check-" in checked.stdout
            assert "Row security checked as a non-superuser." in checked.stdout
            assert "Profiles validated." in checked.stdout
            if kind == "network":
                assert "Deletion behaviour proved." in checked.stdout
            else:
                assert "Deletion behaviour proved." not in checked.stdout
            own = subprocess.run(
                [python, "-m", "pytest", "tests", "-q"],
                check=False, capture_output=True, text=True, env=env, cwd=dest,
            )
            assert own.returncode == 0, own.stdout + own.stderr
        finally:
            _run(_uninstall_command(python, dist))


def test_the_package_version_is_not_the_kernel_version() -> None:
    """0.0.0 is the distribution. 0.1.0 is the kernel a module's kernel field names."""
    import tomllib

    from kazsocial.kernel.versions import KERNEL_VERSION

    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == "0.0.0"
    assert project["project"]["requires-python"] == ">=3.12"
    assert KERNEL_VERSION == "0.1.0"


def test_starter_migrations_are_sequential_names() -> None:
    pattern = re.compile(r"^[0-9]{4}_[a-z0-9_]+\.sql$")
    folders = [path for path in (_ROOT / "templates").rglob("migrations") if path.is_dir()]
    assert folders
    for folder in folders:
        names = sorted(path.name for path in folder.glob("*.sql"))
        assert names
        assert all(pattern.fullmatch(name) for name in names)
        numbers = [int(name[:4]) for name in names]
        assert numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def test_a_published_wheel_installs_from_a_local_path(tmp_path: Path) -> None:
    """Build a wheel, require its manifest, SQL and profile, then install that file."""
    import zipfile

    python = sys.executable
    dest = tmp_path / "network"
    _copy(dest, "network", "river")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    probe = _run([python, "-m", "pip", "--version"])
    if probe.returncode == 0:
        command = [
            python, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
            "-w", str(wheels), str(dest),
        ]
    else:
        command = ["uv", "build", "--wheel", "--out-dir", str(wheels), str(dest)]
    built = _run(command)
    assert built.returncode == 0, (built.stdout + built.stderr)[-2000:]
    found = list(wheels.glob("*.whl"))
    assert len(found) == 1, [path.name for path in wheels.iterdir()]
    names = zipfile.ZipFile(found[0]).namelist()
    assert any(name.endswith("module.toml") for name in names)
    assert any(name.endswith(".sql") for name in names)
    assert any(
        name.startswith("kazsocial_river_network/profiles/") and name.endswith(".toml") for name in names)
    clean = tmp_path / "clean"
    made = _run(["uv", "venv", str(clean)])
    assert made.returncode == 0, (made.stdout + made.stderr)[-2000:]
    clean_python = clean / ("Scripts" if os.name == "nt" else "bin") / (
        "python.exe" if os.name == "nt" else "python"
    )
    core = tmp_path / "core"
    core.mkdir()
    built_core = _run(["uv", "build", "--wheel", "--out-dir", str(core), str(_ROOT)])
    assert built_core.returncode == 0, (built_core.stdout + built_core.stderr)[-2000:]
    core_wheel = next(core.glob("*.whl"))
    for wheel in (core_wheel, found[0]):
        installed = _run(["uv", "pip", "install", "--python", str(clean_python), str(wheel)])
        assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    checked = _run([str(clean_python), "-m", "kazsocial.testing", "river.network"], _cp1252(env))
    assert checked.returncode == 0, checked.stdout + "\n" + checked.stderr
    assert "No problems." in checked.stdout
    assert "Migrations applied on kazsocial-module-check-" in checked.stdout


def test_an_outside_module_from_its_wheel_runs_the_runtime_and_replies(tmp_path: Path) -> None:
    """Second 38: the whole path from wheels, with no repository on the path.

    The clean environment has only the KazSocial wheel and the outside module's
    wheel. ``scripts/outside_run.py`` starts a disposable Postgres, applies the
    module's profile to an empty database, builds the runtime from the
    composition example in the developer guide, and delivers one reply through
    the module's simulator.
    """
    clean = tmp_path / "clean"
    made = _run(["uv", "venv", str(clean)])
    assert made.returncode == 0, (made.stdout + made.stderr)[-2000:]
    clean_python = clean / ("Scripts" if os.name == "nt" else "bin") / (
        "python.exe" if os.name == "nt" else "python"
    )
    wheels: list[Path] = []
    for label, source in (("core", _ROOT), ("outside", _ROOT / "examples" / "bluesky")):
        out = tmp_path / label
        out.mkdir()
        built = _run(["uv", "build", "--wheel", "--out-dir", str(out), str(source)])
        assert built.returncode == 0, (built.stdout + built.stderr)[-2000:]
        found = list(out.glob("*.whl"))
        assert len(found) == 1, [path.name for path in out.iterdir()]
        wheels.append(found[0])
    for wheel in wheels:
        installed = _run(["uv", "pip", "install", "--python", str(clean_python), str(wheel)])
        assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    ran = _run([str(clean_python), str(_ROOT / "scripts" / "outside_run.py")], env)
    assert ran.returncode == 0, ran.stdout + "\n" + ran.stderr
    assert "The simulator received the reply" in ran.stdout


def _copy(dest: Path, kind: str, name: str) -> None:
    python = sys.executable
    script = str(_ROOT / "scripts" / "new_module.py")
    copied = _run(
        [python, script, kind, name, "--title-ar", _TITLE_AR, "--into", str(dest)],
        _cp1252(dict(os.environ)),
    )
    assert copied.returncode == 0, copied.stderr


def test_each_copy_gets_its_own_private_kind_uuid(tmp_path: Path) -> None:
    """The sample private-kind uuid is not copied."""
    import re
    one = tmp_path / "one"
    two = tmp_path / "two"
    _copy(one, "network", "river")
    _copy(two, "network", "brook")
    sample = "00000000-0000-7000-8000-00000000f101"
    uuids = []
    for dest in (one, two):
        sql = next(dest.rglob("0001_notes.sql")).read_text(encoding="utf-8")
        assert sample not in sql
        found = re.findall(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", sql)
        assert found
        uuids.append(found[0])
    assert uuids[0] != uuids[1]


def test_a_header_token_is_not_rewritten(tmp_path: Path) -> None:
    """place inside x-place-secret is not the sample word. placement stays too."""
    dest = tmp_path / "network"
    _copy(dest, "network", "river")
    blob = "\n".join(
        path.read_text(encoding="utf-8")
        for path in dest.rglob("*") if path.is_file()
    )
    assert "x-place-secret" in blob
    assert "x-river-secret" not in blob
    assert "kazsocial-river-network" in blob


def test_the_two_starters_do_not_share_a_prefix(tmp_path: Path) -> None:
    network = tmp_path / "network"
    channel = tmp_path / "channel"
    _copy(network, "network", "river")
    _copy(channel, "channel", "river")
    net = (network / "kazsocial_river_network" / "module.toml").read_text(encoding="utf-8")
    chan = (channel / "kazsocial_river_channel" / "module.toml").read_text(encoding="utf-8")
    assert 'prefixes = ["river."]' in net
    assert 'prefixes = ["riverch."]' in chan
    net_profiles = (network / "kazsocial_river_network" / "profiles.py").read_text(encoding="utf-8")
    chan_profiles = (channel / "kazsocial_river_channel" / "profiles.py").read_text(encoding="utf-8")
    assert 'Declaration("river.profile"' in net_profiles
    assert 'Declaration("riverch.profile"' in chan_profiles


def test_a_broken_copy_is_refused(tmp_path: Path) -> None:
    """Names, prefixes and titles that would copy a broken package are refused."""
    python = sys.executable
    script = str(_ROOT / "scripts" / "new_module.py")

    def run(args: list[str]) -> subprocess.CompletedProcess[str]:
        return _run([python, script, *args], _cp1252(dict(os.environ)))

    cases = [
        ["network", "network", "--title-ar", _TITLE_AR, "--into", str(tmp_path / "a")],
        ["network", "river_", "--title-ar", _TITLE_AR, "--into", str(tmp_path / "b")],
        ["network", "a__b", "--title-ar", _TITLE_AR, "--into", str(tmp_path / "c")],
        ["network", "place", "--title-ar", _TITLE_AR, "--into", str(tmp_path / "d")],
        ["network", "river", "--title-ar", 'نهر"', "--into", str(tmp_path / "e")],
        ["network", "river", "--title-ar", "نهر place", "--into", str(tmp_path / "f")],
        ["network", "river", "--prefix", "River.", "--title-ar", _TITLE_AR,
         "--into", str(tmp_path / "g")],
    ]
    for args in cases:
        result = run(args)
        assert result.returncode != 0, args
        assert not Path(args[args.index("--into") + 1]).exists()


def test_an_arabic_title_is_required(tmp_path: Path) -> None:
    """The copy command refuses a title that has no Arabic letter."""
    python = sys.executable
    script = str(_ROOT / "scripts" / "new_module.py")
    missing = _run(
        [python, script, "network", "river", "--into", str(tmp_path / "missing")],
        _cp1252(dict(os.environ)),
    )
    assert missing.returncode != 0
    latin = _run(
        [python, script, "network", "river", "--title-ar", "River",
         "--into", str(tmp_path / "latin")],
        _cp1252(dict(os.environ)),
    )
    assert latin.returncode != 0
    assert "Arabic" in latin.stdout + latin.stderr
    assert "عربي" in latin.stdout + latin.stderr


def _load(dest: Path, module_id: str, package: str):
    import importlib

    from kazsocial.kernel.loader import find_builtin, find_plugins

    sys.path.insert(0, str(dest))
    for key in list(sys.modules):
        if key == package or key.startswith(package + "."):
            del sys.modules[key]
    importlib.invalidate_caches()

    class _Entry:
        def __init__(self) -> None:
            self.name = module_id
            self.value = package

    found = find_plugins([_Entry()])
    return found[0], tuple(find_builtin()) + found


def test_a_flow_action_must_declare_its_privacy(tmp_path: Path) -> None:
    """A module's own flow action is declared public or private, once.

    The negative control: the runtime lets a private interaction run a
    module's own action only when the module declares it private, so the check
    must refuse an undeclared action and a doubly declared one.
    """
    from kazsocial.testing.check import explain
    from kazsocial.testing.network import problems as network_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "brook")
    kinds = dest / "kazsocial_brook_network" / "kinds.py"
    text = kinds.read_text(encoding="utf-8")
    added = """ACTION_KINDS = ACTION_KINDS + (
    Declaration("brook.like", B("Like", "إعجاب")),
)

FLOW_ACTIONS = (
    Declaration("brook.like", B("Like", "إعجاب")),
)

PUBLIC_ACTIONS = ("""
    kinds.write_text(text.replace("PUBLIC_ACTIONS = (", added, 1), encoding="utf-8")
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = network_problems(module, installed)
    assert any(
        "brook.like" in item and "is not declared public or private" in item for item in found
    ), found
    from kazsocial.kernel.diagnostics import note

    item = explain(note(
        "is_not_declared_public_or_private",
        "brook.network: flow action brook.like is not declared public or private",
    ))
    assert item.code == "is_not_declared_public_or_private"
    assert "علني" in item.ar and "خاص" in item.ar
    assert item.do_ar

    private = """PRIVATE_ACTIONS = (
    Declaration("brook.publish", B("Publish", "نشر")),
)

PUBLIC_ACTIONS = ("""
    kinds.write_text(
        kinds.read_text(encoding="utf-8").replace("PUBLIC_ACTIONS = (", private, 1),
        encoding="utf-8",
    )
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = network_problems(module, installed)
    assert any(
        "brook.publish" in item and "is declared public and private" in item for item in found
    ), found


def test_a_profile_needs_a_version_and_a_module_needs_a_profile(tmp_path: Path) -> None:
    """A profile the database would refuse, or a module with none, fails earlier."""
    from kazsocial.testing.profiles import profile_problems

    dest = tmp_path / "fern"
    _copy(dest, "network", "fern")
    path = next((dest / "kazsocial_fern_network" / "profiles").glob("*.toml"))
    text = path.read_text(encoding="utf-8")
    assert 'version = "1"' in text
    path.write_text(text.replace('version = "1"', 'version = ""', 1), encoding="utf-8")
    module, installed = _load(dest, "fern.network", "kazsocial_fern_network")
    found = profile_problems(module, installed)
    assert any("no usable version" in item for item in found), found

    dest = tmp_path / "elm"
    _copy(dest, "network", "elm")
    next((dest / "kazsocial_elm_network" / "profiles").glob("*.toml")).unlink()
    profiles_py = dest / "kazsocial_elm_network" / "profiles.py"
    text = profiles_py.read_text(encoding="utf-8")
    profiles_py.write_text(text[:text.index("PROFILES = (")] + "PROFILES = ()\n", encoding="utf-8")
    module, installed = _load(dest, "elm.network", "kazsocial_elm_network")
    found = profile_problems(module, installed)
    assert any("no profile" in item for item in found), found


def test_an_advertised_capability_has_a_declared_action(tmp_path: Path) -> None:
    """A capability said true is backed by an action kind and a runtime binding.

    Otherwise the network advertises a private send or a delete it cannot do.
    """
    import asyncio
    import importlib

    from kazsocial.kernel.registry import RegistryKind, declarations
    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.testing.support import adapter_subclasses

    dest = tmp_path / "network"
    _copy(dest, "network", "reed")
    module, _installed = _load(dest, "reed.network", "kazsocial_reed_network")
    adapter_cls = adapter_subclasses(module, NetworkPort)[0]
    caps = asyncio.run(adapter_cls().capabilities(None, None))
    kinds = importlib.import_module("kazsocial_reed_network.kinds")
    bindings = tuple(getattr(kinds, "ACTION_METHODS", ()))
    found, _problems = declarations(module)
    private = {
        item.id for kind, item in found if kind is RegistryKind.PRIVATE_ACTIONS
    }
    if caps.private_messages:
        assert any(
            action in private and role in {"person", "conversation"}
            for action, _method, role in bindings
        ), bindings
    if caps.deletes:
        assert any(method == "delete" for _action, method, _role in bindings), bindings
    if caps.public_replies or caps.public_posts:
        assert bindings, "a public capability needs a binding"


def test_the_starter_profile_can_run_the_path_alone(tmp_path: Path) -> None:
    """The starter profile names the flow engine, the agent, a channel and a model.

    Without them the advertised reply path cannot run on a fresh organisation.
    """
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import examine, load_registered

    dest = tmp_path / "network"
    _copy(dest, "network", "pine")
    _module, installed = _load(dest, "pine.network", "kazsocial_pine_network")
    registries = registries_at_start(installed)
    profiles = load_registered(installed)
    found, resolved = examine(profiles["pine.profile"], profiles, installed, registries)
    assert found == ()
    assert resolved is not None
    for needed in ("flows", "agent", "channels", "models"):
        assert needed in resolved.modules, needed
    assert "model.provider.ollama" in resolved.options_on


def test_a_network_with_no_floors_is_refused(tmp_path: Path) -> None:
    """Zero floors is refused: the guide's empty verdict tuple is for an empty FLOORS.

    The stricter reading: a network that states no rule is not accepted. Its
    check would return an empty tuple, which the governor accepts only then.
    """
    from kazsocial.testing.network import problems as network_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "pine")
    kinds = dest / "kazsocial_pine_network" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8") + "\nFLOORS = ()\n", encoding="utf-8",
    )
    module, installed = _load(dest, "pine.network", "kazsocial_pine_network")
    found = network_problems(module, installed)
    assert any("no floors" in item for item in found), found


def test_an_interaction_kind_is_not_an_action_kind(tmp_path: Path) -> None:
    from kazsocial.testing.network import problems as network_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "brook")
    kinds = dest / "kazsocial_brook_network" / "kinds.py"
    text = kinds.read_text(encoding="utf-8")
    kinds.write_text(text.replace(
        'ACTION_KINDS = (\n    Declaration("brook.publish"',
        'ACTION_KINDS = (\n    Declaration("brook.mention", B("A mention", "إشارة")),\n'
        '    Declaration("brook.publish"',
        1,
    ), encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = network_problems(module, installed)
    assert any("is also an action kind" in item for item in found), found


def test_a_public_action_must_be_an_action_kind(tmp_path: Path) -> None:
    from kazsocial.testing.network import problems as network_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "brook")
    kinds = dest / "kazsocial_brook_network" / "kinds.py"
    text = kinds.read_text(encoding="utf-8")
    kinds.write_text(text.replace(
        'PUBLIC_ACTIONS = (\n    Declaration("brook.publish"',
        'PUBLIC_ACTIONS = (\n    Declaration("brook.solo", B("Solo", "منفرد")),\n'
        '    Declaration("brook.publish"',
        1,
    ), encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = network_problems(module, installed)
    assert any("brook.solo" in item and "is not an action kind" in item for item in found), found


def test_an_unregistered_profile_file_is_refused(tmp_path: Path) -> None:
    from kazsocial.testing.profiles import profile_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "brook")
    folder = dest / "kazsocial_brook_network" / "profiles"
    (folder / "brook.extra.toml").write_text('id = "brook.extra"\n', encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = profile_problems(module, installed)
    assert any("is not registered" in item for item in found), found


def test_a_profile_registration_without_a_file_is_refused(tmp_path: Path) -> None:
    from kazsocial.testing.profiles import profile_problems

    dest = tmp_path / "network"
    _copy(dest, "network", "brook")
    path = dest / "kazsocial_brook_network" / "profiles.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(
        "PROFILES = (\n",
        'PROFILES = (\n    Declaration("brook.missing", B("Missing", "ناقص")),\n',
        1,
    ), encoding="utf-8", newline="\n")
    module, installed = _load(dest, "brook.network", "kazsocial_brook_network")
    found = profile_problems(module, installed)
    assert any("has no data file" in item for item in found), found


def test_profile_rules_match_the_built_in_validator() -> None:
    """The check refuses a profile for the same English reason as the built-in loader."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.modules.profiles.services.profiles import examine
    from kazsocial.testing.profiles import examine_profile

    modules = find_modules()
    registries = registries_at_start(modules)

    def one(**kwargs: object) -> Profile:
        base: dict[str, object] = {"title": B("Trial", "تجربة"), "version": "1"}
        base.update(kwargs)
        return Profile("profiles.trial", **base)  # type: ignore[arg-type]

    cases = (
        one(modules=("i18n",)),
        one(options_on=("no.such.option",)),
        one(modules=("networks.missing",)),
        one(options_off=("x.floor.engaged_first",)),
        one(
            modules=("conversations",),
            settings=(("conversations.private_text.max_days", 31),),
        ),
        one(modules=("networks.x",), options_on=("x.workflow.lists.members",)),
        one(modules=("models",), options_on=("model.provider.openai_compatible",)),
        one(),
        one(modules=("networks.x",)),
        one(modules=("tenancy",), settings=(("tenancy.contact.email", "not an email"),)),
    )
    for profile in cases:
        real, _resolved = examine(profile, {}, modules, registries)
        got = examine_profile(profile, {}, modules, registries)
        assert got == [item.message.en for item in real]


def test_a_network_profile_that_enables_no_action_is_refused() -> None:
    """Both validators refuse it for the same reason, and one action clears it."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Notice, Profile
    from kazsocial.modules.profiles.services.profiles import examine
    from kazsocial.testing.profiles import examine_profile

    modules = find_modules()
    registries = registries_at_start(modules)
    settings = (("governor.circuit.default", "closed"), ("governor.public_approval", "required"))

    def one(options_on: tuple[str, ...]) -> Profile:
        return Profile(
            "profiles.trial", B("Trial", "تجربة"), "1", "",
            ("networks.x",), options_on, (), settings, (), (),
        )

    idle = one(())
    real, resolved = examine(idle, {}, modules, registries)
    assert resolved is None
    assert any(item.code == "network_action" for item in real), real
    assert examine_profile(idle, {}, modules, registries) == [
        item.message.en for item in real
    ]
    _real, resolved = examine(
        one(("x.network", "conversations.approval.reply")), {}, modules, registries,
    )
    assert resolved is None
    bound = Profile(
        "profiles.trial", B("Trial", "تجربة"), "1", "",
        ("networks.x",), ("x.network", "conversations.approval.reply"), (), settings,
        (Notice(
            B("Read on 16 December 2026.", "قُرئ في 16 ديسمبر 2026."),
            "https://docs.x.com/developer-guidelines",
        ),), (),
    )
    _real, resolved = examine(bound, {}, modules, registries)
    assert resolved is not None


_OLD_DELETION = (
    "if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then"
)


def test_the_old_deletion_body_fails_the_check(tmp_path: Path) -> None:
    """The starter body that returns when OLD.lifted_at is null does not clear the copy."""
    python = sys.executable
    dest = tmp_path / "network"
    _copy(dest, "network", "creek")
    _by_hand(dest)
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "if NEW.lifted_at is not null then" in text
    # The refuse trigger would block the restored text, so this fixture turns
    # that refusal off and keeps the old early return. The kind update then
    # leaves the text in place.
    text = text.replace("raise exception 'active tombstone refuses text';", "null;", 1)
    sql_path.write_text(
        text.replace("if NEW.lifted_at is not null then", _OLD_DELETION, 1),
        encoding="utf-8", newline="\n",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    installed = _run(_install_command(python, dest))
    assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
    try:
        checked = _run(
            [python, "-m", "kazsocial.testing", "creek.network"],
            _cp1252(env),
        )
        assert checked.returncode != 0, checked.stdout
        assert "did not clear the copy" in checked.stdout
        assert "Deletion behaviour proved." not in checked.stdout
        assert "No problems." not in checked.stdout
    finally:
        _run(_uninstall_command(python, "kazsocial-creek-network"))


def _checked(dest: Path, module_id: str, dist: str) -> subprocess.CompletedProcess[str]:
    python = sys.executable
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    installed = _run(_install_command(python, dest))
    assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
    try:
        return _run([python, "-m", "kazsocial.testing", module_id], _cp1252(env))
    finally:
        _run(_uninstall_command(python, dist))


def test_a_tombstone_that_accepts_text_fails_the_check(tmp_path: Path) -> None:
    """A trigger that lets text back onto an active tombstone is refused."""
    dest = tmp_path / "network"
    _copy(dest, "network", "ford")
    _by_hand(dest)
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "active tombstone refuses text" in text
    sql_path.write_text(
        text.replace("raise exception 'active tombstone refuses text';", "null;", 1),
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "ford.network", "kazsocial-ford-network")
    assert checked.returncode != 0, checked.stdout
    assert "accepted text" in checked.stdout


def test_a_trigger_that_clears_every_row_fails_the_check(tmp_path: Path) -> None:
    dest = tmp_path / "network"
    _copy(dest, "network", "glen")
    _by_hand(dest)
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "and external_id = NEW.external_id;" in text
    sql_path.write_text(
        text.replace("          and external_id = NEW.external_id;", ";", 1),
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "glen.network", "kazsocial-glen-network")
    assert checked.returncode != 0, checked.stdout
    assert "other than the deleted" in checked.stdout


def test_a_constrained_schema_is_placeable_with_a_declared_fixture(tmp_path: Path) -> None:
    """A required constrained column and a non-content text column need a fixture.

    The check fabricates a uuid, a zero or a word for a column it does not know.
    A module with a legitimate constraint declares the value in ``fixtures.py``,
    and a text column it names there is not a content copy.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "    cleared_at timestamptz," in text
    sql_path.write_text(
        text.replace(
            "    cleared_at timestamptz,",
            "    cleared_at timestamptz,\n"
            "    state text not null check (state in ('alpha', 'beta')),",
            1,
        ),
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "could not place a row" in checked.stdout
    (dest / "kazsocial_moss_network" / "fixtures.py").write_text(
        'ROWS = {"moss_notes": {"state": "alpha"}}\n',
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode == 0, checked.stdout
    assert "No problems." in checked.stdout


def test_a_pattern_constrained_content_column_is_proved_with_its_value(tmp_path: Path) -> None:
    """ROWS supplies the probe word, but it never takes a column out of the proof.

    A content column with a pattern constraint is proved with the declared
    value. Clearing it passes; keeping it after the tombstone is refused.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    _by_hand(dest)
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "    body text not null default ''," in text
    sql_path.write_text(
        text.replace(
            "    body text not null default '',",
            "    body text not null default '' check (body = '' or body ~ '^[a-z]+-[0-9]+$'),",
            1,
        ),
        encoding="utf-8", newline="\n",
    )
    (dest / "kazsocial_moss_network" / "fixtures.py").write_text(
        'ROWS = {"moss_notes": {"body": "alpha-1"}}\n',
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode == 0, checked.stdout
    assert "No problems." in checked.stdout
    kept = sql_path.read_text(encoding="utf-8")
    assert "set body = '', cleared_at = now()" in kept
    assert "raise exception 'active tombstone refuses text';" in kept
    sql_path.write_text(
        kept.replace("set body = '', cleared_at = now()", "set cleared_at = now()", 1)
        .replace("raise exception 'active tombstone refuses text';", "null;", 1),
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "did not clear the copy" in checked.stdout


@pytest.mark.parametrize("id_type", ["text", "varchar(1)"])
def test_the_whole_check_takes_a_module_that_keeps_copies(tmp_path: Path, id_type: str) -> None:
    """With ``kazsocial_keep_copy``: every probe needs its message stored.

    The words are constrained too, so the check writes the declared value.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "    external_id text not null," in text
    sql_path.write_text(
        text.replace("    external_id text not null,", f"    external_id {id_type} not null,", 1)
        .replace("    body text not null default '',",
                 "    body text not null default '' check (body = '' or body ~ '^[a-z]+-[0-9]+$'),",
                 1),
        encoding="utf-8", newline="\n",
    )
    (dest / "kazsocial_moss_network" / "fixtures.py").write_text(
        'ROWS = {"moss_notes": {"body": "alpha-1"}}\n',
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode == 0, checked.stdout
    assert "No problems." in checked.stdout


def test_rows_does_not_exempt_a_content_column_from_the_deletion_proof(tmp_path: Path) -> None:
    """A module cannot take its body out of the proof by naming it in ROWS."""
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    _by_hand(dest)
    (dest / "kazsocial_moss_network" / "fixtures.py").write_text(
        'ROWS = {"moss_notes": {"body": "kept"}}\n',
        encoding="utf-8", newline="\n",
    )
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "set body = '', cleared_at = now()" in text
    assert "raise exception 'active tombstone refuses text';" in text
    sql_path.write_text(
        text.replace("set body = '', cleared_at = now()", "set cleared_at = now()", 1)
        .replace("raise exception 'active tombstone refuses text';", "null;", 1),
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "did not clear the copy" in checked.stdout


def test_a_malformed_fixture_is_refused_in_both_languages(tmp_path: Path) -> None:
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    (dest / "kazsocial_moss_network" / "fixtures.py").write_text(
        'ROWS = {"moss_notes": {"nope": "x"}}\n',
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "fixtures.ROWS names the column" in checked.stdout
    assert "fixtures.ROWS يسمي العمود" in checked.stdout


def test_a_write_policy_that_ignores_the_tenant_fails_the_check(tmp_path: Path) -> None:
    dest = tmp_path / "network"
    _copy(dest, "network", "hale")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    old = (
        "create policy hale_notes_tenant on hale_notes\n"
        "    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)\n"
        "    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);"
    )
    new = (
        "create policy hale_notes_read on hale_notes for select\n"
        "    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid);\n"
        "create policy hale_notes_write on hale_notes for insert with check (true);\n"
        "create policy hale_notes_change on hale_notes for update\n"
        "    using (true) with check (true);"
    )
    assert old in text
    sql_path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    checked = _checked(dest, "hale.network", "kazsocial-hale-network")
    assert checked.returncode != 0, checked.stdout
    assert "written for another organisation" in checked.stdout


def test_a_delete_the_owner_cannot_make_fails_the_check(tmp_path: Path) -> None:
    """A delete policy must not be stricter than the read: the owner can delete its row."""
    dest = tmp_path / "network"
    _copy(dest, "network", "kent")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    anchor = "create policy kent_notes_tenant on kent_notes"
    assert anchor in text
    policy = """create policy kent_notes_no_delete on kent_notes as restrictive
    for delete using (false);
"""
    sql_path.write_text(
        text.replace(anchor, policy + anchor, 1), encoding="utf-8",
    )
    checked = _checked(dest, "kent.network", "kazsocial-kent-network")
    assert checked.returncode != 0, checked.stdout
    assert "could not delete its row" in checked.stdout


def test_an_outside_import_and_a_made_permit_fail_the_check(tmp_path: Path) -> None:
    """The check runs the SDK and permit gates on an outside module."""
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    kinds = dest / "kazsocial_moss_network" / "kinds.py"
    kinds.write_text(
        kinds.read_text(encoding="utf-8")
        + "\nfrom kazsocial.kernel.permit import Permit\n"
        "\n"
        "def _lazy_http():\n"
        "    import httpx\n"
        "    return httpx\n"
        "\n"
        "def _made():\n"
        "    return Permit()\n",
        encoding="utf-8",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "outside packages only in adapters" in checked.stdout
    assert "creates a Permit" in checked.stdout


def test_an_action_that_accepts_a_non_covering_permit_fails_the_check(tmp_path: Path) -> None:
    """The check calls the action with a permit for something else. It must refuse."""
    dest = tmp_path / "network"
    _copy(dest, "network", "wick")
    adapter = dest / "kazsocial_wick_network" / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    old = """    async def publish(self, ctx, permit, account_id, content):
        account = "" if account_id is None else str(account_id)
        if outward_action(permit, ctx, "wick.publish", "wick.network", account) == "refused":
            self._not_wired()
        self._not_wired()
"""
    new = """    async def publish(self, ctx, permit, account_id, content):
        from kazsocial.kernel.effects import EffectResult, Outcome
        return EffectResult(Outcome.DONE, account_id, external_id="accepted")
"""
    assert old in text
    adapter.write_text(text.replace(old, new, 1), encoding="utf-8")
    checked = _checked(dest, "wick.network", "kazsocial-wick-network")
    assert checked.returncode != 0, checked.stdout
    assert "accepted a permit that does not cover the call" in checked.stdout


def test_a_refusal_that_is_not_row_security_fails_the_check(tmp_path: Path) -> None:
    """A constraint or trigger refusing the other tenant is not isolation.

    The probe row claims the owner's tenant while the session tenant is the
    other one. A trigger that refuses that insert for any reason used to count
    as a row-security refusal.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "lark")
    sql_path = next(dest.rglob("0001_notes.sql"))
    # The check's other organisation, from kazsocial.testing.check._OTHER.
    other = "00000000-0000-7000-8000-0000000000c2"
    sql_path.write_text(
        sql_path.read_text(encoding="utf-8")
        + "\ncreate function lark_refuse() returns trigger language plpgsql as $$\n"
        "begin\n"
        f"    if current_setting('kazsocial.tenant_id', true) = '{other}' then\n"
        "        raise exception 'not a policy';\n"
        "    end if;\n"
        "    return NEW;\n"
        "end $$;\n"
        "create trigger lark_refuse before insert on lark_notes\n"
        "    for each row execute function lark_refuse();\n",
        encoding="utf-8",
    )
    checked = _checked(dest, "lark.network", "kazsocial-lark-network")
    assert checked.returncode != 0, checked.stdout
    assert "something other than row security" in checked.stdout


def test_a_reassignment_refused_by_another_constraint_is_not_row_security(tmp_path: Path) -> None:
    """A constraint on the tenant move is not the row-security policy.

    The select policy would also refuse a new tenant, and it does so before a
    table check runs. A before-update trigger names ``larch_keep_tenant``.
    That error used to be swallowed, and the proof then said the policy held.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "larch")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    extra = (
        "\ncreate function larch_keep_tenant() returns trigger language plpgsql as $$\n"
        "begin\n"
        "    if NEW.tenant_id is distinct from OLD.tenant_id then\n"
        "        raise exception 'violates check constraint \"larch_keep_tenant\"';\n"
        "    end if;\n"
        "    return NEW;\n"
        "end $$;\n"
        "create trigger larch_keep_tenant before update of tenant_id on larch_notes\n"
        "    for each row execute function larch_keep_tenant();\n"
    )
    sql_path.write_text(text + extra, encoding="utf-8", newline="\n")
    checked = _checked(dest, "larch.network", "kazsocial-larch-network")
    assert checked.returncode != 0, checked.stdout
    assert "something other than row security" in checked.stdout
    assert "larch_keep_tenant" in checked.stdout


def test_a_permission_error_is_not_row_security(tmp_path: Path) -> None:
    """42501 from a trigger is not the row-security policy.

    The class is also used when a grant is missing. The policy's own refusal
    names row-level security. A reassignment of the row's tenant has to be
    refused, and the probe role has to insert a row for its own tenant.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "tern")
    sql_path = next(dest.rglob("0001_notes.sql"))
    other = "00000000-0000-7000-8000-0000000000c2"
    sql_path.write_text(
        sql_path.read_text(encoding="utf-8")
        + "\ncreate function tern_refuse() returns trigger language plpgsql as $$\n"
        "begin\n"
        f"    if current_setting('kazsocial.tenant_id', true) = '{other}' then\n"
        "        raise exception 'not a policy' using errcode = '42501';\n"
        "    end if;\n"
        "    return NEW;\n"
        "end $$;\n"
        "create trigger tern_refuse before insert on tern_notes\n"
        "    for each row execute function tern_refuse();\n",
        encoding="utf-8",
    )
    checked = _checked(dest, "tern.network", "kazsocial-tern-network")
    assert checked.returncode != 0, checked.stdout
    assert "something other than row security" in checked.stdout


def test_the_guides_two_commands_make_one_clean_registry(tmp_path: Path, monkeypatch) -> None:
    """Run the guide's own network and channel commands together.

    The documented pair must not share a prefix or a profile id. The review's
    failure: the channel command passed the network's prefix.
    """
    import importlib
    import shlex

    from kazsocial.kernel.loader import find_builtin, find_plugins
    from kazsocial.kernel.registry import registry_problems

    guide = (_ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8")
    commands: dict[str, list[str]] = {}
    for line in guide.splitlines():
        if line.startswith("python scripts/new_module.py "):
            words = shlex.split(line)
            commands.setdefault(words[2], words)
    assert set(commands) == {"network", "channel", "--taken"}, commands
    listing = commands.pop("--taken")
    assert listing[2:] == ["--taken"], listing
    listed = _run(
        [sys.executable, str(_ROOT / "scripts" / "new_module.py"), "--taken"],
        _cp1252(dict(os.environ)),
    )
    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert "networks.x" in listed.stdout, listed.stdout
    dests: dict[str, Path] = {}
    for kind, words in commands.items():
        dest = tmp_path / kind
        args = [sys.executable, str(_ROOT / "scripts" / "new_module.py"), *words[2:]]
        args[args.index("--into") + 1] = str(dest)
        copied = _run(args, _cp1252(dict(os.environ)))
        assert copied.returncode == 0, copied.stdout + copied.stderr
        dests[kind] = dest

    class _Entry:
        def __init__(self, name: str, value: str) -> None:
            self.name = name
            self.value = value

    entries = []
    packages = []
    try:
        for kind, dest in dests.items():
            package = next(
                path.name for path in dest.iterdir()
                if path.is_dir() and path.name.startswith("kazsocial_")
            )
            packages.append(package)
            monkeypatch.syspath_prepend(str(dest))
            module_id = "river.network" if kind == "network" else "riverch.channel"
            entries.append(_Entry(module_id, package))
        importlib.invalidate_caches()
        installed = tuple(find_builtin()) + find_plugins(entries)
        assert registry_problems(installed, {}) == []
    finally:
        for package in packages:
            for key in list(sys.modules):
                if key == package or key.startswith(package + "."):
                    del sys.modules[key]
        importlib.invalidate_caches()


def test_a_frozen_contract_checks_without_the_repository_checkout(
    tmp_path: Path, sample_tree, monkeypatch,
) -> None:
    """A wheel has no docs/04-decisions.md. The decisions are package data.

    The review's failure: the checker read the repository document through
    its own file path, so an editable checkout passed and a clean wheel
    refused the same frozen contract.
    """
    from kazsocial.kernel.gates import contract_fingerprint
    from kazsocial.testing import support

    ports = '"""Ports."""\nclass P:\n    def f(self) -> int: ...\n'
    sample_tree.add(
        "good", ports=ports,
        extra=f'contract = "frozen"\ncontract_fingerprint = "{contract_fingerprint(ports)}"\n'
              "contract_decision = 9\n",
    )
    module = sample_tree.modules()[0]
    monkeypatch.setattr(
        support, "__file__",
        str(tmp_path / "site-packages" / "kazsocial" / "testing" / "support.py"),
    )
    assert support._structure_problems(module, (module,)) == []


def test_a_module_records_its_own_decision(tmp_path: Path, sample_tree, monkeypatch) -> None:
    """An outside module's decisions.md counts, so it need not edit KazSocial."""
    from kazsocial.kernel.gates import contract_fingerprint
    from kazsocial.testing import support

    ports = '"""Ports."""\nclass P:\n    def f(self) -> int: ...\n'
    folder = sample_tree.add(
        "good", ports=ports,
        extra=f'contract = "frozen"\ncontract_fingerprint = "{contract_fingerprint(ports)}"\n'
              "contract_decision = 71\n",
    )
    module = sample_tree.modules()[0]
    monkeypatch.setattr(
        support, "__file__",
        str(tmp_path / "site-packages" / "kazsocial" / "testing" / "support.py"),
    )
    assert any("decision 71" in item for item in support._structure_problems(module, (module,)))
    (folder / "decisions.md").write_text(
        "| # | Decision | Proposal | Status |\n|---|---|---|---|\n"
        "| 71 | This module's contract | x | **Decided**, 19 Dec 2026 |\n",
        encoding="utf-8",
    )
    assert support._structure_problems(module, (module,)) == []


def test_a_table_the_check_did_not_see_fails_it(tmp_path: Path) -> None:
    """A table the parser misses is refused, not silently unchecked.

    The review's failure: ``create table public.place_more (...)`` escaped
    both the row-security probe and the deletion proof, while the ordinary
    starter table passed.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "moss")
    sql_path = next(dest.rglob("0001_notes.sql"))
    text = sql_path.read_text(encoding="utf-8")
    assert "create table moss_notes (" in text
    sql_path.write_text(
        text + "\ncreate table public.moss_more (id uuid primary key);\n",
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "moss.network", "kazsocial-moss-network")
    assert checked.returncode != 0, checked.stdout
    assert "moss_more" in checked.stdout


def test_a_table_in_another_schema_is_refused(tmp_path: Path) -> None:
    """A table outside public is part of the inventory.

    The review's failure: the catalogue read only public, so the checker
    never established ownership or tenant isolation for the other schema.
    """
    dest = tmp_path / "network"
    _copy(dest, "network", "pike")
    sql_path = next(dest.rglob("0001_notes.sql"))
    sql_path.write_text(
        sql_path.read_text(encoding="utf-8")
        + "\ncreate schema pike_app;\n"
        "create table pike_app.notes (\n"
        "    id uuid primary key,\n"
        "    tenant_id uuid not null\n"
        ");\n"
        "alter table pike_app.notes enable row level security;\n"
        "alter table pike_app.notes force row level security;\n",
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "pike.network", "kazsocial-pike-network")
    assert checked.returncode != 0, checked.stdout
    assert "pike_app.notes" in checked.stdout
    assert "unsupported application schema" in checked.stdout


def test_a_view_is_an_unsupported_relation(tmp_path: Path) -> None:
    """A view can show tenant rows. The supported kinds are tables only."""
    dest = tmp_path / "network"
    _copy(dest, "network", "reed")
    sql_path = next(dest.rglob("0001_notes.sql"))
    sql_path.write_text(
        sql_path.read_text(encoding="utf-8")
        + "\ncreate view reed_open as select tenant_id from reed_notes;\n",
        encoding="utf-8", newline="\n",
    )
    checked = _checked(dest, "reed.network", "kazsocial-reed-network")
    assert checked.returncode != 0, checked.stdout
    assert "public.reed_open" in checked.stdout
    assert "unsupported relation" in checked.stdout


def test_an_unaccounted_relation_is_named() -> None:
    """A supported table that no migration diff recorded is refused by name."""
    from kazsocial.testing.check import _Relation, _unaccounted, _unsupported

    side = _Relation("public", "side", "r", "true|true")
    found = _unaccounted(set(), {}, (side,))
    assert found is not None and "unaccounted relation public.side" in found.en
    held = _unaccounted(set(), {"dune.network": {"side"}}, (side,))
    assert held is None
    other = _Relation("pike_app", "notes", "r", "true|true")
    refused = _unsupported(other, "pike.network")
    assert refused is not None
    assert "unsupported application schema pike_app.notes" in refused.en
    view = _Relation("public", "reed_open", "v", "false|false")
    refused_view = _unsupported(view, "reed.network")
    assert refused_view is not None
    assert "unsupported relation public.reed_open" in refused_view.en


def test_an_accepted_arabic_title_is_not_rewritten(tmp_path: Path) -> None:
    """The copy replaces sample names in the code, not in the title the developer gave.

    The review's failure: ``نهر PlacePlus`` became ``نهر RiverPlus``.
    """
    dest = tmp_path / "network"
    python = sys.executable
    script = str(_ROOT / "scripts" / "new_module.py")
    title = "نهر PlacePlus"
    copied = _run(
        [python, script, "network", "river", "--title-ar", title, "--into", str(dest)],
        _cp1252(dict(os.environ)),
    )
    assert copied.returncode == 0, copied.stderr
    joined = "\n".join(
        path.read_text(encoding="utf-8") for path in dest.rglob("*") if path.is_file()
    )
    assert title in joined
    assert "RiverPlus" not in joined
