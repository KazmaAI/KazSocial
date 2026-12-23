"""A new module's profile must run its own declared path, and the check says when it cannot.

A copy of the network starter, with made-up words only.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "quill"
PACKAGE = f"kazmax_{NAME}_network"


@pytest.fixture(scope="module")
def starter(tmp_path_factory):
    """One copied network starter, loaded as an installed module."""
    from kazmax.kernel.loader import find_builtin, find_plugins

    dest = tmp_path_factory.mktemp("path") / "module"
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), "network", NAME,
         "--title-ar", "ريشة", "--into", str(dest)],
        capture_output=True, check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    sys.path.insert(0, str(dest))
    importlib.invalidate_caches()
    entry = SimpleNamespace(name=f"{NAME}.network", value=PACKAGE)
    found = find_plugins([entry])
    yield SimpleNamespace(
        dest=dest, module=found[0], installed=tuple(find_builtin()) + found,
        profile=dest / PACKAGE / "profiles" / f"{NAME}.profile.toml",
    )
    sys.path.remove(str(dest))
    for key in list(sys.modules):
        if key == PACKAGE or key.startswith(PACKAGE + "."):
            del sys.modules[key]


def _problems(starter, circuit: str | None) -> list:
    """The profile report, with the starter's circuit mode replaced by *circuit*."""
    from kazmax.testing.profiles import profile_problems

    original = starter.profile.read_text(encoding="utf-8")
    try:
        if circuit is not None:
            changed, count = re.subn(
                r'("governor\.circuit\.default" = )"\w+"', rf'\g<1>"{circuit}"', original)
            assert count == 1
            starter.profile.write_text(changed, encoding="utf-8")
        return list(profile_problems(starter.module, starter.installed))
    finally:
        starter.profile.write_text(original, encoding="utf-8")


def test_the_network_starter_opens_its_circuit_and_a_person_still_approves(starter) -> None:
    text = starter.profile.read_text(encoding="utf-8")
    assert '"governor.circuit.default" = "open"' in text
    assert '"governor.public_approval" = "required"' in text
    assert _problems(starter, None) == []


@pytest.mark.parametrize("circuit", ["closed", "allowlist"])
def test_a_profile_that_admits_no_author_is_refused_and_names_the_setting(
    starter, circuit: str,
) -> None:
    found = _problems(starter, circuit)
    assert len(found) == 1, found
    item = found[0]
    assert item.code == "circuit_admits_nobody"
    for text in (str(item), item.ar, item.do_en, item.do_ar):
        assert "governor.circuit.default" in text, text
    for text in (str(item), item.ar):
        assert circuit in text and f"{NAME}.profile" in text and "conversations.reply" in text
