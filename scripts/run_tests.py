"""Run every test in independent parts, each part with its own disposable database.

    python scripts/run_tests.py --job 1 --of 8     one share of the parts
    python scripts/run_tests.py                    all of them

The shares together are exactly the collected tests: every share makes the same
split and checks it. A part is clean only when each of its tests passed, so a
skipped test fails the run. Docker and uv must be installed, with this project
and the examples installed in the environment that runs the script.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "pgvector/pgvector:pg18"
EXAMPLES = ("bluesky", "discord", "mastodon", "slack")
#: Test files that start databases of their own, dealt out to two parts.
_PATHS = ("company_path", "demo", "personal_path", "postgres_pool", "start", "step11_proof")
#: How many parts a slow file, or the rest, is dealt out to.
_TEMPLATES, _SWEEPS, _OUTSIDE, _RUNTIME, _REST = 5, 12, 2, 2, 7
#: Rough minutes of a part, to share the work evenly. A wrong one only costs time.
_WEIGHT = {"template": 10, "sweep": 10, "rest": 8, "outside": 4, "conformance": 4, "repair": 3}


def clean_environment() -> dict[str, str]:
    """This environment without the options that would choose which tests run."""
    return {
        **{key: value for key, value in os.environ.items() if key != "PYTEST_ADDOPTS"},
        "PYTHONUTF8": "1",
    }


def _not_collected(ids: list[str]) -> list[str]:
    """Test files under ``tests/`` that pytest passed over, wholly or in part.

    A file skipped while it is imported lists no id and leaves the collection
    successful. So each test a file writes must be among the ids.
    """
    path = Path(__file__).resolve().parents[1] / "tests" / "example_runs.py"
    spec = importlib.util.spec_from_file_location("kazsocial_example_runs", path)
    runs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runs)
    listed: dict[str, set[str]] = {}
    for item in ids:
        file, _, rest = item.partition("::")
        listed.setdefault(file, set()).add(rest.split("[", 1)[0].split("::")[-1])
    missing = []
    for found in runs.test_files(ROOT / "tests"):
        file = found.relative_to(ROOT).as_posix()
        if file not in listed:
            missing.append(file)
            continue
        missing.extend(
            f"{file}::{name}" for name in runs._written(found) if name not in listed[file]
        )
    return missing


def collect() -> list[str]:
    """Every test id. A collection problem ends the run."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-o", "addopts=", "-q",
         "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=clean_environment(),
    )
    ids = [line.strip() for line in done.stdout.splitlines() if "::" in line]
    if done.returncode or not ids or len(ids) != len(set(ids)):
        sys.exit(f"The tests could not be collected.\n{done.stdout[-3000:]}{done.stderr[-1000:]}")
    missing = _not_collected(ids)
    if missing:
        sys.exit("These written tests were not collected, so they would not run: "
                 + ", ".join(missing))
    return ids


def split(ids: list[str]) -> dict[str, list[str]]:
    """The parts, by name. Together they are exactly *ids*."""
    parts: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    files: dict[str, list[str]] = {}

    def deal(name: str, among: int, item: str) -> None:
        turn = counts.get(name, 0)
        counts[name] = turn + 1
        parts.setdefault(f"{name}{turn % among + 1}", []).append(item)

    for item in ids:
        file = re.match(r"tests/test_(\w+)\.py", item).group(1)
        if file == "module_template":
            deal("template", _TEMPLATES, item)
        elif file == "could_not_tell" and "test_a_failed_read" in item:
            deal("sweep", _SWEEPS, item)
        elif file == "outside_conformance":
            deal("outside", _OUTSIDE, item)
        elif file == "runtime_repair":
            files.setdefault("runtime_repair", []).append(item)
        elif file in _PATHS:
            parts.setdefault(f"paths{_PATHS.index(file) % 2 + 1}", []).append(item)
        elif file in ("conformance", "schema_postgres"):
            parts.setdefault(file, []).append(item)
        else:
            files.setdefault(file, []).append(item)
    repair = files.pop("runtime_repair", [])  # in order, for its shared database
    size = -(-len(repair) // _RUNTIME) or 1
    for start in range(0, len(repair), size):
        parts[f"repair{start // size + 1}"] = repair[start:start + size]
    for turn, file in enumerate(sorted(files)):
        parts.setdefault(f"rest{turn % _REST + 1}", []).extend(files[file])
    if sorted(sum(parts.values(), [])) != sorted(ids):
        sys.exit("The parts are not exactly the collected tests.")
    return parts


def share(parts: dict[str, list[str]], job: int, of: int) -> list[str]:
    """The names of this job's parts: the heaviest go first, to the least loaded job."""
    def weight(name: str) -> int:
        return _WEIGHT.get(name.rstrip("0123456789"), 2)

    loads = [0] * of
    mine: list[str] = []
    for name in sorted(parts, key=lambda name: (-weight(name), name)):
        least = loads.index(min(loads))
        loads[least] += weight(name)
        if least == job - 1:
            mine.append(name)
    return mine


def _database(part: str) -> str:
    box = f"kazsocial-tests-{part.replace('_', '-')}"
    subprocess.run(["docker", "rm", "-f", box], capture_output=True)
    subprocess.run(
        ["docker", "run", "-d", "--name", box, "-e", "POSTGRES_PASSWORD=test",
         "-e", "POSTGRES_DB=kazsocial_test", "--tmpfs", "/var/lib/postgresql", IMAGE],
        check=True, stdout=subprocess.DEVNULL,
    )
    for _ in range(240):
        ready = subprocess.run(
            ["docker", "exec", box, "pg_isready", "-h", "127.0.0.1", "-U", "postgres",
             "-d", "kazsocial_test"], capture_output=True)
        if ready.returncode == 0:
            return box
        time.sleep(0.5)
    sys.exit(f"The database of {part} did not start.")


def _own_environment(folder: Path) -> str:
    """An environment of its own, for tests that install and remove packages."""
    subprocess.run(["uv", "venv", "--quiet", "--python", sys.executable, str(folder)], check=True)
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    wanted = ["-e", ".[test]"]
    for name in EXAMPLES:
        wanted += ["-e", f"examples/{name}"]
    subprocess.run(["uv", "pip", "install", "--quiet", "--python", str(python), *wanted],
                   cwd=ROOT, check=True)
    return str(python)


def main() -> int:
    asked = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    asked.add_argument("--job", type=int, default=1)
    asked.add_argument("--of", type=int, default=1)
    asked.add_argument("--together", type=int, default=3, help="parts that run side by side")
    args = asked.parse_args()
    if not 1 <= args.job <= args.of:
        asked.error("--job must be between 1 and --of")
    ids = collect()
    parts = split(ids)
    waiting = share(parts, args.job, args.of)
    print(f"{len(ids)} tests in {len(parts)} parts. This job runs {', '.join(waiting)}.", flush=True)
    temp = Path(tempfile.mkdtemp(prefix="kazsocial-tests-"))
    running: dict[str, tuple[subprocess.Popen, float, str]] = {}
    clean, passed = True, 0
    try:
        while waiting or running:
            while waiting and len(running) < args.together:
                name = waiting.pop(0)
                box = _database(name)
                python = sys.executable
                if name.startswith("template"):
                    python = _own_environment(temp / f"env-{name}")
                (temp / f"{name}.ids").write_text("\n".join(parts[name]) + "\n", encoding="utf-8")
                env = {
                    **clean_environment(), "KAZSOCIAL_TEST_PG_CONTAINER": box,
                    "PATH": str(Path(python).parent) + os.pathsep + os.environ["PATH"],
                }
                with (temp / f"{name}.log").open("w", encoding="utf-8") as log:
                    process = subprocess.Popen(
                        [python, "-m", "pytest", f"@{temp / f'{name}.ids'}", "-o", "addopts=", "-rfEs",
                         "--tb=short",
                         "--durations=5", "-p", "no:cacheprovider", f"--basetemp={temp / name}"],
                        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                        stdin=subprocess.DEVNULL,
                    )
                running[name] = (process, time.monotonic(), box)
            for name, (process, started, box) in list(running.items()):
                if process.poll() is None:
                    continue
                del running[name]
                subprocess.run(["docker", "rm", "-f", "-v", box], capture_output=True)
                said = (temp / f"{name}.log").read_text(encoding="utf-8", errors="replace")
                counted = re.findall(r"(\d+) passed", said)
                good = int(counted[-1]) if counted else 0
                passed += good
                fine = process.returncode == 0 and good == len(parts[name])
                clean = clean and fine
                took = time.monotonic() - started
                print(f"{name}: {good} of {len(parts[name])} in {took:.0f}s"
                      f"{'' if fine else '  <-- NOT CLEAN'}", flush=True)
                if not fine:
                    print(f"::group::{name}\n{said[-30000:]}\n::endgroup::", flush=True)
            time.sleep(0.5)
    finally:
        for process, _started, box in running.values():
            process.kill()
            subprocess.run(["docker", "rm", "-f", "-v", box], capture_output=True)
    print(f"{passed} passed. {'Clean.' if clean else 'NOT CLEAN.'}", flush=True)
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
