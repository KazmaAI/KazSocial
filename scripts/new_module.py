"""Copy a network or staff-channel starter and fill in the platform name.

The starter stays in this repository. The copy is the developer's package.
Run it from the KazmaX repository:

    python scripts/new_module.py network river --title-ar نهر --into river
    python scripts/new_module.py channel river --prefix river. --title-ar نهر --into river
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import uuid
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_PREFIX = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*\.")
_ARABIC = re.compile("[ء-ي]")
_PLACE_CLASS = re.compile(r"\bPlace([A-Za-z0-9_]*)")
_PLACE_WORD = re.compile(r"\bplace\b")
_SAMPLE_UUID = "00000000-0000-7000-8000-00000000f101"


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def _title(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in name.split("_"))


def _rewrite(
    text: str, kind: str, name: str, prefix: str, title_ar: str, private_uuid: str,
) -> str:
    """Replace every sample token: classes, the bare word, and the Arabic title."""
    title = _title(name)
    if kind == "network":
        old_en, old_ar = "Place", "مكان"
        en = title
    else:
        old_en, old_ar = "Place channel", "قناة مكان"
        en = f"{title} channel"
    text = text.replace(f'B("{old_en}", "{old_ar}")', f'B("{en}", "{title_ar}")')
    text = text.replace(f'"{old_en}", "{old_ar}"', f'"{en}", "{title_ar}"')
    text = text.replace(f'title_en = "{old_en}"', f'title_en = "{en}"')
    text = text.replace(f'title_ar = "{old_ar}"', f'title_ar = "{title_ar}"')
    text = _PLACE_CLASS.sub(lambda match: title + match.group(1), text)
    text = text.replace("place_", f"{name}_")
    text = text.replace("place.", prefix)
    text = text.replace(_SAMPLE_UUID, private_uuid)
    return _PLACE_WORD.sub(name, text)


def fill(kind: str, name: str, dest: Path, prefix: str = "", title_ar: str = "") -> None:
    """Copy templates/<kind> to *dest* with *name*, *prefix* and *title_ar* filled in."""
    if kind not in {"network", "channel"}:
        _fail("kind must be network or channel")
    if not _NAME.fullmatch(name):
        _fail("the platform name must be lowercase words, such as river")
    if not title_ar or _ARABIC.search(title_ar) is None:
        _fail(
            "the Arabic title must contain an Arabic letter. "
            "العنوان العربي يجب أن يحوي حرفا عربيا.")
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
    private_uuid = str(uuid.uuid4())
    files = [path for path in dest.rglob("*") if path.is_file()]
    dirs = [path for path in dest.rglob("*") if path.is_dir()]
    for path in files:
        text = _rewrite(
            path.read_text(encoding="utf-8"), kind, name, prefix, title_ar, private_uuid)
        path.write_text(text, encoding="utf-8", newline="\n")
    for path in sorted(files, key=lambda item: len(item.parts), reverse=True):
        _rename(path, kind, name, prefix, title_ar, private_uuid)
    for path in sorted(dirs, key=lambda item: len(item.parts), reverse=True):
        _rename(path, kind, name, prefix, title_ar, private_uuid)


def _rename(
    path: Path, kind: str, name: str, prefix: str, title_ar: str, private_uuid: str,
) -> None:
    renamed = _rewrite(path.name, kind, name, prefix, title_ar, private_uuid)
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
    parser.add_argument("--title-ar", required=True, help="Arabic title, with Arabic letters")
    parser.add_argument("--into", required=True, type=Path, help="new folder")
    args = parser.parse_args(argv)
    fill(args.kind, args.name, args.into, args.prefix, args.title_ar)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
