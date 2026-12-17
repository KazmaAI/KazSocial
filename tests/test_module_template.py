"""A copied starter installs the way a developer would, and the check is clean."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from kazmax.testing.check import explain

_ROOT = Path(__file__).resolve().parents[1]


def test_the_check_uses_the_same_migration_order() -> None:
    """The check does not import the storage service. The order still matches."""
    from kazmax.kernel.loader import find_builtin
    from kazmax.modules.storage.services.migrations import discover
    from kazmax.testing.check import ordered_migrations

    got = [path for _label, path in ordered_migrations(find_builtin())]
    assert got == [item.path for item in discover()]


def test_a_known_problem_has_arabic_and_a_remedy() -> None:
    item = explain("river.network: no floors")
    assert "no floors" in item.en
    assert "قواعد" in item.ar
    assert item.do_en
    assert item.do_ar


def _filled(dest: Path, kind: str) -> None:
    text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in dest.rglob("*") if path.is_file()
    )
    assert "place." not in text
    assert "place_" not in text
    assert f'id = "river.{kind}"' in text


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
    """Copy, install, and run python -m kazmax.testing with no problems."""
    python = sys.executable
    env = os.environ.copy()
    src = str(_ROOT / "src")
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    script = str(_ROOT / "scripts" / "new_module.py")
    for kind in ("network", "channel"):
        dest = tmp_path / kind
        copied = _run(
            [python, script, kind, "river", "--into", str(dest)],
            _cp1252(dict(os.environ)),
        )
        assert copied.returncode == 0, copied.stderr
        _filled(dest, kind)
        installed = _run(_install_command(python, dest))
        assert installed.returncode == 0, (installed.stdout + installed.stderr)[-2000:]
        dist = f"kazmax-river-{kind}"
        try:
            checked = _run(
                [python, "-m", "kazmax.testing", f"river.{kind}"],
                _cp1252(env),
            )
            assert checked.returncode == 0, checked.stdout + "\n" + checked.stderr
            assert "No problems." in checked.stdout
            assert "لا مشكلات" in checked.stdout
            own = subprocess.run(
                [python, "-m", "pytest", "tests", "-q"],
                check=False, capture_output=True, text=True, env=env, cwd=dest,
            )
            assert own.returncode == 0, own.stdout + own.stderr
        finally:
            _run(_uninstall_command(python, dist))
