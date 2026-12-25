"""The staff screens' files, served to a browser, outside ``/v1``.

GET only, from a list made when this module is first imported: nothing in a
request is ever used to open a file. Every address of a screen answers with the
one page, which its own script then fills.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "ui" / "web"

_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8",
}
#: The screens, as ``ui/web/routes.js`` lists them; a test compares the two.
PAGE_PATHS = frozenset({
    # Writing, the calendar and what was published.
    "/compose",
    "/calendar",
    "/published",
    # The second half of the staff screens.
    "/onboarding",
    "/privacy",
    "/governance/audit-log",
    "/members",
    "/members/invitations",
    "/workspaces",
    "/settings",
    "/settings/api-keys",
    "/behaviour/rules",
    "/behaviour/personas",
    "/knowledge", "/knowledge/approved-answers",
    "/models",
    "/channels",
    "/network-accounts",
    # Unknown outcomes, approval policies, agent runs.
    "/operations/outcomes", "/governance/approval-policies", "/agent/runs",
    # Inbox, approvals, stop all, my account.
    "/inbox", "/approvals", "/stop-all", "/audience", "/memory", "/me", "/me/security", "/me/chat-apps",
    "/me/notifications",
    # Drafts, numbers, health and alerts.
    "/drafts", "/analytics", "/operations/health", "/operations/alerts",
    # Home and signing in.
    "/", "/sign-in", "/sign-up", "/sign-in/two-step", "/sign-in/forgot", "/reset-password",
    "/accept-invitation", "/organisations",
})
#: The screens of one item, named by its id.
_ITEM = re.compile(
    r"/(?:inbox|approvals|drafts|audience|agent/runs)/[0-9a-fA-F-]{36}\Z")
_HEADERS = (
    ("content-security-policy",
     "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
     "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
    ("strict-transport-security", "max-age=31536000; includeSubDomains"),
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "DENY"),
    ("referrer-policy", "no-referrer"),
    # Kept by the browser, and asked about before each use.
    ("cache-control", "no-cache"),
)


def _found() -> dict[str, tuple[bytes, str, str]]:
    files = {}
    for path in sorted(ROOT.rglob("*")):
        kind = _TYPES.get(path.suffix)
        if kind is not None and path.is_file():
            body = path.read_bytes()
            tag = f'"{hashlib.sha256(body).hexdigest()[:32]}"'
            files[f"/app/{path.relative_to(ROOT).as_posix()}"] = (body, kind, tag)
    return files


FILES = _found()


def find(path: str) -> tuple[bytes, str, str] | None:
    """The bytes, content type and ETag for an address, or None when it is not ours."""
    if path in PAGE_PATHS or _ITEM.match(path):
        return FILES.get("/app/index.html")
    return FILES.get(path)


async def answer(scope, send) -> bool:
    """Answer a request for a screen's file. False when the address is not one."""
    found = find(scope["path"])
    if found is None:
        return False
    body, kind, tag = found
    headers = [("etag", tag), *_HEADERS]
    if scope["method"] != "GET":
        status, body, headers = 405, b"", [("allow", "GET"), *_HEADERS]
    elif any(name.lower() == b"if-none-match" and value.decode("latin-1") == tag
             for name, value in scope.get("headers", ())):
        status, body = 304, b""
    else:
        status = 200
        headers.append(("content-type", kind))
    headers.append(("content-length", str(len(body))))
    await send({
        "type": "http.response.start", "status": status,
        "headers": [(k.encode("latin-1"), v.encode("latin-1")) for k, v in headers],
    })
    await send({"type": "http.response.body", "body": body})
    return True


__all__ = ["FILES", "PAGE_PATHS", "answer", "find"]
