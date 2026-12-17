"""Copy a network or staff-channel starter and fill in the platform name.

The starter stays in this repository. The copy is the developer's package.
Run it from the KazmaX repository:

    python scripts/new_module.py network river --into river
    python scripts/new_module.py channel river --prefix river. --into river
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_PREFIX = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*\.")


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def _title(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in name.split("_"))


def _pairs(kind: str, name: str, prefix: str) -> tuple[tuple[str, str], ...]:
    """Longer tokens first, so a short token cannot cut a longer one."""
    title = _title(name)
    if kind == "network":
        old_en, old_ar = "Place", "مكان"
        en, ar = title, f"{name} شبكة"
    else:
        old_en, old_ar = "Place channel", "قناة مكان"
        en, ar = f"{title} channel", f"قناة {name}"
    return (
        (f"kazmax_place_{kind}", f"kazmax_{name}_{kind}"),
        (f"kazmax-place-{kind}", f"kazmax-{name}-{kind}"),
        ("PlaceChannelSimulator", title + "ChannelSimulator"),
        ("PlaceNetwork", title + "Network"),
        ("PlaceChannel", title + "Channel"),
        ("PlaceSimulator", title + "Simulator"),
        ("PlaceNote", title + "Note"),
        ("PlaceChat", title + "Chat"),
        (f'B("{old_en}", "{old_ar}")', f'B("{en}", "{ar}")'),
        (f'title_en = "{old_en}"', f'title_en = "{en}"'),
        (f'title_ar = "{old_ar}"', f'title_ar = "{ar}"'),
        ("x-place-secret", f"x-{name}-secret"),
        ("place.", prefix),
        ("place_", f"{name}_"),
    )


def fill(kind: str, name: str, dest: Path, prefix: str = "") -> None:
    """Copy templates/<kind> to *dest* with *name* and *prefix* filled in."""
    if kind not in {"network", "channel"}:
        _fail("kind must be network or channel")
    if not _NAME.fullmatch(name):
        _fail("the platform name must be lowercase words, such as river")
    prefix = prefix or f"{name}."
    if not prefix.endswith("."):
        prefix += "."
    if not _PREFIX.fullmatch(prefix):
        _fail("the prefix must be lowercase and end with a dot, such as river.")
    source = _ROOT / "templates" / kind
    if not source.is_dir():
        _fail(f"missing starter: {source}")
    if dest.exists():
        _fail(f"{dest} already exists")
    shutil.copytree(source, dest)
    pairs = _pairs(kind, name, prefix)
    files = [path for path in dest.rglob("*") if path.is_file()]
    dirs = [path for path in dest.rglob("*") if path.is_dir()]
    for path in files:
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")
    for path in sorted(files, key=lambda item: len(item.parts), reverse=True):
        _rename(path, pairs)
    for path in sorted(dirs, key=lambda item: len(item.parts), reverse=True):
        _rename(path, pairs)


def _rename(path: Path, pairs: tuple[tuple[str, str], ...]) -> None:
    renamed = path.name
    for old, new in pairs:
        renamed = renamed.replace(old, new)
    if renamed != path.name:
        path.rename(path.with_name(renamed))


def _utf8_stdio() -> None:
    """Write UTF-8 even when the console encoding cannot hold Arabic."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    """The command line. ``--into`` is the new folder."""
    _utf8_stdio()
    parser = argparse.ArgumentParser(description="Copy a KazmaX module starter.")
    parser.add_argument("kind", choices=("network", "channel"))
    parser.add_argument("name", help="lowercase platform name, such as river")
    parser.add_argument("--prefix", default="", help="id prefix, default <name>.")
    parser.add_argument("--into", required=True, type=Path, help="new folder")
    args = parser.parse_args(argv)
    fill(args.kind, args.name, args.into, args.prefix)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
