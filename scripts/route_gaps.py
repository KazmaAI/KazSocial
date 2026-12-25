"""What the route table promises and nothing serves, and what a screen calls without it.

``--write`` writes docs/13-routes-not-built.md; ``--check`` says whether it is current.
Both fail when a screen calls a route that has no handler.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kazsocial.api.handlers import HANDLERS  # noqa: E402
from kazsocial.api.routes import ROUTES  # noqa: E402

DOC = ROOT / "docs/13-routes-not-built.md"
WEB = ROOT / "src/kazsocial/ui/web"

#: Areas where something behind the API already does part of the work.
PARTLY = {
    "audit-log": "the log is listed; reading one line has no handler",
    "authz": "AuthzService answers check and explain; no handler; four-eyes rules are not built",
    "channels": "ChannelService can do part of it; no handler",
    "drafts": "DraftService schedules and unschedules, no handler; comments, redraft and publish "
              "from the web are not built",
    "health": "HealthService has the details; no handler for the deep check",
    "kill-switches": "what is stopped is listed; one switch and the history have no handler",
    "knowledge": "documents and answers are kept; sources and reading their parts have no handler",
    "me": "notifications and sessions work; email change, export, delete, passkeys, devices and "
          "push subscriptions have no handler",
    "prompts": "PromptService can do part of it; no handler",
    "privacy": "requests and holds work; processing records and breaches are not built",
}
WHOLE = {
    "auth": "only the password, second step, reset and organisation switch are built",
    "approval-requests": "only asking, deciding and editing the text are built",
    "invitations": "join requests need a verified domain, and verifying one is not built",
    "security": "only the second-step policy is built here",
}
OTHER = "not built: nothing behind it does this yet"


def _shape(path: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", path)


def missing() -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    for route in ROUTES:
        if (route.method.value, route.path) not in HANDLERS:
            found[route.path.split("/")[2]].append(f"{route.method.value} {route.path}")
    return found


def screen_calls() -> list[str]:
    """Each ``request("M", "/v1/...")`` of a screen that no handler serves and none holds back."""
    served = {(str(getattr(m, "value", m)), _shape(p)) for m, p in HANDLERS}
    more = (WEB / "pages/more.js").read_text(encoding="utf-8")
    held = more[more.index("const LATER"):]
    later = {_shape(item) for item in re.findall(r'"([A-Z]+ /v1[^"]*)"', held[:held.index("]);")])}
    bad = []
    for script in sorted(WEB.rglob("*.js")):
        text = script.read_text(encoding="utf-8")
        for method, path in re.findall(r'request\(\s*"(\w+)",\s*[`"](/v1/[^`"]*)', text):
            shape = _shape(re.sub(r"\$\{[^}]*\}", "{}", path).split("?")[0])
            if (method, shape) not in served and f"{method} {shape}" not in later:
                bad.append(f"{script.name}: {method} {shape}")
    return bad


def document() -> str:
    found = missing()
    lines = [
        "# Routes with no handler", "",
        "Written by `scripts/route_gaps.py --write`. Each answers 501 in English and Arabic with "
        "its option id, and no screen offers a button for one.", "",
        f"{sum(map(len, found.values()))} of {len(ROUTES)} routes.", "",
    ]
    for area in sorted(found):
        reason = PARTLY.get(area) or WHOLE.get(area) or OTHER
        lines += [f"## {area}", "", f"{reason[0].upper()}{reason[1:]}.", ""]
        lines += [f"- `{item}`" for item in found[area]] + [""]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    calls = screen_calls()
    for call in calls:
        print("a screen calls what nothing serves:", call)
    text = document()
    if argv == ["--write"]:
        DOC.write_text(text, encoding="utf-8", newline="\n")
    elif DOC.read_text(encoding="utf-8") != text:
        print("docs/13-routes-not-built.md is behind: run scripts/route_gaps.py --write")
        return 1
    return 1 if calls else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
