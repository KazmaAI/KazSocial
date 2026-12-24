"""Each example module's own tests run with the project's, so a change cannot break them unseen.

Each runs in its own process: every example names its test file ``test_module.py``.
The LINE example is not installed, and ``test_line_example.py`` installs and runs it.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_ELSEWHERE = {"line"}
EXAMPLES = sorted(
    found.parent.name for found in (ROOT / "examples").glob("*/tests")
    if found.parent.name not in _ELSEWHERE
)


def test_every_example_is_named_here_or_run_elsewhere() -> None:
    assert EXAMPLES
    assert "examples/line/tests/test_module.py" in (
        ROOT / "tests" / "test_line_example.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", EXAMPLES)
def test_the_examples_own_tests_pass(name: str, tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", f"examples/{name}/tests", "-rfEs", "--tb=short",
         "-p", "no:cacheprovider", f"--basetemp={tmp_path / 'own'}"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-1000:]
