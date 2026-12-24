"""Run an example's tests in their own process, and accept only when each one passed.

pytest exits with success when tests are skipped or deselected. Here each test
function written in the files must appear in the report, and nothing may be
skipped.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from collections.abc import Sequence
from pathlib import Path


def test_files(folder: Path) -> list[Path]:
    """Every file under *folder* that pytest takes for a test file."""
    return sorted({*folder.rglob("test_*.py"), *folder.rglob("*_test.py")})


test_files.__test__ = False


def _written(path: Path) -> list[str]:
    """The test functions *path* defines, at the top or in a ``Test`` class."""
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    found = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        inner = node.body if isinstance(node, ast.ClassDef) and node.name.startswith("Test") else [node]
        found.extend(
            item.name for item in inner
            if isinstance(item, functions) and item.name.startswith("test_")
        )
    return found


def run_all(
    files: Sequence[Path], *, cwd: Path, env: dict[str, str] | None = None, timeout: float = 600,
) -> None:
    """Run *files*; fail unless every test in them ran and passed."""
    assert files, "there is no test file to run"
    env = dict(os.environ if env is None else env)
    env.pop("PYTEST_ADDOPTS", None)
    env["PYTHONUTF8"] = "1"
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.xml"
        done = subprocess.run(
            [sys.executable, "-m", "pytest", *[str(path) for path in files], "-o", "addopts=",
             "-rfEs", "--tb=short", "-p", "no:cacheprovider", f"--junitxml={report}",
             f"--basetemp={Path(folder) / 'own'}"],
            cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
        )
        said = done.stdout[-6000:] + done.stderr[-2000:]
        assert done.returncode == 0, said
        cases = ElementTree.parse(report).getroot().findall(".//testcase")
    skipped = [case.get("name") for case in cases if case.find("skipped") is not None]
    assert not skipped, f"skipped: {skipped}\n{said}"
    ran = {
        (part, str(case.get("name")).split("[", 1)[0])
        for case in cases for part in str(case.get("classname")).split(".")
    }
    missing = [
        f"{path.name}::{name}" for path in files for name in _written(path)
        if (path.stem, name) not in ran
    ]
    assert not missing, f"not run: {missing}\n{said}"
