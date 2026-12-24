"""Each example module's own tests run with the project's, so a change cannot break them unseen.

Each runs in its own process: every example names its test file ``test_module.py``.
The LINE example is not installed, and ``test_line_example.py`` installs and runs it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from example_runs import run_all, test_files as _files

ROOT = Path(__file__).resolve().parents[1]
_ELSEWHERE = {"line"}
EXAMPLES = sorted(
    found.parent.name for found in (ROOT / "examples").glob("*/tests")
    if found.parent.name not in _ELSEWHERE
)


def test_every_example_is_named_here_or_run_elsewhere() -> None:
    assert EXAMPLES
    for package in (ROOT / "examples").glob("*/pyproject.toml"):
        assert _files(package.parent / "tests"), f"{package.parent.name} has no test"
    assert "_files(ROOT / \"examples\" / \"line\" / \"tests\")" in (
        ROOT / "tests" / "test_line_example.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", EXAMPLES)
def test_the_examples_own_tests_pass(name: str, tmp_path: Path) -> None:
    del tmp_path
    run_all(_files(ROOT / "examples" / name / "tests"), cwd=ROOT, timeout=300)
