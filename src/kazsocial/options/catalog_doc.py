"""Render the catalogue as ``docs/05-options-catalog.md``.

``scripts/gen_catalog.py --write`` writes it; ``tests/test_gates.py`` fails
when the file is not what the catalogue renders.
"""

from __future__ import annotations

from collections import Counter

from kazsocial.options.model import Area, Option, Status

HEADER = """# Options catalogue

Generated from `src/kazsocial/options/` and the modules' `options.py` by
`scripts/gen_catalog.py`. Do not edit by hand.

Every option KazSocial offers has its place in the code from day 0.
**wired** means it works. **stub** means its contract and class exist, and
calling it raises `NotWired`.
"""


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render(options: tuple[Option, ...]) -> str:
    """The catalogue as Markdown: today's areas, then the modules, each with its options."""
    present = {opt.area for opt in options}
    areas = [area.value for area in Area] + sorted(present - {area.value for area in Area})
    by_area: dict[str, list[Option]] = {area: [] for area in areas}
    for opt in options:
        by_area[opt.area].append(opt)
    status = Counter((opt.area, opt.status) for opt in options)
    lines = [HEADER, "## Summary", "", "| Area | Options | Wired | Stub |", "|---|---:|---:|---:|"]
    for area in areas:
        total = len(by_area[area])
        wired, stub = status[(area, Status.WIRED)], status[(area, Status.STUB)]
        lines.append(f"| {area} | {total} | {wired} | {stub} |")
    wired = sum(1 for opt in options if opt.status is Status.WIRED)
    lines.append(f"| **all** | **{len(options)}** | **{wired}** | **{len(options) - wired}** |")
    for area in areas:
        if not by_area[area]:
            continue
        lines += ["", f"## {area}", "", "| Id | English | العربية | Status | Anchor |",
                  "|---|---|---|---|---|"]
        for opt in sorted(by_area[area], key=lambda o: o.id):
            lines.append(
                f"| `{opt.id}` | {_cell(opt.title.en)} | {_cell(opt.title.ar)} | {opt.status.value} "
                f"| `{_cell(opt.anchor)}` |"
            )
    return "\n".join(lines) + "\n"
