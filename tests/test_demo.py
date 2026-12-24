"""The demo command runs the Personal path and then removes its database."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_demo_command_prints_the_personal_path() -> None:
    """English and Arabic steps are printed, and the container is gone."""
    env = os.environ.copy()
    env.pop("KAZSOCIAL_TEST_DATABASE", None)
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONUTF8"] = "0"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "demo.py")],
        cwd=ROOT, env=env, capture_output=True, timeout=180,
        text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 0, (proc.stdout[-500:], proc.stderr[-500:])
    assert "The reply was published." in proc.stdout
    assert "نُشر الرد." in proc.stdout
    assert "A second reply was refused." in proc.stdout
    assert "رُفض رد ثان." in proc.stdout
    left = subprocess.run(
        ["docker", "ps", "-q", "-f", "name=kazsocial-pg18-demo"],
        capture_output=True, text=True, check=False,
    )
    assert left.stdout.strip() == ""
