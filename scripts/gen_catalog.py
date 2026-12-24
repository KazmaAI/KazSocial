"""Write or check ``docs/05-options-catalog.md`` from the catalogue.

Usage: ``python scripts/gen_catalog.py --write`` or ``--check`` (exit 1 when stale).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kazsocial.options.catalog_doc import render  # noqa: E402
from kazsocial.options.registry import all_options  # noqa: E402

DOC = ROOT / "docs" / "05-options-catalog.md"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = render(all_options())
    if args.write:
        DOC.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {DOC.relative_to(ROOT)} ({len(all_options())} options)")
        return 0
    current = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
    if current != text:
        print(f"{DOC.relative_to(ROOT)} is stale: run scripts/gen_catalog.py --write")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
